# ⚡ OmniLocal AI

<p align="center">
  <img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License MIT">
  <img src="https://img.shields.io/badge/Python-3.10%2B-blue.svg" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/CUDA-12%2B%20%7C%2013-green.svg" alt="CUDA Ready">
  <img src="https://img.shields.io/badge/Android-Snapdragon%208%20Elite-orange.svg" alt="Android S25 Ultra">
  <img src="https://img.shields.io/badge/PRs-welcome-brightgreen.svg" alt="PRs Welcome">
  <a href="https://star-history.com/#todda98/omnilocal-ai&Date"><img src="https://img.shields.io/github/stars/todda98/omnilocal-ai?style=social" alt="GitHub Stars"></a>
</p>

<p align="center">
  <strong>The Private Edge-to-Server AI Suite.</strong><br>
  Run ultra-fast LLMs & mobile diffusion 100% offline on your phone (Galaxy S25 Ultra / Snapdragon 8 Elite / iOS), while seamlessly streaming deep 27B+ reasoning and INT8 DiT diffusion from your private GPU server.
</p>

---

## 🌟 Why OmniLocal AI?

Most AI solutions force a frustrating trade-off:
- **Cloud APIs** compromise your privacy, charge per token, and require internet.
- **Desktop AI (Ollama / ComfyUI / LM Studio)** ties you to your desk and requires manual configuration of complex nodes or servers.
- **Mobile AI** is constrained by phone memory and thermal throttling.

**OmniLocal AI bridges the gap with a unified Edge-to-Server hybrid architecture:**

| Feature | Cloud AI (OpenAI/Midjourney) | Desktop Only (LM Studio/ComfyUI) | OmniLocal AI |
| :--- | :---: | :---: | :---: |
| **100% Data Privacy** | ❌ | ✅ | ✅ **100% Private & Self-Hosted** |
| **Edge Offline on Phone** | ❌ | ❌ | ✅ **Gemma 4B / Qwen 3B in Mobile RAM** |
| **Deep GPU Offloading** | N/A | Local only | ✅ **WiFi & Tailscale 27B+ Reasoning** |
| **Direct DiT Diffusion** | Cloud only | Heavy Node Graph | ✅ **1-Click INT8 / FP8 Photorealism** |
| **Zero-Config Discovery** | ❌ | Manual path setting | ✅ **Auto-Scans HF, ComfyUI, ./models** |

---

## 📐 Architecture Overview

```mermaid
flowchart TD
    subgraph MobileDevice ["📱 Edge Device (Galaxy S25 Ultra / Android / iOS)"]
        ClientApp["OmniLocal Client (Capacitor + React + Vite)"]
        LocalEngine["On-Device llama.cpp (ARM64 NEON / OpenCL)"]
        LocalModels["/Download/models (Gemma 4B, Qwen 3B, SDXS)"]
        SmartRouter{"Smart Model Router"}

        ClientApp --> SmartRouter
        SmartRouter -- "Offline / Quick Prompts" --> LocalEngine
        LocalEngine --> LocalModels
    end

    subgraph ServerGPU ["🖥️ Private GPU Server (Tesla V100 / RTX 3090 / 4090)"]
        ServerAPI["FastAPI High-Concurrency Backend (:8000)"]
        LLMServer["llama.cpp C++ Server (Qwen 3.8 27B Vision / DeepThink)"]
        DiffusionEngine["INT8 Native DiT Engine (Qwen-Image 2.1 / Krea 2 Turbo)"]
        AutoScanner["Dynamic Auto-Discovery (Safetensors + GGUF)"]

        ServerAPI --> LLMServer
        ServerAPI --> DiffusionEngine
        ServerAPI --> AutoScanner
    end

    SmartRouter -- "Encrypted Tailscale / Local LAN" --> ServerAPI
```

---

## ✨ Key Features

### 🧠 1. Hybrid Intelligence (Edge + Private Server)
- **On-Device Mode:** Run compact models (`Gemma 2 4B`, `Qwen 2.5 3B`, `Llama 3.2 3B`) at 25–35+ tokens/second directly on your Snapdragon 8 Elite / mobile RAM with **zero internet connection**.
- **Server Offloading:** Wirelessly route complex coding, 27B vision queries, or deep thinking tasks to your workstation GPU over LAN or encrypted Tailscale VPN.
- **Smart Router:** Automatically enhances your prompts on the phone before sending them to the GPU for image synthesis.

