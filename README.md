# Armora Mini — AI Agent JDIH

Asisten AI berbasis **FastAPI + LangGraph** untuk menjawab pertanyaan seputar peraturan JDIH (Jaringan Dokumentasi dan Informasi Hukum) berdasarkan data graph, dilengkapi antarmuka web sederhana menggunakan **Vue 3 + Vite**.

---

## Struktur Proyek

```text
armora-mini/
├── backend/                # FastAPI + LangGraph AI Agent
│   ├── app/
│   │   ├── agent/          # State, prompt, dan alur LangGraph
│   │   ├── api/            # Endpoint REST (/ask)
│   │   ├── clients/        # Client Graph (mock/http/arango) & LLM
│   │   ├── mocks/          # Data mock peraturan.json
│   │   ├── schemas/        # Schema Pydantic (AskRequest/AskResponse)
│   │   ├── tools/          # Fungsi normalisasi & tool pencarian
│   │   ├── config.py       # Konfigurasi environment
│   │   └── main.py         # Entry point FastAPI (/health)
│   └── pyproject.toml
├── docs/                   # Dokumentasi & diagram alur
│   └── Diagram Flowwchart.png
├── web/                    # Frontend Vue 3 + Vite
│   ├── src/
│   │   ├── App.vue         # UI chat & integrasi API
│   │   ├── main.js
│   │   └── style.css
│   ├── package.json
│   └── vite.config.js      # Proxy /api -> backend :8001
├── .env.example
└── README.md
```

---

## Alur Agent

Agent dibangun menggunakan **LangGraph** (`backend/app/agent/graph.py`):

![Diagram Alur Agent](<docs/Diagram Flowwchart.png>)

---

## Prasyarat

- **Python** `>= 3.12`
- **Poetry** (package manager Python)
- **Node.js** & **npm**

---

## Cara Menjalankan dari Nol

### 1. Siapkan file `.env`

Salin template `.env.example` menjadi `.env` di root proyek:

```bash
cp .env.example .env
```

Sesuaikan nilainya sesuai kebutuhan:

```env
APP_NAME=armora-mini
APP_HOST=0.0.0.0
APP_PORT=8001

# Pilih salah satu mode: mock | http | arango
GRAPH_MODE=mock
GRAPH_API_BASE_URL=http://localhost:8000
GRAPH_API_TOKEN=
GRAPH_API_TIMEOUT_SECONDS=15

# Diperlukan jika GRAPH_MODE=arango
# ARANGO_URL=http://127.0.0.1:8529
# ARANGO_DB=jdih
# ARANGO_USERNAME=jdih_reader
# ARANGO_PASSWORD=<PASSWORD_ANDA>
# ARANGO_TIMEOUT_SECONDS=15

# LLM 
LLM_PROVIDER=
LLM_BASE_URL=
LLM_MODEL=
LLM_API_KEY=

# Batas maksimum iterasi pemanggilan tool
AGENT_MAX_TOOL_ROUNDS=3
```

> Untuk pengujian cepat tanpa server Graph API atau ArangoDB, biarkan `GRAPH_MODE=mock` (menggunakan data contoh di `backend/app/mocks/peraturan.json`).

### 2. Jalankan Backend (FastAPI)

Buka terminal pertama, lalu masuk ke folder `backend/`:

```bash
cd backend
poetry install
poetry run uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
```

> **Catatan:** Perintah `uvicorn` harus dijalankan dari dalam folder `backend/` karena `app/config.py` membaca file `../.env`.

Backend akan berjalan di `http://localhost:8001`.

### 3. Jalankan Frontend (Vue 3 + Vite)

Buka terminal kedua, lalu masuk ke folder `web/`:

```bash
cd web
npm install
npm run dev
```

Frontend akan berjalan di `http://localhost:5173`.
Vite secara otomatis mem-proxy semua request `/api/*` ke backend `http://localhost:8001/*` (dapat diubah lewat environment variable `VITE_API_TARGET`).

### 4. (Opsional) Akses dari Jaringan Lokal / Tailscale

`web/vite.config.js` sudah dikonfigurasi dengan `host: '0.0.0.0'` dan `allowedHosts: true`, sehingga perangkat lain di jaringan LAN atau **Tailscale** dapat langsung mengakses lewat:

```text
http://<IP-Tailscale-Anda>:5173
```

Cek IP Tailscale dengan perintah `tailscale ip -4`. Port `8001` tidak perlu dibuka karena frontend mengakses backend melalui proxy Vite.

---

## Contoh Request

### 1. Cek Kesehatan Backend (`GET /health`)

```bash
curl http://localhost:8001/health
```

Contoh response:

```json
{
  "status": "ok",
  "app": "armora-mini"
}
```

### 2. Tanya Agent (`POST /ask`)

```bash
curl -X POST http://localhost:8001/ask \
  -H "Content-Type: application/json" \
  -d '{
    "question": "Apa dasar hukum PP 35 Tahun 2021?",
    "session_id": "demo-1"
  }'
```

*(Field `session_id` bersifat opsional. Jika diisi, backend menyimpan hingga 5 riwayat percakapan terakhir untuk pertanyaan lanjutan dalam sesi yang sama.)*

Contoh response:

```json
{
  "answer": "Dasar hukum Peraturan Pemerintah Nomor 35 Tahun 2021 tentang Perjanjian Kerja Waktu Tertentu (`pp-35-2021`) adalah Undang-Undang Nomor 13 Tahun 2003 tentang Ketenagakerjaan (`uu-13-2003`).",
  "sources": [
    {
      "_key": "pp-35-2021",
      "title": "Peraturan Pemerintah Nomor 35 Tahun 2021 tentang Perjanjian Kerja Waktu Tertentu",
      "source_url": "https://peraturan.go.id/pp-35-2021"
    },
    {
      "_key": "uu-13-2003",
      "title": "Undang-Undang Nomor 13 Tahun 2003 tentang Ketenagakerjaan",
      "source_url": "https://peraturan.go.id/uu-13-2003"
    }
  ],
  "steps": [
    {
      "tool": "search_regulations",
      "args": {
        "reg_type": "PP",
        "number": "35",
        "year": "2021",
        "q": null
      },
      "result_count": 1
    },
    {
      "tool": "search_legal_basis",
      "args": {
        "regulation_key": "pp-35-2021",
        "max_depth": 2
      },
      "result_count": 1
    }
  ]
}
```

### 3. Contoh Pertanyaan Lain (Mode Mock)

- **Cek status peraturan:**
  ```bash
  curl -X POST http://localhost:8001/ask \
    -H "Content-Type: application/json" \
    -d '{"question": "Apakah UU 13 Tahun 2003 masih berlaku?", "session_id": "demo-1"}'
  ```
- **Cari berdasarkan topik:**
  ```bash
  curl -X POST http://localhost:8001/ask \
    -H "Content-Type: application/json" \
    -d '{"question": "Peraturan apa saja tentang cipta kerja?", "session_id": "demo-2"}'
  ```
- **Pertanyaan lanjutan (memanfaatkan `session_id`):**
  ```bash
  curl -X POST http://localhost:8001/ask \
    -H "Content-Type: application/json" \
    -d '{"question": "Apa dampaknya?", "session_id": "demo-1"}'
  ```
