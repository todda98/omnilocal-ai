# ⚡ OmniLocal AI

<p align="center"><img src="assets/banner.svg" alt="OmniLocal AI — your workstation GPU becomes a private mobile AI suite" width="100%"></p>

<p align="center">
  <img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License MIT">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB.svg" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/React-19-61DAFB.svg" alt="React 19">
  <img src="https://img.shields.io/badge/Android-Capacitor%208-3DDC84.svg" alt="Capacitor Android">
  <img src="https://img.shields.io/badge/Engine-llama.cpp%20Auto--Bootstrap-orange.svg" alt="llama.cpp Auto-Bootstrap">
  <img src="https://img.shields.io/badge/PRs-welcome-brightgreen.svg" alt="PRs Welcome">
  <img src="https://img.shields.io/badge/Personal%20OS-Pantry%20%C2%B7%20Finance%20%C2%B7%20Dashboard-7C3AED.svg" alt="Personal OS">
  <img src="https://img.shields.io/badge/PC%20Agent-Windows-0078D6.svg" alt="PC Agent">
  <img src="https://img.shields.io/badge/OpenAI%20API-Compatible-10A37F.svg" alt="OpenAI API Compatible">
  <a href="https://star-history.com/#todda98/omnilocal-ai&Date"><img src="https://img.shields.io/github/stars/todda98/omnilocal-ai?style=social" alt="GitHub Stars"></a>
</p>

<p align="center">
  <strong>Your GPU. Your rules. Your private AI operating system.</strong><br>
  OmniLocal AI turns your workstation into a private AI powerhouse for every device: chat with large GGUF vision models, talk with a natural voice assistant, generate images without node graphs, search the web with conversation context, control your Windows PC with an approval-gated agent, and run your daily life — pantry, finances, dashboard and local programs — from one mobile-first, self-hosted suite over LAN or Tailscale.<br>
  <em>No subscription. No cloud telemetry. Your data never leaves your network.</em>
</p>

## 🆕 What's New

- **🏠 Personal OS** — local pantry with stock, expiry and shopping list; personal finances with CSV statement import; activity and hardware dashboard; local programs with allowlisted CLI and MCP connectors.
- **🖥️ PC Agent** — a vision-driven Windows copilot that controls mouse and keyboard with batched actions, loop detection and explicit approval gates, plus a standalone widget and launcher.
- **🧠 Smarter memory & agents** — upgraded memory pipeline with metrics, supersede history, agent scheduling, safer tool approvals and model-aware personas.
- **📱 Refreshed mobile-first UI** — new Dashboard, Finance, Pantry and Programs views, task plan cards, detached chat window, faster chat streaming and cleaner setup.

---

## 🌟 Why OmniLocal AI?

Most self-hosted AI tools force you to juggle separate apps and terminal commands:
- **Chat UIs** rarely integrate headless high-res image synthesis with automatic GPU memory arbitration.
- **Image UIs (ComfyUI / A1111)** give you complex node graphs that are painful to use on a smartphone screen.
- **LLM Runners** often require installing external runtimes (like Ollama) or manually compiling `llama.cpp` and matching CUDA DLLs.

**OmniLocal AI unifies them into one mobile-first, self-hosted suite:**

| Capability | Cloud AI | Separate Desktop Tools | ⚡ OmniLocal AI |
| :--- | :---: | :---: | :---: |
| **100% Private & Self-Hosted** | ❌ | ✅ | ✅ **No cloud telemetry** |
| **Zero-Setup LLM Runtime** | N/A | Manual Ollama / build | ✅ **Auto-downloads `llama.cpp` CUDA/CPU binaries** |
| **Mobile-First UI & Android APK** | ✅ | Rarely | ✅ **PWA + Capacitor Android + LAN/Tailscale discovery** |
| **Single-GPU VRAM Arbiter** | N/A | Manual OOM juggling | ✅ **Auto-evicts LLM for Diffusion & pre-warms chat** |
| **Headless Image Generation** | ✅ | Complex Node Graphs | ✅ **Pure Diffusers (`FLUX.2`, `Z-Image`, `Qwen 2.1 INT8`, `SDXL`, LoRA)** |
| **HF Hub Live Discovery** | ❌ | Manual downloads | ✅ **Trending search + real HW fit recommender** |
| **On-Device WebGPU + Local Code Chat** | ❌ | Desktop IDEs only | ✅ **`@mlc-ai/web-llm` on mobile + sandboxed explorer** |
| **Personal OS Built In** | ❌ | Scattered apps | ✅ **Pantry, finances, dashboard, programs & training — local SQLite** |
| **Approval-Gated PC Agent** | ❌ | Separate scripts | ✅ **Vision + real mouse/keyboard + safety gates** |
| **OpenAI-Compatible Gateway** | ✅ | N/A | ✅ **Drop-in `/v1` API powered by your own GPU** |

