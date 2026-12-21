<p align="center">
  <img src="frontend/public/icons/logo-circle.png" alt="OmniLocal AI Emblem" width="96" height="96">
</p>

<h1 align="center">OmniLocal AI</h1>

<p align="center">
  <a href="https://github.com/todda98/omnilocal-ai/actions/workflows/ci.yml"><img src="https://github.com/todda98/omnilocal-ai/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI status"></a>
  <a href="https://github.com/todda98/omnilocal-ai/releases"><img src="https://img.shields.io/github/v/release/todda98/omnilocal-ai" alt="Latest release"></a>
  <img src="https://img.shields.io/badge/License-AGPL%20v3%20%2B%20Commercial-blue.svg" alt="License AGPL-3.0 + Commercial">
  <img src="https://img.shields.io/badge/Windows-Desktop%20.exe-0078D4.svg" alt="Windows Desktop App">
  <img src="https://img.shields.io/badge/Android-Capacitor%208%20APK-3DDC84.svg" alt="Capacitor Android">
  <img src="https://img.shields.io/badge/MCP%202.0-Lazy%20Schemas%20%26%20ui%3A%2F%2F-7C3AED.svg" alt="MCP 2.0">
  <img src="https://img.shields.io/badge/Agent%20Skills-SKILL.md-146553.svg" alt="Agent Skills">
  <img src="https://img.shields.io/badge/OpenAI%20API-Compatible-10A37F.svg" alt="OpenAI API Compatible">
</p>

<p align="center">
  <strong>Self-hosted, hardware-agnostic Personal AI OS — Desktop App (Windows .exe), Web UI, and Android Companion over LAN or Tailscale.</strong><br>
  Run local LLMs (<code>llama.cpp</code>, Ollama, LM Studio, Strata, vLLM, ninfer-v100) or external APIs per agent, extend with open-standard <code>SKILL.md</code> &amp; MCP 2.0 lazy tool loading, build internal micro-apps, and keep sensitive personal data strictly local in SQLite.
</p>

---

## 🖼️ Screenshots

| Dark Ocean Workspace | Light Forest Workspace |
| :---: | :---: |
| ![OmniLocal Dark Ocean Home](docs/screenshots/01-home-dark-ocean.png) | ![OmniLocal Light Forest Home](docs/screenshots/02-home-light-forest.png) |

| Engine-Agnostic Providers & Auto-Discovery | Clean-Room Plugins, Skills (`SKILL.md`) & Hooks |
| :---: | :---: |
| ![API and Local Server Auto-Discovery](docs/screenshots/03-settings-providers.png) | ![Plugins, Skills, Rules and Hooks](docs/screenshots/04-plugins-skills.png) |

| Domain-Isolated Personal Agents (`local_only` Lock) | Programs & App Factory (Internal Web Apps) |
| :---: | :---: |
| ![Personal Domain Agents](docs/screenshots/05-agents-studio.png) | ![Programs and App Factory](docs/screenshots/06-programs-app-factory.png) |

---

## 🧭 Architecture & Capabilities (v2)

- **Native Windows Desktop App (`desktop/omnilocal_desktop.py`, `OmniLocal.exe`):** Lightweight (~19 MB) Edge WebView2 desktop shell with System Tray, global `Alt+Space` toggle, Windows 11 DWM titlebar synced live to all 5 themes/palettes (Light & Dark), single-instance guard, and auto-managed hidden backend.
- **Engine-Agnostic LLM Orchestration (`backend/routers/chat.py`, `llm_providers.py`, `llama_manager.py`):**
  - Built-in **`llama.cpp` GGUF** bootstrapper with automatic hardware profiles, Flash Attention, quantized KV cache, PLE/MTP support, and integrated **Hugging Face Model Hub** browser.
  - **Local OpenAI-Compatible API Server** auto-discovery for **Ollama (`:11434`)**, **LM Studio (`:1234`)**, **Strata (`:18500`)**, **ninfer-v100 (`:8080`)**, and **vLLM (`:8001`)**.
  - **External Cloud APIs** (OpenRouter, OpenAI, Groq, custom endpoints) with encrypted API key storage.
  - Optional **on-device WebGPU** inference (`@mlc-ai/web-llm`) on supported phones and browsers.
- **Per-Agent Multi-Runtime & Privacy Lock (`backend/personas.py`, `AgentsView.tsx`):**
  - Domain-isolated agents (`@salute`, `@mail`, `@coach`, `@casa`, `@coder`, etc.) with custom names, avatars, voices, and per-domain memories.
  - Each agent can run independently on **`Auto`**, **`Local GPU`**, **`External API`**, or **`CLI Agent`** (`agy`, `codex`, `claude`, `gemini`, custom command).
  - Sensitive domains can enforce a **`local_only` Privacy Lock**: with `local_only` active the backend blocks external LLM targets, web search, MCP, CLI agents, network tools and Edge TTS. Details, tests and known gaps are in [docs/PRIVACY_ENFORCEMENT.md](docs/PRIVACY_ENFORCEMENT.md).
- **Clean-Room Extensions & MCP 2.0 (`backend/extensions_engine.py`, `mcp_client.py`):**
  - **Agent Skills (`SKILL.md`)** with **Progressive Disclosure** (only name + short description in the system prompt; full markdown loaded on demand via `read_skill`), plus 1-click **Import from Local Folder or GitHub URL**.
  - Hierarchical **`AGENTS.md` / `OMNILOCAL.md` rules**, **pre/post-tool lifecycle hooks** (`hooks.json`), and a toggleable **Plugin Manager** with starter bundles.
  - **MCP 2.0 Lazy Tool Schemas:** Automatically switches servers with `>6` tools (including 50–200+ tool servers like REA) into a compact index + on-demand schema loader so local models never overflow context. Supports `mcp_config.json` import/export and sandboxed **`ui://` MCP Apps (SEP-1865)**.
