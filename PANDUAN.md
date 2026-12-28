# Panduan Proyek `armora-mini` — Web AI Agent (Backend FastAPI + LangGraph, Frontend Vue.js)

Proyek: **web AI agent** yang menjawab pertanyaan pengguna dengan bantuan **knowledge graph
REST API milik teman** (repo terpisah). Agent memanggil API graph lewat HTTP, lalu menyusun
jawaban + sitasi sumber memakai LLM.

Pembagian kerja:
- **Repo ini (punyamu)**: backend agent + frontend chat.
- **Repo temanmu**: web/API knowledge graph (FastAPI). Kamu hanya mengonsumsinya lewat REST API.
- Tailscale **tidak wajib**; selama pengembangan cukup `GRAPH_API_BASE_URL` diarahkan ke
  mock / localhost / URL apa pun yang disepakati.

```
┌──────────────────────┐        HTTP /api/v1/ask       ┌────────────────────────────────┐
│  Vue 3 + Vite (web)  │ ────────────────────────────▶ │  FastAPI (backend)             │
│  chat UI :5173       │ ◀──────────────────────────── │  /health, /api/v1/ask  :8001   │
└──────────────────────┘                               │  LangGraph agent + tools       │
                                                       └───────────┬──────────┬─────────┘
                                                                   │          │
                                                    REST API graph │          │ ChatOllama /
                                                                   ▼          ▼ (OpenAI-compatible)
                                                    ┌────────────────────┐  ┌──────────────────┐
                                                    │ Graph API teman    │  │ Ollama :11434    │
                                                    │ (repo terpisah)    │  │ llama3.1:8b      │
                                                    └────────────────────┘  └──────────────────┘
```

---

## 1. Struktur folder

```
armora-mini/
├── .env                        # lokal (jangan commit)
├── .env.example                # template, di-commit
├── .gitignore
├── README.md
├── PANDUAN.md                  # dokumen ini
├── docs/
│   └── api-contract.md         # kontrak REST API graph (hasil kesepakatan dgn teman)
├── backend/
│   ├── pyproject.toml          # poetry + deps
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py             # app FastAPI, CORS, router, GET /health
│   │   ├── config.py           # pydantic-settings dari .env
│   │   ├── api/
│   │   │   ├── __init__.py
│   │   │   └── routes.py       # POST /api/v1/ask  (tipis: request → agent → response)
│   │   ├── schemas/
│   │   │   ├── __init__.py
│   │   │   └── agent.py        # AskRequest, AskResponse, Source
│   │   ├── clients/
│   │   │   ├── __init__.py
│   │   │   ├── graph_client.py # httpx → REST API graph (satu-satunya tempat httpx ke graph)
│   │   │   └── llm.py          # build ChatOllama / ChatOpenAI dari config
│   │   ├── tools/
│   │   │   ├── __init__.py
│   │   │   └── graph_tools.py  # @tool: cari_entitas, ambil_tetangga, traversal
│   │   └── agent/
│   │       ├── __init__.py
│   │       ├── state.py        # TypedDict state turn
│   │       ├── prompts.py      # prompt sistem + aturan sitasi
│   │       └── graph.py        # StateGraph LangGraph
│   ├── scripts/
│   │   └── check_graph.py      # cek koneksi ke API graph (tanpa LLM)
│   └── tests/
│       ├── __init__.py
│       ├── test_health.py
│       └── test_ask.py         # graph_client di-mock
└── web/
    ├── index.html
    ├── package.json
    ├── vite.config.js          # proxy /api → http://localhost:8001
    └── src/
        ├── main.js
        ├── App.vue
        ├── style.css
        ├── services/api.js     # fetch ke /api/v1/ask
        └── components/
            ├── ChatWindow.vue
            ├── MessageList.vue
            └── MessageInput.vue
```

Aturan pembagian tanggung jawab:
- `clients/graph_client.py` = **satu-satunya** file yang tahu URL, endpoint, auth, dan timeout API teman.
- `tools/graph_tools.py` = membungkus method `graph_client` menjadi `@tool` untuk LLM (tanpa logic HTTP).
- `agent/graph.py` = alur LangGraph saja (tidak tahu httpx, hanya panggil tools/LLM).
- `api/routes.py` = tipis: validasi request → panggil agent → return response.
- `web/` = hanya UI; tidak pernah memanggil API graph langsung (semua lewat backend).