### 🎨 2. Direct Diffusion Engine (V100 & RTX Optimized)
- Native execution of **Qwen-Image 2.1 (INT8 Convrot)**, **Krea 2 Turbo (FP8 Scaled)**, and **FLUX.2 Klein (9B)** directly on the GPU without ComfyUI node overhead or RAM thrashing.
- **True In-Context Image Editing:** Upload any reference photo and replace the background, style, or environment while keeping the subject identical.
- Low VRAM footprint: Runs full 1024x1024 generations in under 80 seconds on 16–32GB GPUs.

### 🔍 3. Zero-Config Model Auto-Discovery
- Never edit a hardcoded file path again. OmniLocal AI automatically detects models from:
  - Local directory: `./models/`
  - Existing ComfyUI Desktop / Standalone installations
  - Hugging Face Hub cache (`~/.cache/huggingface/hub`)
  - Android mobile storage: `/Download/models/`

### 🌐 4. Integrated Live Web Search
- Real-time DuckDuckGo search integration provides grounded, up-to-date answers without tracking or API keys.

---

## 🚀 Quickstart (60 Seconds)

### Prerequisites
- Python 3.10 or higher
- NVIDIA GPU with CUDA (or CPU/Metal for LLM-only)
- Node.js 18+ (for frontend modifications)

### 1. Clone & Setup
```bash
git clone https://github.com/todda98/omnilocal-ai.git
cd omnilocal-ai
```

### 2. Launch Server
On Windows:
```cmd
start_server.bat
```
On Linux / macOS:
```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000
```

### 3. Open Web UI or Install Android APK
- **Web UI:** Open your browser at `http://localhost:8000` (or `http://<your-ip>:8000` from your mobile browser).
- **Android APK:** Download the pre-built APK directly from `http://<your-ip>:8000/api/download-apk` and install on your Android device (e.g., Galaxy S25 Ultra).

---

## 📁 Repository Structure

```
omnilocal-ai/
├── backend/
│   ├── main.py              # FastAPI application server & REST/SSE endpoints
│   ├── config.py            # Dynamic config loader & model auto-discovery
│   ├── config.example.json  # Configuration template
│   ├── database.py          # SQLite persistence (chat history & media gallery)
│   ├── direct_engine.py     # Standalone INT8/FP8 diffusion sampler
│   ├── media_engine.py      # Job manager, VRAM swapper & pipeline orchestrator
│   ├── prompt_enhancer.py   # Specialized LLM prompt expander
│   └── search.py            # Zero-dependency live web search
├── frontend/
│   ├── src/                 # React 18 + Tailwind CSS + Lucide icons
│   ├── android/             # Capacitor Android Studio project
│   ├── package.json
│   └── vite.config.ts
├── start_server.bat         # 1-click Windows portable launcher
├── STRATEGY.md              # Project strategy, viral roadmap & growth playbook
├── CHANGELOG.md             # Version history & iteration tracker
├── LICENSE                  # MIT License
└── README.md
```

---

## 🗺️ Roadmap

- [x] Standalone INT8 Diffusion Engine (Qwen 2.1 & Krea 2 Turbo)
- [x] Zero-Config Auto-Discovery of local safetensors & GGUF
- [x] Hybrid Execution Targets in Settings (Server / S25 Ultra / Hybrid)
- [x] Capacitor Mobile Web & APK compilation
- [ ] On-Device native `llama.cpp` Android NDK bridge for 100% offline local LLM on phone
- [ ] 1-Click HuggingFace model downloader directly from the UI
- [ ] Apple Silicon (M1/M2/M3/M4) MPS & CoreML acceleration
- [ ] Multi-user authentication & role-based API keys

---

## 🤝 Contributing

Contributions are warmly welcome! Whether reporting a bug, proposing a new diffusion architecture, or optimizing on-device inference, please check out [CONTRIBUTING.md](CONTRIBUTING.md) or open an issue.

---

## 📄 License

Distributed under the **MIT License**. See [LICENSE](LICENSE) for more details.

---

<p align="center">
  Crafted with ❤️ by <a href="https://github.com/todda98">Matteo Todaro (todda98)</a>
</p>
