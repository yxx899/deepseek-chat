<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import { marked } from 'marked'

marked.setOptions({ breaks: true, gfm: true })

const sessions = ref([])
const sessionId = ref('')
const messages = ref([])
const input = ref('')
const model = ref('flash')
const deepThinking = ref(false)
const webSearch = ref(false)
const loading = ref(false)
const renamingId = ref('')
const renameValue = ref('')
const chatRef = ref(null)

const canSend = computed(() => !!input.value.trim() && !loading.value)

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  })
  if (!res.ok) {
    const text = await res.text()
    throw new Error(text || `请求失败 ${res.status}`)
  }
  return res.json()
}

async function refreshSessions() {
  sessions.value = await api('/api/sessions')
  return sessions.value
}

async function loadMessages(id) {
  messages.value = await api(`/api/sessions/${id}/messages`)
}

async function scrollBottom() {
  await nextTick()
  if (chatRef.value) chatRef.value.scrollTop = chatRef.value.scrollHeight
}

async function createSession() {
  const created = await api('/api/sessions', {
    method: 'POST',
    body: JSON.stringify({ title: '新对话' }),
  })
  await refreshSessions()
  sessionId.value = created.id
  messages.value = []
}

async function ensureSession() {
  const list = await refreshSessions()
  if (list.length) {
    sessionId.value = list[0].id
    await loadMessages(list[0].id)
    return list[0].id
  }
  await createSession()
  return sessionId.value
}

async function selectSession(id) {
  if (loading.value) return
  sessionId.value = id
  await loadMessages(id)
}

async function deleteSession(id) {
  await api(`/api/sessions/${id}`, { method: 'DELETE' })
  const list = await refreshSessions()
  if (id === sessionId.value) {
    if (list.length) {
      sessionId.value = list[0].id
      await loadMessages(list[0].id)
    } else {
      await createSession()
    }
  }
}

async function submitRename(id) {
  const title = renameValue.value.trim()
  if (!title) {
    renamingId.value = ''
    return
  }
  await api(`/api/sessions/${id}`, {
    method: 'PATCH',
    body: JSON.stringify({ title }),
  })
  renamingId.value = ''
  await refreshSessions()
}

function renderMarkdown(text) {
  return marked.parse(text || '')
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text || '')
  } catch {
    /* ignore */
  }
}

async function sendMessage(presetText) {
  const text = (presetText ?? input.value).trim()
  if (!text || loading.value) return

  let sid = sessionId.value
  if (!sid) sid = await ensureSession()

  if (!presetText) input.value = ''
  loading.value = true
  messages.value.push(
    { role: 'user', content: text },
    { role: 'assistant', content: '', thinking: '' },
  )
  await scrollBottom()

  try {
    const res = await fetch('/api/chat/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        session_id: sid,
        message: text,
        model: model.value,
        deep_thinking: deepThinking.value,
        web_search: webSearch.value,
      }),
    })
    if (!res.ok || !res.body) throw new Error('流式请求失败')

    const reader = res.body.getReader()
    const decoder = new TextDecoder('utf-8')
    let buffer = ''

    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const parts = buffer.split('\n\n')
      buffer = parts.pop() || ''

      for (const part of parts) {
        const line = part.split('\n').find((l) => l.startsWith('data: '))
        if (!line) continue
        const payload = JSON.parse(line.slice(6))
        const last = messages.value[messages.value.length - 1]

        if (payload.type === 'thinking') {
          last.thinking = (last.thinking || '') + payload.content
        } else if (payload.type === 'content') {
          last.content = (last.content || '') + payload.content
        } else if (payload.type === 'done') {
          await refreshSessions()
        } else if (payload.type === 'error') {
          throw new Error(payload.content || '生成失败')
        }
        await scrollBottom()
      }
    }
  } catch (err) {
    const last = messages.value[messages.value.length - 1]
    if (last) last.content = `出错了：${err.message}`
  } finally {
    loading.value = false
  }
}

