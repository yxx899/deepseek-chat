# DeepSeek 聊天页面 - 规格说明

## 目标
实现一套类 DeepSeek 的聊天 Web 应用，支持流式对话、深度思考、联网搜索、会话管理与模型切换。

## 技术栈
- 前端：Vue3 + Vite
- 后端：FastAPI
- 大模型：OpenAI 兼容接口（通义百炼 / DashScope）
- 会话存储：进程内内存（按考试要求跳过登录与 MySQL）

## 功能范围
1. SSE 流式对话输出
2. Markdown 流式渲染
3. 深度思考（`enable_thinking` + `reasoning_content`）
4. 联网搜索（`enable_search`）
5. 会话管理：列表 / 新建 / 删除 / 重命名
6. 模型切换：Flash / V4 Pro

## 明确不做
- 用户登录、注册
- MySQL 持久化

## 接口概要
- `GET /api/sessions`
- `POST /api/sessions`
- `PATCH /api/sessions/{id}`
- `DELETE /api/sessions/{id}`
- `GET /api/sessions/{id}/messages`
- `POST /api/chat/stream`（SSE）