---

## 📐 Architecture Overview

```mermaid
flowchart TD
    subgraph Client ["📱 Mobile & Web Client (React 19 + Tailwind v4 + Capacitor Android)"]
        UI["Chat & Vision • Media Studio • Personal OS • PC Agent • Projects • Settings"]
        Net["Dynamic LAN / Tailscale Auto-Discovery"]
        UI --> Net
    end

    subgraph Server ["🖥️ Self-Hosted FastAPI Server (:8000)"]
        API["FastAPI REST + SSE Stream + Optional Bearer Auth"]
        Arbiter["GPU VRAM Arbiter (Auto Evict / Swap)"]
        Bootstrap["llama.cpp Auto-Bootstrapper (GitHub Releases)"]
        LlamaMgr["llama-server Process Manager (GGUF + mmproj Vision)"]
        DiffEngine["Standalone Pure-Diffusers Engine (PyTorch CUDA + bitsandbytes)"]
        MediaBoot["PyTorch CUDA + Diffusers Auto-Bootstrapper"]
        Search["Contextual DuckDuckGo Search Engine"]
        Proj["Sandboxed Local Projects Explorer"]
        PersonalOS["Personal OS Modules (Pantry, Finance, Stats, Programs, Training)"]
        PCAgent["PC Agent (Vision, Mouse/Keyboard, Approvals)"]

        API --> Arbiter
        API --> Search
        API --> Proj
        API --> PersonalOS
        API --> PCAgent
        Arbiter --> LlamaMgr
        Bootstrap --> LlamaMgr
        Arbiter --> DiffEngine
        MediaBoot --> DiffEngine
    end

    Net -- "HTTP / SSE (LAN or Encrypted Tailscale)" --> API
```

---

## ✨ Key Features

### 🤖 1. Zero-Install `llama.cpp` Engine & Hot Model Swapping
- **Automatic First-Run Bootstrap:** If `llama-server` is missing, OmniLocal AI automatically fetches the matching `ggml-org/llama.cpp` CUDA or CPU release archive (including CUDA runtime libraries on Windows) into `./bin/` — no Ollama or manual builds required.
- **Vision & Reasoning Support:** Auto-discovers `.gguf` models and `mmproj` vision projectors across Hugging Face Hub cache, `MODELS_DIR`, and local `./models/`.
- **Dynamic Port & GPU Telemetry:** Live VRAM usage, temperature, utilization, and active model status right in the mobile header.

### 🎨 2. 100% Standalone Diffusers Engine & GPU VRAM Arbiter
- **Zero ComfyUI / Zero Node Graphs:** Generate and edit images via pure Hugging Face **Diffusers** (`FLUX.2 Klein 9B`, `Z-Image-Turbo`, `Qwen-Image 2.1 / Turbo INT8 ConvRot`, `SDXL-Turbo`, `Realistic-Vision V5.1`), plus automatic architecture detection for arbitrary `.safetensors` checkpoints (`diffusers` header scan) and optional `.safetensors` **LoRA** loading.
- **Universal Low-VRAM Adaptation:** Automatic PyTorch CUDA + Diffusers + `comfy-kitchen` installation into `./engines/media_venv/`, streaming CUDA loading on `18+ GB` GPUs and `bitsandbytes` 4-bit NF4 + CPU offload on `<18 GB` GPUs.
- **Smart Single-GPU Arbitration:** Automatically unloads the active LLM for image jobs, pre-warms chat in the background afterward, and streams SSE status heartbeats so mobile browsers never time out during VRAM swaps.
- **Gallery Search & Compare:** the local gallery has a prompt/model search bar and a compare mode — pick any two generations and see them side by side with a parameter table (model, steps, CFG, seed, size, prompt); differing values are highlighted.