---

## 2. Prasyarat

- Python 3.12 + Poetry (sudah ada di mesin).
- Node.js + npm (sudah ada).
- Ollama jalan di `http://localhost:11434` dengan model `llama3.1:8b` (sudah).
- Port: pakai **8001** untuk backend ini (8000 dipakai backend Armora, 8080 Apache, 5173 Vite).

---

## 3. Setup backend

```bash
cd ~/armora-mini
mkdir -p backend && cd backend
poetry init -n --name armora-mini-backend --python "^3.12"
poetry env use /usr/bin/python3.12
poetry add fastapi "uvicorn[standard]" httpx pydantic-settings \
  langchain-core==1.7.3 langgraph==1.2.19 langchain-ollama==1.1.0 python-dotenv
poetry add --group dev pytest ruff mypy
```

Buat `backend/app/__init__.py` dan folder seperti di struktur atas.

---

## 4. `.env`

Di root `~/armora-mini/.env`:

```dotenv
# APP
APP_NAME=armora-mini
APP_HOST=0.0.0.0
APP_PORT=8001
ENVIRONMENT=development
CORS_ORIGINS=http://localhost:5173

# GRAPH API (repo teman)
GRAPH_API_BASE_URL=http://localhost:8000
GRAPH_API_TOKEN=***
GRAPH_API_TIMEOUT_SECONDS=15
GRAPH_API_TOP_K=5

# LLM
LLM_PROVIDER=ollama
LLM_BASE_URL=http://localhost:11434
LLM_MODEL=llama3.1:8b
LLM_API_KEY=***
```

`.env.example`: isi sama tapi `GRAPH_API_TOKEN=` dan `LLM_API_KEY=` dikosongkan.
`.gitignore` minimal: `.env`, `.env.*`, `!.env.example`, `.venv/`, `__pycache__/`, `node_modules/`, `dist/`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`.

`app/config.py`: pakai `pydantic_settings.BaseSettings` dengan nama field huruf kecil
(`graph_api_base_url`, dst.) supaya otomatis membaca env. Jangan hardcode IP/URL di kode.

---

## 5. Kontrak REST API dengan teman (`docs/api-contract.md`)

Sepakati minimal 3 endpoint (sesuaikan dengan `openapi.json` miliknya bila sudah ada):

```
GET {GRAPH_API_BASE_URL}/search?q=<teks>&limit=<n>
  200: [{"id": "...", "label": "...", "type": "entity|document|dataset", "score": 0.9}]

GET {GRAPH_API_BASE_URL}/nodes/{id}/neighbors?limit=<n>
  200: [{"source": "A", "relation": "terkait", "target": "B", "evidence": "..."}]

GET {GRAPH_API_BASE_URL}/nodes/{id}/traversal?depth=<2>&limit=<n>
  200: {"nodes": [...], "edges": [...]}
