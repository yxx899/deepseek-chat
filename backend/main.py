import json
import os
import time
import uuid
from typing import Any, Generator

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from openai import OpenAI
from pydantic import BaseModel, Field

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

API_KEY = os.getenv("QWEN_API_KEY") or os.getenv("DASHSCOPE_API_KEY")
BASE_URL = os.getenv("QWEN_BASE_URL") or "https://dashscope.aliyuncs.com/compatible-mode/v1"

if not API_KEY:
    raise RuntimeError("请在 backend/.env 配置 QWEN_API_KEY")

client = OpenAI(api_key=API_KEY, base_url=BASE_URL)

MODEL_MAP = {
    "flash": os.getenv("MODEL_FLASH", "deepseek-v4.1-flash-1214"),
    "v4-pro": os.getenv("MODEL_V4_PRO", "vanchin/deepseek-v4-pro"),
}

app = FastAPI(title="DeepSeek Chat API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 内存会话：session_id -> {id, title, created_at, updated_at, messages[]}
sessions: dict[str, dict[str, Any]] = {}


class SessionCreate(BaseModel):
    title: str = "新对话"


class SessionRename(BaseModel):
    title: str = Field(min_length=1, max_length=80)


class ChatStreamRequest(BaseModel):
    session_id: str
    message: str = Field(min_length=1)
    model: str = "flash"  # flash | v4-pro
    deep_thinking: bool = False
    web_search: bool = False


def _now() -> float:
    return time.time()


def _get_session(session_id: str) -> dict[str, Any]:
    session = sessions.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    return session


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/sessions")
def list_sessions():
    items = sorted(sessions.values(), key=lambda s: s["updated_at"], reverse=True)
    return [
        {
            "id": s["id"],
            "title": s["title"],
            "created_at": s["created_at"],
            "updated_at": s["updated_at"],
            "message_count": len(s["messages"]),
        }
        for s in items
    ]


@app.post("/api/sessions")
def create_session(body: SessionCreate):
    sid = str(uuid.uuid4())
    now = _now()
    sessions[sid] = {
        "id": sid,
        "title": body.title.strip() or "新对话",
        "created_at": now,
        "updated_at": now,
        "messages": [],
    }
    return {"id": sid, "title": sessions[sid]["title"]}


@app.patch("/api/sessions/{session_id}")
def rename_session(session_id: str, body: SessionRename):
    session = _get_session(session_id)
    session["title"] = body.title.strip()
    session["updated_at"] = _now()
    return {"id": session_id, "title": session["title"]}


@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str):
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="会话不存在")
    del sessions[session_id]
    return {"ok": True}


@app.get("/api/sessions/{session_id}/messages")
def get_messages(session_id: str):
    session = _get_session(session_id)
    return session["messages"]


def _sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


def _stream_chat(req: ChatStreamRequest) -> Generator[str, None, None]:
    session = _get_session(req.session_id)
    model_name = MODEL_MAP.get(req.model)
    if not model_name:
        yield _sse({"type": "error", "content": "不支持的模型"})
        return

    user_text = req.message.strip()
    session["messages"].append({"role": "user", "content": user_text})
    if session["title"] in ("新对话", "") and user_text:
        session["title"] = user_text[:24]
    session["updated_at"] = _now()

    history = [
        {"role": m["role"], "content": m["content"]}
        for m in session["messages"]
        if m["role"] in ("user", "assistant") and m.get("content")
    ]

    extra_body: dict[str, Any] = {
        "enable_thinking": bool(req.deep_thinking),
    }
    if req.web_search:
        extra_body["enable_search"] = True
        extra_body["search_options"] = {"search_strategy": "turbo"}

    try:
        stream = client.chat.completions.create(
            model=model_name,
            messages=history,
            stream=True,
            extra_body=extra_body,
        )
    except Exception as exc:  # noqa: BLE001
        # 回滚刚写入的用户消息
        if session["messages"] and session["messages"][-1]["role"] == "user":
            session["messages"].pop()
        yield _sse({"type": "error", "content": str(exc)})
        return

    thinking_parts: list[str] = []
    answer_parts: list[str] = []

    try:
        for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            reasoning = getattr(delta, "reasoning_content", None)
            if reasoning:
                thinking_parts.append(reasoning)
                yield _sse({"type": "thinking", "content": reasoning})
            content = getattr(delta, "content", None)
            if content:
                answer_parts.append(content)
                yield _sse({"type": "content", "content": content})
    except Exception as exc:  # noqa: BLE001
        yield _sse({"type": "error", "content": str(exc)})
        return

    full_thinking = "".join(thinking_parts)
    full_answer = "".join(answer_parts)
    session["messages"].append(
        {
            "role": "assistant",
            "content": full_answer,
            "thinking": full_thinking,
        }
    )
    session["updated_at"] = _now()
    yield _sse({"type": "done", "title": session["title"]})


@app.post("/api/chat/stream")
def chat_stream(req: ChatStreamRequest):
    return StreamingResponse(
        _stream_chat(req),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)