### 🔍 3. Live Hugging Face Hub Discovery & Hardware Fit
- Built-in trending search bar (`/api/models/discover`) for both **GGUF** chat models and **Diffusers** image models, scoring each candidate against your live GPU VRAM / system RAM (`Optimal`, `Tight / Offload`, `Too Heavy`) with 1-click download.
- Starter GGUF auto-download on fresh clones when no local `.gguf` exists.

### 🌐 4. Contextual Live Web Search (Zero API Keys)
- Built-in privacy-first DuckDuckGo web search that extracts real titles, clean URLs, and snippets.
- **Follow-Up Awareness:** Automatically resolves follow-up pronouns and references from conversation history before searching (so asking *"Are there videos of them?"* after discussing a topic searches with the full subject context).

### 📂 5. Local Codebase & Projects Assistant
- Register local development workspaces and browse directory trees, inspect code files, and ask questions about your repository directly from your phone — protected with strict `Path.relative_to()` traversal guards and system-path allow/deny rules.

### 📱 6. Built for Mobile, WebGPU & Tailscale
- **Dynamic Network Discovery & Tailscale HTTPS:** Automatically detects LAN IP, Tailscale IP, and MagicDNS domain (`run_server.py --https` issues/uses Tailscale TLS certificates so browsers unlock **WebGPU** and high-entropy client hints on mobile).
- **On-Device WebGPU (`@mlc-ai/web-llm`) & Android Native Bridge:** Run compact chat models directly in the phone browser/WebView (`Android` & `Hybrid` modes), while Capacitor `MainActivity` exposes real device model and RAM telemetry.
- **Installable PWA:** full web manifest (icons 192/512 + maskable) and a service worker that caches the app shell for instant loads — API calls are never intercepted, so the live LLM stream always stays fresh.
- **Android completion notifications:** when the APK is backgrounded, finished image generations and chat answers raise a native notification (Capacitor LocalNotifications, permission asked at generation start).
- **API Token Lock (auto al primo avvio):** on first run (missing `backend/config.json`) a strong API token is **auto-generated** and the local web UI picks it up automatically via a loopback-only endpoint (`/api/local-token`). You can also set the secret via `OMNILOCAL_API_TOKEN` (env) or `"api_token"` in `backend/config.json`; clients send it as `Authorization: Bearer <token>` or `X-OmniLocal-Token`. To connect a phone without typing anything, use **QR pairing** (Settings → QR pairing): it encodes server address + token. Binding to a non-localhost host without a token is refused at startup unless `OMNILOCAL_INSECURE_LAN=1` is set explicitly.

### 🔌 7. OpenAI-Compatible API Gateway
- **Drop-in `/v1` endpoints:** `GET /v1/models` and `POST /v1/chat/completions` (streaming SSE and JSON) proxy to your active engine — local llama.cpp, Strata, or any external OpenAI-compatible provider. Point any OpenAI SDK app at `http://<host>:8000/v1` with your API token and it just works. Errors follow the OpenAI error envelope (`{"error": {message, type}}`).

### 🎙️ 8. Live Voice Assistant (Qwen2.5-Omni end-to-end)
- **Speech in, speech out:** Qwen2.5-Omni (3B / 7B) listens and speaks directly in a dedicated GPU worker — no transcription round-trip in end-to-end mode.
- **Live token streaming + live TTS:** over WebSocket the assistant's text streams token-by-token while sentences are synthesized and played as soon as they're complete (edge / Qwen3 / Piper voices), so the first word arrives fast.
- **Barge-in:** tap the orb (or `{"type":"cancel"}` over the socket) mid-turn; the server discards the running generation and resumes listening.
- **Automatic model picking:** before loading, the server measures free VRAM (`nvidia-smi`) and selects the largest Qwen-Omni that fits (7B → 3B); if none fits it returns a clear human-readable message instead of a raw CUDA OOM wall.
- **GPU-free fallback:** when Qwen-Omni doesn't fit, the app automatically falls back to the pipeline mode (Whisper STT + cloud/local TTS) and says so on screen.
- **10 voice languages:** IT, EN, ES, FR, DE, PT, ZH, JA, KO, RU with per-language default voices and native Qwen speakers (Chelsie/Ethan) for English.