```

Aturan yang perlu disepakati:
- Auth: header `Authorization: Bearer <GRAPH_API_TOKEN>` (atau sepakati lain).
- Batas `limit` dan bentuk error (`{"detail": "..."}` ala FastAPI).
- Timeout disarankan 15 detik.

Sementara API teman belum siap: buat `scripts/check_graph.py` dengan data mock / atur
`GRAPH_API_BASE_URL` ke server palsu (mis. `python -m http.server` + file JSON statis),
lalu di `tests/` mock `graph_client`.

---

## 6. Urutan implementasi backend

1. `app/config.py` — Settings: `app_name`, `app_host`, `app_port`, `cors_origins` (list), `graph_api_base_url`, `graph_api_token`, `graph_api_timeout_seconds`, `graph_api_top_k`, `llm_provider`, `llm_base_url`, `llm_model`, `llm_api_key`.
2. `app/schemas/agent.py` —
   ```python
   class AskRequest(BaseModel):
       question: str = Field(min_length=1, max_length=2000)

   class Source(BaseModel):
       type: Literal["graph", "web"] = "graph"
       id: str | None = None
       label: str | None = None
       excerpt: str | None = None
       relation: str | None = None

   class AskResponse(BaseModel):
       answer: str
       sources: list[Source] = []
   ```
3. `app/clients/graph_client.py` — `httpx.AsyncClient`; method:
   - `async def search_nodes(self, query: str, limit: int | None = None) -> list[dict]`
   - `async def get_neighbors(self, node_id: str, limit: int | None = None) -> list[dict]`
   - `async def traverse(self, node_id: str, depth: int = 2) -> dict`
   Semua respons divalidasi Pydantic/`model_validate`, error dikembalikan sebagai list kosong + log (jangan crash seluruh request).
4. `scripts/check_graph.py` — jalankan `asyncio.run` → panggil `search_nodes("...")` lalu print hasil; dipakai untuk memastikan `.env` + API teman benar sebelum menyentuh agent.
5. `app/clients/llm.py` — `build_model()`: kalau `llm_provider == "ollama"` → `ChatOllama(model=..., base_url=..., temperature=0.1)`; kalau `openai` → `ChatOpenAI(...)`. (Pola sama seperti repo Armora `assistant/service/runtime.py`.)
6. `app/tools/graph_tools.py` — `@tool` (dari `langchain_core.tools`):
   - `cari_entitas(query: str) -> str` (panggil `search_nodes`, kembalikan JSON ringkas)
   - `ambil_tetangga(node_id: str) -> str`
   - `traversal_graph(node_id: str, depth: int = 2) -> str`
   Tools harus async / sinkron sesuai `graph_client` (bisa pakai `asyncio.run` di sync tool atau definisikan async tool).
7. `app/agent/state.py` — `TypedDict`:
   ```python
   class AgentState(TypedDict):
       question: str
       contexts: list[dict]     # hasil graph (node + relasi)
       answer: str
       sources: list[dict]
       valid: bool
   ```
8. `app/agent/prompts.py` — prompt sistem: "Jawab hanya berdasarkan konteks graph yang diberikan. Sebutkan node/relasi yang dikutip. Kalau konteks kosong, katakan tidak ditemukan di knowledge graph." + format sitasi.
9. `app/agent/graph.py` — LangGraph `StateGraph(AgentState)`:
   ```
   START → cari_graph → jawab → validasi → END
   ```
   - `cari_graph`: ekstrak kata kunci / panggil `cari_entitas` + `ambil_tetangga` (atau traversal) → isi `contexts`.
   - `jawab`: panggil LLM dengan prompt + contexts → `answer` + `sources`.
   - `validasi`: cek answer tidak kosong dan sitasi ada; gagal → pesan fallback.
   Compile: `graph.compile()`; sediakan fungsi `async def ask(question: str) -> AskResponse`.
   (Bisa mulai tanpa LLM dulu: node `jawab` mengembalikan template string, baru sambungkan model.)
10. `app/api/routes.py` — `APIRouter(prefix="/api/v1")`; `@router.post("/ask", response_model=AskResponse)` → `return await ask_agent(payload.question)`.
11. `app/main.py` — `FastAPI(title="Armora Mini")`, `CORSMiddleware` dari `settings.cors_origins`, include router, `GET /health` → `{"status": "ok"}`.

Jalankan backend:

```bash
cd ~/armora-mini/backend
poetry run uvicorn app.main:app --reload --host 0.0.0.0 --port 8001
```

Tes awal:

```bash
curl -s http://localhost:8001/health
curl -s -X POST http://localhost:8001/api/v1/ask \
  -H 'Content-Type: application/json' \
  -d '{"question": "Apa hubungan X dan Y?"}'
```

---

## 7. Setup & struktur frontend (Vue.js)

Vue 3 + Vite (JavaScript murni; TypeScript opsional):

```bash
cd ~/armora-mini
npm create vite@latest web -- --template vue
cd web
npm install
npm run dev        # http://localhost:5173
```

`web/vite.config.js` — tambahkan proxy supaya tidak perlu CORS saat dev:

```js
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://localhost:8001', changeOrigin: true },
      '/health': { target: 'http://localhost:8001', changeOrigin: true },
    },
  },
})
```

Kalau tidak pakai proxy (mis. build produksi), set `VITE_API_BASE_URL=http://localhost:8001`
di `web/.env` dan baca via `import.meta.env.VITE_API_BASE_URL`; pastikan `CORS_ORIGINS` di
`.env` backend memuat origin frontend.

