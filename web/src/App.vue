<script setup>
import { nextTick, onMounted, ref } from 'vue'
import VueMarkdown from 'vue-markdown-render'

const messages = ref([])
const input = ref('')
const isLoading = ref(false)
const backendStatus = ref('checking') // 'checking' | 'online' | 'offline'
const chatContainer = ref(null)
const inputEl = ref(null)
const sessionId = ref(createSessionId())

function createSessionId() {
  return `web-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

const suggestions = [
  'Apa dasar hukum PP 35 Tahun 2021?',
  'Apakah UU 13 Tahun 2003 masih berlaku?',
  'Peraturan apa saja tentang cipta kerja?',
]

async function checkHealth() {
  try {
    const res = await fetch('/api/health')
    backendStatus.value = res.ok ? 'online' : 'offline'
  } catch {
    backendStatus.value = 'offline'
  }
}

function scrollToBottom() {
  nextTick(() => {
    if (chatContainer.value) {
      chatContainer.value.scrollTop = chatContainer.value.scrollHeight
    }
  })
}

function getSourceKey(source) {
  return source._key || source.key || ''
}

async function sendQuestion(text) {
  const question = (text ?? input.value).trim()
  if (!question || isLoading.value) return

  messages.value.push({
    id: Date.now() + '-u',
    role: 'user',
    text: question,
  })
  input.value = ''
  isLoading.value = true
  scrollToBottom()

  try {
    const res = await fetch('/api/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'include',
      body: JSON.stringify({ question }),
    })

    if (!res.ok) {
      let detail = `HTTP ${res.status}`
      try {
        const errBody = await res.json()
        if (errBody.detail) {
          detail =
            typeof errBody.detail === 'string'
              ? errBody.detail
              : JSON.stringify(errBody.detail)
        }
      } catch {
        // ignore parse error
      }
      throw new Error(detail)
    }

    const data = await res.json()
    backendStatus.value = 'online'
    messages.value.push({
      id: Date.now() + '-a',
      role: 'assistant',
      text: data.answer || 'Tidak dapat menemukan jawaban',
      sources: Array.isArray(data.sources) ? data.sources : [],
      steps: Array.isArray(data.steps) ? data.steps : [],
    })
  } catch (err) {
    messages.value.push({
      id: Date.now() + '-e',
      role: 'assistant',
      isError: true,
      text: `Gagal menghubungi backend agent (${err.message}). Pastikan server FastAPI berjalan di port 8001.`,
      sources: [],
      steps: [],
    })
  } finally {
    isLoading.value = false
    scrollToBottom()
    nextTick(() => inputEl.value?.focus())
  }
}

function handleKeydown(e) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    sendQuestion()
  }
}

async function clearChat() {
  messages.value = []
  await fetch('/history', {
    method: POST,
    credentials: 'include',
  })
  nextTick(() => inputEl.value?.focus())
}

onMounted(() => {
  checkHealth()
  inputEl.value?.focus()
})
</script>

<template>
  <div class="layout">
    <header class="header">
      <div class="header-inner">
        <div class="brand">
          <div class="brand-mark">AM</div>
          <div>
            <div class="brand-title">Armora Mini</div>
            <div class="brand-sub">AI Agent JDIH</div>
          </div>
        </div>

        <div class="header-actions">
          <span class="status-badge" title="Status koneksi ke backend FastAPI">
            <span
              class="status-dot"
              :class="{
                online: backendStatus === 'online',
                offline: backendStatus === 'offline',
              }"
            />
            {{
              backendStatus === 'online'
                ? 'Terhubung'
                : backendStatus === 'offline'
                  ? 'Terputus'
                  : 'Memeriksa...'
            }}
          </span>

          <button
            v-if="messages.length > 0"
            class="btn-ghost"
            type="button"
            @click="clearChat"
          >
            Hapus Chat
          </button>
        </div>
      </div>
    </header>

    <main ref="chatContainer" class="main">
      <div class="chat-container">
        <div v-if="messages.length === 0" class="empty-state">
          <h2>Tanya Peraturan JDIH</h2>
          <p>
            Ajukan pertanyaan mengenai peraturan, status keberlakuan, atau dasar
            hukum berdasarkan data graph.
          </p>
          <div class="suggestions">
            <button
              v-for="item in suggestions"
              :key="item"
              class="suggestion-btn"
              type="button"
              @click="sendQuestion(item)"
            >
              {{ item }}
            </button>
          </div>
        </div>

        <div
          v-for="msg in messages"
          :key="msg.id"
          class="message-row"
          :class="msg.role"
        >
          <div
            class="bubble"
            :class="[msg.role, { error: msg.isError }]"
          >
            <VueMarkdown
              v-if="msg.role === 'assistant' && !msg.isError"
              class="markdown-body"
              :source="msg.text"
              :options="{ breaks: true, linkify: true }"
            />
            <div v-else class="answer-text">{{ msg.text }}</div>

            <div v-if="msg.sources && msg.sources.length > 0" class="sources">
              <div class="section-label">Sumber</div>
              <div class="source-list">
                <component
                  :is="s.source_url ? 'a' : 'span'"
                  v-for="(s, idx) in msg.sources"
                  :key="getSourceKey(s) || idx"
                  :href="s.source_url || undefined"
                  :target="s.source_url ? '_blank' : undefined"
                  :rel="s.source_url ? 'noopener noreferrer' : undefined"
                  class="source-chip"
                  :title="s.title || getSourceKey(s)"
                >
                  <span class="source-key">{{ getSourceKey(s) }}</span>
                  <span v-if="s.title" class="source-title">{{ s.title }}</span>
                </component>
              </div>
            </div>

            <details
              v-if="msg.steps && msg.steps.length > 0"
              class="steps"
            >
              <summary>Langkah agent ({{ msg.steps.length }})</summary>
              <div class="step-list">
                <div
                  v-for="(step, idx) in msg.steps"
                  :key="idx"
                  class="step-item"
                >
                  <div class="step-meta">
                    <span>{{ idx + 1 }}. {{ step.tool }}</span>
                    <span>{{ step.result_count }} hasil</span>
                  </div>
                  <div class="step-args">{{ JSON.stringify(step.args) }}</div>
                </div>
              </div>
            </details>
          </div>
        </div>

        <div v-if="isLoading" class="message-row assistant">
          <div class="bubble assistant">
            <div class="loading-dots" aria-label="Memproses pertanyaan">
              <span />
              <span />
              <span />
            </div>
          </div>
        </div>
      </div>
    </main>

    <footer class="footer">
      <form class="composer" @submit.prevent="sendQuestion()">
        <textarea
          ref="inputEl"
          v-model="input"
          rows="1"
          placeholder="Tulis pertanyaan peraturan..."
          :disabled="isLoading"
          @keydown="handleKeydown"
        />
        <button
          class="btn-send"
          type="submit"
          :disabled="!input.trim() || isLoading"
        >
          Kirim
        </button>
      </form>
      <div class="hint">
        Tekan Enter untuk mengirim, Shift + Enter untuk baris baru.
      </div>
    </footer>
  </div>
</template>