### 💾 9. One-Click Backup & Restore
- **Portable zip backup:** `Settings → Backup` exports conversations, settings and config as a single verified zip (`GET /api/backup/export`) and restores it with integrity checks, path-traversal protection and automatic `.bak` safety copies (`POST /api/backup/restore`). Perfect for migrating between machines.

### 🏠 10. Personal OS: Pantry, Dashboard, Programs, Finance & More
A complete local life-management layer, stored in SQLite and migrated automatically on startup (`backend/migrations/`):
- **Pantry** (`/api/pantry`): household stock, minimum thresholds, expiry dates, shopping list and movements. Quantities change **only after explicit confirmation** (draft → preview → `confirmed=true`); the agent can read stock and add list items, but cannot modify quantities without approval.
- **Dashboard** (`/api/stats`): model activity (tokens, messages, tools, most-used models) and machine resources (CPU, RAM, disk, GPU) with history and periodic sampling.
- **Programs** (`/api/programs`): internal apps (Finance, Pantry), local CLI commands behind an allowlist and approval, and MCP connectors with tool discovery. Output is capped and timeouts are configurable.
- **Finance** (`/api/finance`): accounts, categories, transactions, monthly budgets, recurring expenses, portfolio tracking and CSV bank-statement import with preview and duplicate detection.
- **App Factory & Training** (`/api/apps`, `/api/training`): create internal apps from a prompt, sync them safely, and prepare personal LoRA training data with local datasets and evaluation tools.

Design notes: [`docs/adr/0001-personal-os-modules.md`](docs/adr/0001-personal-os-modules.md).

### 🖥️ 11. PC Agent: Your Approval-Gated Desktop Copilot
- **Vision-driven control:** the agent observes the screen, reasons about the next step and acts with real mouse and keyboard input on Windows.
- **Batched, structured actions:** supports single actions and compact batches (up to 12 actions) with loop detection, step limits and time limits — fewer round trips and faster tasks.
- **Safety first:** risky actions pass through an explicit approval gate (`pc_action_gate.py`), with allow/deny rules and confirmation before anything destructive.
- **Ready-to-use widgets:** a standalone desktop widget (`pc_agent_widget.py`) and `avvia-widget-pc.bat` launcher give you a chat-style control surface without opening the main app.
- **Agent catalog & intent routing:** built-in capabilities are discoverable and routed through `pc_agent_intent.py` and `pc_agent_catalog.py`.

---

## 🚀 Quickstart

### Prerequisites
- **Python 3.10+**
- **NVIDIA GPU with CUDA** (or CPU/Metal for LLM-only mode)
- **Node.js 18+** *(only needed if modifying the frontend or building the Android APK)*
- **For Image Generation:** Completely standalone — on first use (or in Settings), OmniLocal AI creates `./engines/media_venv/` and automatically installs the matching **PyTorch CUDA + Hugging Face Diffusers + Transformers + Accelerate** stack (`cu128` / `cu126` based on your GPU architecture). Zero ComfyUI installation required.

### 1. Clone & Configure
```bash
git clone https://github.com/todda98/omnilocal-ai.git
cd omnilocal-ai
```

Optional environment variables:
```bash
# Protect your server when exposed on LAN/Tailscale
export OMNILOCAL_API_TOKEN="your-secret-token"

# Point to custom model folders / Hugging Face cache
export MODELS_DIR="/path/to/your/models"
```

> **Network guard:** binding to `0.0.0.0` (or any LAN/Tailscale IP) **without a token is refused at startup**. A fresh clone satisfies this automatically: the first run generates a strong token in `backend/config.json`. You can also set `OMNILOCAL_API_TOKEN` / `api_token` yourself, or run local-only with `--host 127.0.0.1`. Temporary bypass on a trusted network: `OMNILOCAL_INSECURE_LAN=1`. Generate a strong token with `[guid]::NewGuid().ToString('N')` (PowerShell) or `openssl rand -hex 16`.

### 2. Install Backend Dependencies & Launch
**Windows (1-click):**
```cmd
avvia-server.bat        # or start_server.bat (same, with --reload for development)
```

