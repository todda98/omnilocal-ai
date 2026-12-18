# ⚡ OmniLocal AI

<p align="center"><img src="assets/banner.svg" alt="OmniLocal AI — self-hosted workstation AI & mobile companion" width="100%"></p>

<p align="center">
  <img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License MIT">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB.svg" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/Node.js-24%2B-339933.svg" alt="Node 24+">
  <img src="https://img.shields.io/badge/React-19-61DAFB.svg" alt="React 19">
  <img src="https://img.shields.io/badge/Android-Capacitor%208-3DDC84.svg" alt="Capacitor Android">
  <img src="https://img.shields.io/badge/OpenAI%20API-Compatible-10A37F.svg" alt="OpenAI API Compatible">
</p>

<p align="center">
  <strong>Self-hosted workstation AI suite with local LLM &amp; Diffusers orchestration, personal apps, and mobile access over LAN or Tailscale.</strong><br>
  Run inference on your own NVIDIA GPU (or CPU), pair an Android/PWA client in one QR scan, and keep local data under your own SQLite database — while choosing explicitly when to enable external web search, voice services, or cloud APIs.
</p>

---

## 🧭 Architecture & Capabilities

- **Chat, Reasoning & Multi-Provider Routing (`backend/routers/chat.py`, `llm_providers.py`):** Streams SSE responses from auto-bootstrapped `llama.cpp` (`llama-server`), Strata, or configured OpenAI-compatible cloud providers, plus optional on-device WebGPU inference (`@mlc-ai/web-llm`) on supported phones/browsers.
- **Studio Immagini (`backend/media_engine.py`, `direct_engine.py`):** Headless Hugging Face Diffusers generation (`FLUX.2 Klein`, `Z-Image`, `Qwen-Image`, `SDXL`) with automatic VRAM arbitration against the active LLM and LoRA selection.
- **Agenti & PC Agent (`backend/pc_agent.py`, `pc_action_gate.py`, `pc_computer_agent.py`):** Per-chat persona profiles, sandbox/standard/full workspace access levels, approval gates before sensitive actions, and optional standalone Windows widget (`pc_agent_widget.py`).
- **App & Personal OS (`backend/features/`):** Unified launcher (`App`) for Pantry (`/api/pantry`), Dashboard (`/api/stats`), Programs (`/api/programs`), Expense Tracker iframe (`/apps/expense-tracker/`, local state sync up to 1 MiB UTF-8), and Memory v2 (`backend/memory_manager.py`).
- **OpenAI-Compatible Gateway (`backend/routers/openai_gateway.py`):** Exposes:
  - `GET /v1/models`
  - `POST /v1/chat/completions` (streaming SSE & JSON)
  - `POST /v1/images/generations`

---

## 🔒 Privacy & Outbound Network Matrix

OmniLocal AI stores conversations, settings, pantry/finance records, and memories in local SQLite (`OMNILOCAL_DATA_DIR` / `backend/app_data.db`). **Offline/local operation applies to local chat when external features are disabled.** Specific features connect to third-party services as follows:

| Feature / Function | Destination | Payload Sent | How to Stay Local / Disable |
| :--- | :--- | :--- | :--- |
| **Local Chat (`llama.cpp` / Strata local)** | `127.0.0.1` / local LAN host | Prompts, history, local attachments | Keep `llm_provider = local`; enable `local_only` per persona to block cloud fallbacks. |
| **Live Web Search (`web_search = on`)** | DuckDuckGo, Google News RSS, Open-Meteo (weather) | Normalized search query string / city name | Toggle `Web` off per chat or in Settings → Dati e permessi. |
| **Hub Discovery & Runtime Downloads** | `huggingface.co`, `api.github.com` | Search filter string / release asset download GET | Place `.gguf` files in `./models/` (or `MODELS_DIR`) and skip online discovery/bootstrap downloads. |
| **External LLM Providers (`llm_provider = api`)** | User-configured endpoint (e.g. OpenRouter, OpenAI, Groq) | Prompts, system prompt, API key (`Authorization`) | Leave `llm_provider = local` and keep Supervisor/Advisor off or local. |
| **Edge Neural Voices (`tts_voice = edge:*`)** | Microsoft Edge TTS WebSocket | Spoken text & language tag | Switch Settings → Voce to local `qwen3:*` or `piper:*` voices. |
| **Email / Calendar / External MCP (`@mail`, etc.)** | Google OAuth/Gmail/Calendar, user IMAP/SMTP, configured MCP servers | OAuth tokens / IMAP credentials / MCP tool payloads | Do not configure accounts in Settings → Connessioni (or revoke/remove them). |
| **LAN / Tailscale Remote Sync** | Your LAN or private Tailscale HTTPS MagicDNS (`:8443` / `:8000`) | Encrypted/token-authenticated API traffic | Use `--host 127.0.0.1` for strictly local loopback access. |

> **Security defaults:** Binding `run_server.py` to a non-localhost interface (`0.0.0.0`) refuses startup unless an API token is configured (`OMNILOCAL_API_TOKEN` env var or `api_token` in `backend/config.json`, auto-generated on first desktop run) or explicitly overridden via `OMNILOCAL_INSECURE_LAN=1`.

---

## 🚀 Installation (3 Verified Paths)

### 1. Windows Workstation (Recommended Native Setup)

Prerequisites: **Python 3.10+** (verified with Python 3.12+), **Node.js 24+** (only needed when rebuilding frontend or sub-apps), NVIDIA GPU with CUDA drivers (or CPU fallback).