async function regenerate() {
  const lastUser = [...messages.value].reverse().find((m) => m.role === 'user')
  if (!lastUser || loading.value) return
  // 去掉最后一轮问答后重发
  const lastUserIdx = messages.value.map((m) => m.role).lastIndexOf('user')
  messages.value = messages.value.slice(0, lastUserIdx)
  await sendMessage(lastUser.content)
}

function onKeydown(e) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    sendMessage()
  }
}

onMounted(() => {
  ensureSession().catch((err) => console.error(err))
})
</script>

<template>
  <div class="app">
    <aside class="sidebar">
      <button class="new-chat" :disabled="loading" @click="createSession">
        <span class="plus">+</span>
        新建对话
      </button>

      <div class="session-list">
        <div
          v-for="s in sessions"
          :key="s.id"
          class="session-item"
          :class="{ active: s.id === sessionId }"
          @click="selectSession(s.id)"
        >
          <input
            v-if="renamingId === s.id"
            v-model="renameValue"
            class="rename-input"
            autofocus
            @click.stop
            @blur="submitRename(s.id)"
            @keydown.enter="submitRename(s.id)"
            @keydown.esc="renamingId = ''"
          />
          <div v-else class="session-title">{{ s.title }}</div>

          <div class="session-ops" @click.stop>
            <button
              title="重命名"
              @click="
                renamingId = s.id;
                renameValue = s.title
              "
            >
              ✎
            </button>
            <button title="删除" @click="deleteSession(s.id)">🗑</button>
          </div>
        </div>
      </div>
    </aside>

    <main class="main">
      <section ref="chatRef" class="chat">
        <div v-if="!messages.length" class="empty">
          <div class="empty-title">有什么可以帮你的吗</div>
          <div class="empty-sub">支持深度思考、联网搜索与 Markdown 流式输出</div>
        </div>

        <div class="chat-inner">
          <div v-for="(m, idx) in messages" :key="idx" class="msg" :class="m.role">
            <div v-if="m.role === 'user'" class="user-text">{{ m.content }}</div>

            <template v-else>
              <details
                v-if="m.thinking"
                class="thinking"
                :open="loading && idx === messages.length - 1"
              >
                <summary>已深度思考</summary>
                <pre>{{ m.thinking }}</pre>
              </details>

              <div
                class="markdown"
                v-html="
                  renderMarkdown(
                    m.content || (loading && idx === messages.length - 1 ? '思考中…' : ''),
                  )
                "
              />

              <div v-if="m.content && !(loading && idx === messages.length - 1)" class="msg-actions">
                <button @click="copyText(m.content)">复制</button>
                <button v-if="idx === messages.length - 1" @click="regenerate">重新生成</button>
              </div>
            </template>
          </div>
        </div>
      </section>

      <div class="composer-wrap">
        <div class="composer">
          <textarea
            v-model="input"
            rows="2"
            placeholder="给 DeepSeek 发送消息"
            :disabled="loading"
            @keydown="onKeydown"
          />

          <div class="composer-bar">
            <div class="left-tools">
              <button
                type="button"
                class="chip"
                :class="{ on: deepThinking }"
                @click="deepThinking = !deepThinking"
              >
                ✦ 深度思考
              </button>
              <button
                type="button"
                class="chip"
                :class="{ on: webSearch }"
                @click="webSearch = !webSearch"
              >
                🌐 联网搜索
              </button>
            </div>

            <div class="right-tools">
              <select v-model="model" class="model-select">
                <option value="flash">DeepSeek-V4.1-Flash</option>
                <option value="v4-pro">DeepSeek-V4-Pro</option>
              </select>
              <button class="send-btn" :disabled="!canSend" title="发送" @click="sendMessage()">
                ↑
              </button>
            </div>
          </div>
        </div>
      </div>
    </main>
  </div>
</template>
