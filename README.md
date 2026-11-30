# ⚡ OmniLocal AI

<p align="center">
  <img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License MIT">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB.svg" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/React-19-61DAFB.svg" alt="React 19">
  <img src="https://img.shields.io/badge/Android-Capacitor%208-3DDC84.svg" alt="Capacitor Android">
  <img src="https://img.shields.io/badge/Engine-llama.cpp%20Auto--Bootstrap-orange.svg" alt="llama.cpp Auto-Bootstrap">
  <img src="https://img.shields.io/badge/PRs-welcome-brightgreen.svg" alt="PRs Welcome">
  <a href="https://star-history.com/#todda98/omnilocal-ai&Date"><img src="https://img.shields.io/github/stars/todda98/omnilocal-ai?style=social" alt="GitHub Stars"></a>
</p>

<p align="center">
  <strong>Turn your workstation GPU into your private mobile AI workstation.</strong><br>
  Chat with large GGUF vision models, generate quantized DiT images without node graphs, search the live web with conversation context, and browse/chat with local codebases — all from your phone over LAN or Tailscale VPN.
</p>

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
| **Single-GPU VRAM Arbiter** | N/A | Manual OOM juggling | ✅ **Auto-evicts LLM for Diffusion & frees VRAM** |
| **Headless Image Generation** | ✅ | Complex Node Graphs | ✅ **Clean prompt UI (Qwen-Image 2.1 INT8 / Krea 2)** |
| **Local Codebase Chat on Phone** | ❌ | Desktop IDE only | ✅ **Safe workspace explorer + repo context** |

---

## 📐 Architecture Overview

```mermaid
flowchart TD
    subgraph Client ["📱 Mobile & Web Client (React 19 + Tailwind v4 + Capacitor Android)"]
        UI["Chat & Vision • Media Studio • Projects • Settings"]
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

        API --> Arbiter
        API --> Search
        API --> Proj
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
- **Zero ComfyUI / Zero Node Graphs:** Generate and edit images via pure Hugging Face **Diffusers** (`Qwen-Image 2.1`, `Krea 2 Turbo`, `FLUX.2 Klein 9B`), with automatic PyTorch CUDA + Diffusers installation into `./engines/media_venv/` on first run.
- **Smart Single-GPU Arbitration:** When generating an image on a single GPU, OmniLocal AI automatically unloads the active LLM from VRAM, executes the diffusion pipeline with `cudaMallocAsync` + automatic 4-bit NF4 quantization on memory-constrained systems, and saves outputs to an integrated gallery.
- **Integrated Prompt Enhancer:** Rewrites short ideas into rich photographic prompts via your running local LLM with zero extra VRAM overhead.

### 🌐 3. Contextual Live Web Search (Zero API Keys)
- Built-in privacy-first DuckDuckGo web search that extracts real titles, clean URLs, and snippets.
- **Follow-Up Awareness:** Automatically resolves follow-up pronouns and references from conversation history before searching (so asking *"Are there videos of them?"* after discussing a topic searches with the full subject context).

### 📂 4. Local Codebase & Projects Assistant
- Register local development workspaces and browse directory trees, inspect code files, and ask questions about your repository directly from your phone — protected with strict `Path.relative_to()` traversal guards and system-path allow/deny rules.

### 📱 5. Built for Mobile & Tailscale
- **Dynamic Network Discovery:** Automatically detects your machine's LAN IP and Tailscale VPN IP (`tailscale ip -4`) with zero hardcoded addresses.
- **Capacitor Android Project Included:** Package the responsive React 19 UI as an Android APK or use it directly as a mobile web app.
- **Optional API Token Lock:** Protect remote access with `OMNILOCAL_API_TOKEN` bearer authentication (`Authorization: Bearer <token>`).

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

### 2. Install Backend Dependencies & Launch
**Windows (1-click):**
```cmd
start_server.bat
```

**Linux / macOS / Manual:**
```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000
```

### 3. Open the App
- **Desktop / Local Browser:** `http://127.0.0.1:8000`
- **Phone (LAN or Tailscale):** `http://<your-lan-or-tailscale-ip>:8000`
- On first launch, if `llama-server` isn't already on your system, OmniLocal AI will download it automatically (or you can trigger/monitor setup from **Settings → Engine**).

---

## 📁 Repository Structure

```text
omnilocal-ai/
├── backend/
│   ├── main.py              # FastAPI server, SSE chat stream, auth middleware & REST APIs
│   ├── config.py            # Portable hardware, Python & model directory auto-discovery
│   ├── llama_bootstrap.py   # Automatic ggml-org/llama.cpp GitHub release downloader
│   ├── media_bootstrap.py   # Automatic PyTorch CUDA + Diffusers venv installer
│   ├── llama_manager.py     # llama-server lifecycle, dynamic ports & GPU telemetry
│   ├── media_engine.py      # Async job queue, gallery & LLM↔Diffusion VRAM arbiter
│   ├── direct_engine.py     # Pure Diffusers CUDA runner (Qwen-Image 2.1, Krea 2, FLUX.2)
│   ├── search.py            # Contextual DuckDuckGo search + follow-up query builder
│   ├── projects_manager.py  # Sandboxed codebase browser & dynamic LAN/Tailscale detection
│   ├── prompt_enhancer.py   # Local LLM photography prompt expander
│   ├── database.py          # SQLite persistence (chats, settings, media gallery, projects)
│   └── requirements.txt
├── frontend/
│   ├── src/                 # React 19 + Tailwind CSS v4 + Lucide icons
│   ├── android/             # Capacitor 8 Android Studio project
│   └── package.json
├── start_server.bat         # Windows launcher
├── start_standalone.bat     # Standalone launcher
├── omnilocal_watchdog.ps1   # Windows auto-restart watchdog
├── CHANGELOG.md
└── LICENSE
```

---

## 🗺️ Roadmap

- [x] Automatic `llama.cpp` binary & CUDA runtime bootstrapper (no Ollama required)
- [x] Standalone PyTorch CUDA + Hugging Face Diffusers engine & bootstrapper (zero ComfyUI required)
- [x] Contextual DuckDuckGo live web search with multi-turn follow-up resolution
- [x] GPU VRAM Arbiter (automatic LLM eviction for Diffusion jobs)
- [x] Dynamic LAN, Tailscale VPN, and hardware auto-detection
- [x] Sandboxed local code workspace explorer & repo chat
- [ ] **Optional `stable-diffusion.cpp` lightweight backend** for GGUF-only low-disk setups
- [ ] **Docker & Docker Compose** image for 1-command headless deployment
- [ ] **1-Click Hugging Face GGUF / Safetensors downloader** inside Settings
- [ ] **On-device native mobile inference bridge** (`llama.cpp` ARM64 NDK for offline Android)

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