**Linux / macOS / Manual:**
```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000
```

**Docker (API server only — i worker GPU restano sull'host):**
```bash
cd frontend && npm run build      # 1) compila la SPA
docker compose up -d --build     # 2) server su :8000; config.json + DB nel volume 'omnilocal-data'
```

### 3. Open the App
- **Desktop / Local Browser:** `http://127.0.0.1:8000`
- **Phone (LAN or Tailscale):** `http://<your-lan-or-tailscale-ip>:8000` — download the APK from `http://<your-pc>:8000/api/download-apk`, then scan the **QR pairing** shown on the PC (Settings → QR pairing) to configure address + token in one step (or type them manually in the app's settings).
- **HTTPS (for mobile WebGPU / Client Hints):** run `start_standalone.bat --https` (or `python backend/run_server.py --https`) when Tailscale MagicDNS certs are enabled.
- On first launch, if `llama-server` or a `.gguf` model isn't already on your system, OmniLocal AI bootstraps them automatically.
- **Tests:** `cd backend && pip install -r requirements-dev.txt && python -m pytest` (auth middleware, workspace sandbox, API round-trips).

---

## 📁 Repository Structure

```text
omnilocal-ai/
├── backend/
│   ├── main.py              # Composition root: app, CORS, auth middleware, startup, SPA mount
│   ├── server_core.py       # Shared helpers: config/token, GPU telemetry, workspace sandbox
│   ├── routers/             # Domain routers: system, models, chat, media, projects, voice, agent, mesh, backup, openai_gateway
│   ├── features/            # Personal OS modules: pantry, finance, stats, programs, apps, training
│   ├── migrations/          # Auto-applied SQLite schema migrations for Personal OS
│   ├── tests/               # pytest suite: auth, sandbox, API, backup, memory, Personal OS, PC agent
│   ├── pc_computer_agent.py # Vision-driven Windows PC agent with batched actions
│   ├── pc_action_gate.py    # Allow/confirm safety gate for PC actions
│   ├── pc_agent_widget.py   # Standalone Tkinter PC Agent widget
│   ├── run_server.py        # Portable HTTP / Tailscale HTTPS launcher (LAN token guard)
│   ├── config.py            # Portable hardware, Python & model directory auto-discovery
│   ├── memory_manager.py    # Long-term memory extraction, embeddings & reranking
│   ├── model_hub.py         # Hugging Face Hub live search & hardware fit scorer
│   ├── llama_bootstrap.py   # Automatic llama.cpp binary + GGUF catalog downloader
│   ├── media_bootstrap.py   # Automatic PyTorch CUDA + Diffusers + ConvRot venv installer & header scanner
│   ├── llama_manager.py     # llama-server lifecycle, warm-attach & multi-platform telemetry
│   ├── media_engine.py      # Async job queue, LoRA scan, gallery & LLM↔Diffusion VRAM arbiter
│   ├── direct_engine.py     # Pure Diffusers CUDA runner (FLUX.2, Z-Image, Qwen 2.1 INT8, SDXL, SD1.5)
│   ├── search.py            # Contextual DuckDuckGo search + follow-up query builder
│   ├── qwen_omni_engine.py  # Qwen-Omni worker manager, VRAM auto-pick, audio decode
│   ├── qwen_omni_worker.py  # GPU worker: end-to-end voice chat + token streaming
│   ├── projects_manager.py  # Sandboxed codebase browser & dynamic LAN/Tailscale/DNS detection
│   ├── prompt_enhancer.py   # Local LLM photography prompt expander
│   ├── database.py          # SQLite persistence (chats, settings, media gallery, projects)
│   └── requirements.txt
├── frontend/
│   ├── src/                 # React 19 + WebLLM WebGPU + Tailwind v4 (Chat, Dashboard, Finance, Pantry, Programs, PC Agent)
│   ├── android/             # Capacitor 8 Android project with OmniLocalDevice bridge
│   └── package.json
├── programs/                # Example internal apps (expense tracker)
├── tools/                   # Personal LoRA training and developer utilities
├── docs/                    # Architecture decision records and guides
├── start_server.bat         # Windows launcher (with --reload)
├── avvia-server.bat         # Windows production launcher
├── start_standalone.bat     # Standalone HTTP/HTTPS launcher
├── avvia-widget-pc.bat      # Windows launcher for the standalone PC Agent widget
├── omnilocal_watchdog.ps1   # Windows auto-restart watchdog
├── CHANGELOG.md
└── LICENSE
```

---

## 🗺️ Roadmap

- [x] Automatic `llama.cpp` binary & CUDA runtime bootstrapper + starter GGUF auto-download
- [x] Standalone PyTorch CUDA + Diffusers engine (zero ComfyUI) with universal `.safetensors` detection, ConvRot INT8, LoRA UI, and 4-bit low-VRAM fallback
- [x] Live Hugging Face Hub trending search & hardware fit recommender (`/api/models/discover`)
- [x] On-device WebGPU inference (`@mlc-ai/web-llm`) + Capacitor Android hardware telemetry bridge (`OmniLocalDevice`)
- [x] Contextual DuckDuckGo live web search with multi-turn follow-up resolution
- [x] Dynamic LAN, Tailscale VPN, MagicDNS HTTPS, and sandboxed codebase workspace explorer
- [x] **Closed Community GPU Mesh & Compute Points** (`OMNILOCAL_ROLE=worker`, X25519 E2EE reverse tunnel relay)
- [x] Modular backend split (domain routers + shared core), pytest suite, restrictive CORS defaults & LAN token guard
- [x] **OpenAI-Compatible Chat Gateway** (`/v1/models`, `/v1/chat/completions` — streaming SSE & JSON, drop-in for any OpenAI SDK)
- [x] **One-click portable backup & restore** (verified zip, integrity checks, safety copies)
- [x] **Live voice over WebSocket** (Phase 1: streaming audio in, token streaming + sentence TTS + manual barge-in in Phase 2)
- [x] **VRAM-aware automatic Qwen-Omni model picking** with graceful fallback to pipeline voices
- [x] **Hands-free barge-in** (microphone open while the assistant speaks, Phase 3, with opt-out toggle)
- [x] **Definitive Live pipeline** (2026-12-14): Qwen 35B brain + Qwen3-TTS voice is the only Live mode; the Qwen-Omni end-to-end engine was removed from the Live path because it does not reliably fit in VRAM alongside Strata on a 32 GB GPU
- [x] **Qwen3-TTS natural speaking style** — end-to-end `instruct` wiring (TTS engine → voice pipeline → API), podcast-style default voice, fp16 zero-quantization; VoiceDesign pilot evaluated as optional upgrade (`voice_samples/vd_*.wav`)
- [ ] **Quantized 3B (int8)** so end-to-end voice fits on smaller GPUs alongside other models (investigated: on 16 GB-RAM machines the int8 load exhausts system memory while another model is resident; the auto-fallback to Neural voices remains the safe path)
- [x] **OpenAI image generation gateway** (`/v1/images/generations`, sync poll over the local media job engine, `b64_json`/`url` formats) & burst fallback (sequential `n`)
- [x] **Personal OS modules** — Pantry, Dashboard, Programs, Finance, App Factory and Training with auto-applied SQLite migrations
- [x] **Vision-driven PC Agent** — batched mouse/keyboard actions, loop detection, approval gate, standalone widget and Windows launcher
- [ ] **Docker & Docker Compose** image for 1-command headless deployment
- [ ] **Wear OS "agent body" companion (Samsung Watch)** — push-to-talk voice → STT → agents → spoken answers, with per-agent animated avatars (idle/listening/thinking/speaking); compact `/api/device/ask` endpoint (audio in → audio + transcript + agent action) for light clients (watch now, ESP32 round-screen orb later)

---

## 🤝 Contributing

Contributions, issues, and feature requests are welcome!
- Check [issues](https://github.com/todda98/omnilocal-ai/issues) or open a PR.
- If you find OmniLocal AI useful, **give it a star ⭐** — it helps the project grow and reach more self-hosted AI builders!

---

## 📄 License

Distributed under the **MIT License**. See [LICENSE](LICENSE) for more details.

<p align="center">
  Crafted with ❤️ by <a href="https://github.com/todda98">Matteo Todaro (todda98)</a>
</p>