- **Active Memory v2, Voice Studio & Media Studio:**
  - Persistent domain memories with inline chat pills (edit/delete straight from messages) + automatic conversation compaction.
  - Local **Qwen3-TTS** voice design/cloning & real-time Live Voice pipeline.
  - Headless **Diffusers Studio** (`FLUX.2 Klein`, `Z-Image`, `Qwen-Image`, `SDXL`) with automatic VRAM arbitration.
- **Personal OS & App Factory (`backend/features/`):** Unified launcher (`App`) for Dashboard, Pantry, Expense Tracker (`/apps/expense-tracker/`), and **App Factory** (`Programs → App Web Interna`) to spin up custom local HTML/JS micro-apps with shared SQLite state (`window.OmniApp`).
- **OpenAI-Compatible Gateway (`backend/routers/openai_gateway.py`):** Exposes `GET /v1/models`, `POST /v1/chat/completions`, and `POST /v1/images/generations`.

---

## 🔒 Privacy & Outbound Network Matrix

OmniLocal AI stores conversations, settings, pantry/finance records, and memories in local SQLite (`OMNILOCAL_DATA_DIR` / `backend/app_data.db`). **Offline/local operation applies to local chat when external features are disabled.** Specific features connect to third-party services as follows:

| Feature / Function | Destination | Payload Sent | How to Stay Local / Disable |
| :--- | :--- | :--- | :--- |
| **Local Chat (`llama.cpp` / Strata local)** | `127.0.0.1` / local LAN host | Prompts, history, local attachments | Keep `llm_provider = local`; enable `local_only` per persona to block cloud fallbacks. |
| **Live Web Search (`web_search = on`)** | DuckDuckGo, Google News RSS, Open-Meteo (weather) | Normalized search query string / city name | Toggle `Web` off per chat or in Settings → Dati e permessi; blocked automatically when `local_only` is active. |
| **Hub Discovery & Runtime Downloads** | `huggingface.co`, `api.github.com` | Search filter string / release asset download GET | Place `.gguf` files in `./models/` (or `MODELS_DIR`) and skip online discovery/bootstrap downloads. Not blocked by `local_only`. |
| **External LLM Providers (`llm_provider = api`)** | User-configured endpoint (e.g. OpenRouter, OpenAI, Groq) | Prompts, system prompt, API key (`Authorization`) | Leave `llm_provider = local` and keep Supervisor/Advisor off or local; blocked per profile when `local_only` is active. |
| **CLI Agents (`claude`, `codex`, `gemini`, etc.)** | External CLI executable | Prompt and conversation context passed to the CLI | Use a local model instead; blocked per profile when `local_only` is active. |
| **Edge Neural Voices (`tts_voice = edge:*`)** | Microsoft Edge TTS WebSocket | Spoken text & language tag | Switch Settings → Voce to local `qwen3:*` or `piper:*` voices; Edge and cloud fallbacks are blocked when `local_only` is active. |
| **Email / Calendar / External MCP (`@mail`, etc.)** | Google OAuth/Gmail/Calendar, user IMAP/SMTP, configured MCP servers | OAuth tokens / IMAP credentials / MCP tool payloads | Do not configure accounts in Settings → Connessioni (or revoke/remove them); blocked when `local_only` is active. |
| **LAN / Tailscale Remote Sync** | Your LAN or private Tailscale HTTPS MagicDNS (`:8443` / `:8000`) | Encrypted/token-authenticated API traffic | Use `--host 127.0.0.1` for strictly local loopback access. |

> **Security defaults:** Binding `run_server.py` to a non-localhost interface (`0.0.0.0`) refuses startup unless an API token is configured (`OMNILOCAL_API_TOKEN` env var or `api_token` in `backend/config.json`, auto-generated on first desktop run) or explicitly overridden via `OMNILOCAL_INSECURE_LAN=1`.

### Known Limitations (privacy)

`local_only` is a backend application-level lock, not a system firewall. Even with it active, these paths are not covered yet: model/runtime downloads and updates (`llama_bootstrap.py`, `model_hub.py`, `direct_engine.py`, `extensions_engine.py`), the OpenAI-compatible gateway (`routers/openai_gateway.py`), some frontend TTS callers that omit the `local_only` flag, and model/memory extraction if an external global target is configured. See [docs/PRIVACY_ENFORCEMENT.md](docs/PRIVACY_ENFORCEMENT.md#cosa-local_only-non-garantisce) for file references.

---

## 🚀 Installation (3 Verified Paths)

### 1. Windows Workstation (Recommended Native Setup)

Prerequisites: **Python 3.10+** (verified with Python 3.12+), **Node.js 24+** (only needed when rebuilding frontend or sub-apps), NVIDIA GPU with CUDA drivers (or CPU fallback).

```powershell
git clone https://github.com/todda98/omnilocal-ai.git
cd omnilocal-ai

# Build the standalone Windows Desktop App (OmniLocal.exe ~19 MB):
powershell -ExecutionPolicy Bypass -File .\desktop\build_exe.ps1

# One-click server launch (production mode) or auto-reload dev mode:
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
# Backend suite (pytest; coverage e soglia sono verificate in CI)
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
├── desktop/                     # Native Windows Desktop App (pywebview Edge WebView2, tray, Alt+Space, DWM titlebar)
├── docs/screenshots/            # Verified UI screenshots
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

See [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md).

OmniLocal AI is dual-licensed under **GNU AGPL-3.0** (free and open source for self-hosting, inspection, modification, and community use) and an optional **Commercial License** for proprietary/hosted/white-label distributions — see [LICENSE](LICENSE).