```powershell
git clone https://github.com/todda98/omnilocal-ai.git
cd omnilocal-ai

# One-click launch (production mode) or auto-reload dev mode:
.\avvia-server.bat
# or:
.\start_server.bat
# or HTTPS over Tailscale MagicDNS (required for mobile WebGPU):
.\start_standalone.bat --https
```

Manual setup from a clean clone:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt

cd frontend
npm install
npm run build
cd ..

cd programs/expense-tracker
npm install
npm run build
cd ../..

python backend/run_server.py --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` in your browser. Press `Ctrl+K` (or `Cmd+K`) anywhere to jump between destinations, recent chats, and workspaces.

---

### 2. Docker & Docker Compose (API Server Only)

> **Scope note:** The container packages the backend API and built web bundles (`OMNILOCAL_PROFILE=full` includes `frontend` + `programs/expense-tracker`; `OMNILOCAL_PROFILE=slim` skips optional `programs/`). GPU workers (`llama-server`, Diffusers, Strata) run natively on the host and can be reached via `http://host.docker.internal:8080/v1` or Linux host networking.

```bash
git clone https://github.com/todda98/omnilocal-ai.git
cd omnilocal-ai

# Full profile (default) stores SQLite DB and media under persistent /data (`OMNILOCAL_DATA_DIR=/data`)
docker compose up -d --build
```

Key environment variables in `docker-compose.yml`:
- `OMNILOCAL_API_TOKEN` — API bearer token (set before exposing beyond localhost)
- `OMNILOCAL_DATA_DIR=/data` — persists `app_data.db` and `media/` on the `omnilocal-data` volume
- `OMNILOCAL_PROFILE=full|slim` — Dockerfile build-arg controlling optional app bundles

---

### 3. Android Companion (PWA or Capacitor Debug APK)

**Option A — PWA (zero Android toolchain):** Open `https://<your-tailscale-dns>:8443` on Chrome Android and tap **Install app**.  
**Option B — Capacitor Android APK (local build):**

Prerequisites: **JDK 17+** and **Android SDK** (`ANDROID_HOME`).

```powershell
cd frontend
npm install
npm run build
npx cap sync android
cd android
.\gradlew.bat assembleDebug
```

The debug APK is generated at `frontend/android/app/build/outputs/apk/debug/app-debug.apk` (the server also serves `omnilocal-ai.apk` at `GET /api/download-apk` when copied to the repo/backend root). Pair your phone once via **Settings → Connessione → QR pairing**.

---

## 🧪 Verification Commands

```powershell
# Backend suite (311+ unit/API/contract tests using isolated TestClient + synthetic fixtures)
cd backend
..\.venv\Scripts\python.exe -m pytest -q

# Frontend lint, unit tests, TypeScript check & production Vite bundle
cd ..\frontend
npm run lint
npm test
npm run build

# Expense Tracker sub-app lint, tests & production bundle
cd ..\programs\expense-tracker
npm run lint
npm test
npm run build
```

---

## 📁 Repository Structure

```text
omnilocal-ai/
├── backend/
│   ├── main.py                  # Composition root: FastAPI app, CORS, auth middleware, SPA mount
│   ├── server_core.py           # Token helpers, ensure_llama_server, GPU telemetry, sandbox guards
│   ├── config.py                # Paths & portable defaults (honors OMNILOCAL_DATA_DIR)
│   ├── routers/                 # system, models, chat, media, projects, voice, agent, mesh, backup, openai_gateway
│   ├── services/                # Pure helper layers (e.g. chat_helpers.py)
│   ├── features/                # pantry, finance, stats, programs, apps (with /apps/<slug>/ dist guard), training
│   └── tests/                   # pytest suite (auth, sandbox, API, SSE contract, packaging, backup, Personal OS)
├── frontend/
│   ├── src/
│   │   ├── lib/                 # navigation, settingsRegistry, searchPalette, chatRouting, chatStreamReducer, sse
│   │   ├── components/          # HeaderBar, Sidebar, BottomNav, SearchPaletteModal, SettingsModal, settings/*
│   │   └── views/               # ChatView, AppsView, MediaStudioView, ProjectsView, AgentsView, ModelHubView, SettingsView
│   ├── tests/                   # node --test specs (navigation, settingsRegistry, searchPalette, chatSseContract, routing)
│   └── android/                 # Capacitor 8 Android shell
├── programs/expense-tracker/    # Standalone sub-app bundled into /apps/expense-tracker/
├── Dockerfile                   # Multi-stage Node 24 + Python 3.12 container (OMNILOCAL_PROFILE=full|slim)
├── docker-compose.yml
├── CHANGELOG.md
├── CONTRIBUTING.md
└── LICENSE
```

---

## 💡 Proposed Repository Metadata (for Manual Approval)

Because remote repository settings are not modified automatically, here is the proposed GitHub **About** description and topics list ready for review:

- **Description:** `Self-hosted AI workstation suite with auto llama.cpp/Diffusers orchestration, OpenAI-compatible /v1 API, personal workspace apps, and LAN/Tailscale mobile companion.`
- **Topics:** `self-hosted`, `llama-cpp`, `local-llm`, `fastapi`, `react`, `diffusers`, `tailscale`, `capacitor`, `openai-compatible`, `personal-ai`

---

## 🤝 Contributing & License

See [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md). Distributed under the **MIT License** — see [LICENSE](LICENSE).
