# Omniko — Your Personal Assistant

**English** | [Italiano](README.it.md) | [Official Website (omniko.space)](https://omniko.space) | [Privacy Policy](https://omniko.space/privacy)

Privacy-first, 100% local personal assistant workspace for Windows, Linux, web, and Android under an **Open-Core model (AGPL-3.0 + Commercial License)**:
- **Open-Source Core** (this repo, [AGPL-3.0](LICENSE)): local chat, engine-agnostic model selection (`llama.cpp` / GGUF / Strata / Ollama / LM Studio / vLLM) and optional external APIs, SSE streaming, **My Space Personal Command Cockpit** (Adaptive Profile, Hybrid Decision Engine, Morning Briefing, Calendar, Smart Wardrobe, Daily Journal & 7-Day Rhythm chart), voice (STT/TTS), OpenAI-compatible gateway (`/v1/*` with `local_only` enforcement), Smart Setup with hardware/runtime diagnostics, atmospheric themes (**Cosmos**, **Linear Aurora**, Dark Forest, Dark Ocean, Light Forest), settings, and backups.
- **Omniko Pro** (optional closed modules in `omnilocal_pro/`, [Commercial License](LICENSE-COMMERCIAL.md)): **Omniko Relay** (fixed HTTPS URL `https://relay.omniko.space/r/<id>` without VPN/Tailscale), Media Studio (image/video/3D), domain agents & proactive local scheduler, Local Accounts & Teams, multi-device Projects, CAD/PCB integrations, **Sandboxed App Factory** (opaque-origin iframe + `postMessage` bridge) & built-in apps, semantic memory v2 / RAG, and external integrations (Email, Google, Health Connect + Apple Health XML, MCP, Device Bridge).

[![CI](https://github.com/todda98/omniko/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/todda98/omniko/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/todda98/omniko)](https://github.com/todda98/omniko/releases)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)](LICENSE)
[![Commercial License](https://img.shields.io/badge/license-Commercial%20%2F%20Pro-amber.svg)](LICENSE-COMMERCIAL.md)

## Quick Download (v3.2.0)

Download directly from **[omniko.space](https://omniko.space)** or [GitHub Releases](https://github.com/todda98/omniko/releases/latest) — **no Git clone and no Python setup required**:

- **Windows (x64)**: [Direct Setup Installer (.exe)](https://omniko.space/download/windows) (`Omniko-Pro-Setup-3.2.0.exe`, with atomic rollback delta updates). **Microsoft Store (MSIX — Microsoft-signed, zero SmartScreen) coming soon.**
  - *Beta SmartScreen note:* on direct `.exe` installs prior to Store release, if Windows SmartScreen appears click **More info → Run anyway** and verify against `SHA256SUMS.txt`.
- **Android (Signed Release + R8)**: [Direct Signed APK (.apk)](https://omniko.space/download/android) (`Omniko-Android-3.2.0.apk`, permanently signed with R8 minification & offline LiteRT-LM engine).
- **Linux / Docker**: `install.sh` or `docker compose up -d --build`.

Request a free 180-day Pro Beta key directly at **[omniko.space/#pro-beta](https://omniko.space/#pro-beta)** and activate offline under **Settings → License / Account** (zero telemetry, offline Ed25519 verification).

## What's New in v3.2.0

- **My Space — Personal Command Cockpit + 7-Day Rhythm & Load:** Unified daily workspace with Morning Briefing audio strip, Today's Plan paired with 1-click **Wear Today** outfits, persisted 72-hour Action Checklist, Quick Capture to Journal, Energy & Focus SVG rings, interactive **7-Day Rhythm & Load** chart, and persistent `+1` weekly habit tracking.
- **Omniko Relay Live (Pro — Fixed HTTPS URL, Zero VPN):** Reach your PC from anywhere via `https://relay.omniko.space/r/<id>` with 1-click QR pairing, instant URL/secret revocation, zero prompt storage on the relay, and hard `403` blocking when Privacy Lock (`local_only`) is active.
- **Sandboxed App Factory:** Generated web apps run in an opaque-origin iframe without `allow-same-origin` or master API token exposure (`connect-src 'none'`), syncing state strictly through a slug-scoped `postMessage` bridge. See [APP_FACTORY_SECURITY](docs/APP_FACTORY_SECURITY.md).
- **Complete Privacy Lock (`local_only`):** Now enforced across `/v1/*` OpenAI Gateway, server-side `/api/voice/tts` & frontend callers, background memory extraction, and Omniko Relay. See [PRIVACY_ENFORCEMENT](docs/PRIVACY_ENFORCEMENT.md).
- **First-Run System Readiness & Atomic Desktop Updater:** Hardware/disk/LLM/voice/token preflight in Smart Setup (`GET /api/system/onboarding-check`), automatic backup/rollback on desktop updates, ~140 MB smaller delta patches, and signed R8 Android release builds in CI.

## Screenshots (v3.2.0 — Clean Local Install)

Captured directly from a clean local `v3.2.0` installation with synthetic sample data (zero personal data):

| My Space — Personal Command Cockpit & 7-Day Rhythm | Smart Setup — System Readiness Diagnostics | Omniko Relay — Fixed HTTPS URL (No VPN) |
|---|---|---|
| ![My Space Personal Command Cockpit](docs/screenshots/08-my-space-cockpit.png) | ![Smart Setup System Readiness Diagnostics](docs/screenshots/10-smart-setup-diagnostics.png) | ![Omniko Relay Fixed HTTPS URL](docs/screenshots/09-omniko-relay.png) |
| **Light Forest Home & Morning Briefing** | **Apps Hub & Sandboxed MCP / App Factory** | **Dark Forest Atmospheric Themes** |
| ![Light Forest Home and Morning Briefing](docs/screenshots/04-home-light.png) | ![Apps Hub](docs/screenshots/06-apps-hub.png) | ![Dark Forest Themes](docs/screenshots/12-dark-forest-themes.png) |
| **Agents Studio** | **Built-in Personal Trainer (`@coach`)** | **Programs & App Factory** |
| ![Agents Studio](docs/screenshots/05-agents-studio.png) | ![Built-in Personal Trainer app](docs/screenshots/03-personal-trainer.png) | ![Programs and App Factory](docs/screenshots/06-programs-app-factory.png) |

## Run Open-Source Core from Source

- **Windows**: download the latest [release](https://github.com/todda98/omniko/releases), verify `SHA256SUMS`, and run `powershell -ExecutionPolicy Bypass -File .\install.ps1` ([INSTALL_WINDOWS](docs/INSTALL_WINDOWS.md)).
- **Linux / Docker**: `install.sh` (or `--docker`), or set `OMNILOCAL_API_TOKEN=...` in `.env` and run `docker compose up -d --build` ([DOCKER](docs/DOCKER.md)).
- **Android**: PWA over HTTPS/Relay/Tailscale or signed Capacitor APK ([ANDROID_BUILD](docs/ANDROID_BUILD.md)).
- **From source**: `pip install --require-hashes -r backend/requirements.lock`, `npm ci && npm run build` in `frontend/`, then `python backend/run_server.py --host 127.0.0.1 --port 8000` ([CONTRIBUTING](CONTRIBUTING.md)).

## Feature Status

| Area | Status | Notes |
|---|---|---|
| Local chat, providers, My Space / Personal OS, OpenAI gateway, backups | Stable | [FEATURES](docs/FEATURES.md) |
| Complete Privacy Lock (`local_only`), Omniko Relay, App Factory sandbox | Stable / Beta | Covered by automated security & fake-network suites |
| Signed Android Release APK (R8/ProGuard) | Beta | Built, signed, and `apksigner`-verified automatically in CI on `v*` tags |
| Windows Desktop Setup + MSIX packaging | Beta | Atomic rollback updater; Microsoft Store MSIX submission in progress |
| PC control, Live Voice, worker, WebGPU | Experimental | Watchdog & OOM recovery guards active; real hardware tests remain manual |

## Known Limitations

- `local_only` is an application-level backend lock, not an OS firewall: explicit user-triggered model/runtime downloads and update checks still use the network (desktop auto-update can be opted out via `OMNIKO_DISABLE_AUTO_UPDATE=1`).
- Direct `.exe` Windows beta builds do not yet carry a commercial Authenticode signature until the Microsoft Store MSIX listing is published.
- CLI agents, MCP servers, and PC control run with your OS user permissions and require explicit approvals.
- SQLite is designed for single-user local installs; use Omniko Relay or Tailscale HTTPS with an API token for remote access.

## Documentation

- [Features](docs/FEATURES.md) · [Architecture](docs/ARCHITECTURE.md) · [Hybrid Engine](docs/HYBRID_ENGINE_ARCHITECTURE.md) · [Privacy Enforcement](docs/PRIVACY_ENFORCEMENT.md) · [Third-Party Licenses (AGPL)](docs/THIRD_PARTY_LICENSES.md)
- [API](docs/API.md) · [Security](SECURITY.md) · [Security Model](docs/SECURITY_MODEL.md) · [MCP](docs/MCP.md) · [App Factory Sandbox](docs/APP_FACTORY_SECURITY.md)
- [Windows Install](docs/INSTALL_WINDOWS.md) · [Windows Desktop](docs/DESKTOP.md) · [Docker](docs/DOCKER.md) · [Android](docs/ANDROID_BUILD.md)
- [Versioning](docs/VERSIONING.md) · [Migration](docs/MIGRATION.md) · [Releasing](docs/RELEASING.md) · [Testing](docs/TESTING.md)
- [AGPL-3.0 License](LICENSE) · [Commercial / Pro License](LICENSE-COMMERCIAL.md) · [Licensing Details](docs/LICENSING.md) · [CLA](CLA.md) · [Roadmap](docs/ROADMAP.md) · [Contributing](CONTRIBUTING.md)