Rancangan file Vue:
- `src/services/api.js`
  ```js
  export async function askAgent(question) {
    const res = await fetch('/api/v1/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question }),
    })
    if (!res.ok) throw new Error('Gagal memanggil agent: ' + res.status)
    return res.json() // { answer, sources }
  }
  ```
- `src/App.vue` — menyimpan `messages` (list `{role, content, sources}`), `loading`;
  kirim pertanyaan → tampilkan pesan user → panggil `askAgent` → tambahkan balasan bot.
  Tangani error dengan bubble pesan error.
- `src/components/ChatWindow.vue` — layout chat + auto-scroll ke bawah.
- `src/components/MessageList.vue` — daftar pesan user/bot; tampilkan `sources` sebagai
  daftar kecil di bawah jawaban bot (label/id/excerpt).
- `src/components/MessageInput.vue` — textarea/input + tombol kirim; disabled saat `loading`;
  Enter mengirim, Shift+Enter baris baru.
- `src/style.css` — styling sederhana (bubble user kanan, bot kiri, maksimal lebar, font nyaman).

Fitur yang disarankan (tahap awal): indikator "AI sedang mencari di knowledge graph…",
tombol "Kirim", daftar sumber yang bisa diklik (kalau temanmu punya URL node di web graph),
riwayat chat in-memory (tanpa DB dulu).

---

## 8. Menjalankan semuanya

```bash
# Terminal 1: Ollama sudah jalan sebagai service; cek
curl http://localhost:11434/api/tags

# Terminal 2: backend
cd ~/armora-mini/backend
poetry run uvicorn app.main:app --reload --host 0.0.0.0 --port 8001

# Terminal 3: frontend
cd ~/armora-mini/web
npm run dev
```

Buka `http://localhost:5173` → ketik pertanyaan → jawaban + sumber muncul.
Swagger backend: `http://localhost:8001/docs`.

---

## 9. Testing & kualitas

- `backend/tests/test_health.py` — `TestClient(app).get("/health")` → 200.
- `backend/tests/test_ask.py` — mock `graph_client` (monkeypatch) + matikan LLM / pakai
  node jawab stub; uji `POST /api/v1/ask` mengembalikan `{answer, sources}`.
- `scripts/check_graph.py` — tes koneksi API teman manual.
- Jalankan: `cd backend && poetry run pytest && poetry run ruff check app tests`.
- Frontend: cek manual di browser; opsional `npm run build`.

---

## 10. Milestone

- [ ] Folder `backend/` + poetry + `.env` + `config.py`
- [ ] `schemas/agent.py` + `main.py` + `/health` + `/api/v1/ask` (stub)
- [ ] `clients/graph_client.py` + `scripts/check_graph.py` (mock/local dulu)
- [ ] `tools/graph_tools.py` + `clients/llm.py`
- [ ] `agent/` (state, prompts, graph) terhubung ke LLM Ollama
- [ ] Frontend Vue chat manggil `/api/v1/ask` dan menampilkan `answer` + `sources`
- [ ] Ganti `GRAPH_API_BASE_URL` ke API asli teman, tes end-to-end
- [ ] `tests/` + README + docs/api-contract.md

---

## 11. Troubleshooting

- `Connection refused` ke :11434 → Ollama belum jalan / model belum di-pull (`ollama list`).
- Port 8000/8080 bentrok → pakai 8001 untuk backend ini; 8080 itu Apache di mesin ini.
- CORS error di browser → pastikan `CORS_ORIGINS=http://localhost:5173` di `.env` backend, atau pakai proxy Vite.
- Vite proxy 404/502 → backend belum jalan di :8001 atau path tidak cocok.
- 422 dari `/api/v1/ask` → body harus `{"question": "..."}` (JSON valid).
- API graph error/timeout → log di `graph_client`, kembalikan `sources=[]` dan jawaban sopan.
- `cosine_similarity requires numpy` (kalau kelak pakai InMemoryVectorStore) → `poetry add numpy`.
