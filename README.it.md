# Omniko — Il Tuo Assistente Personale

[English](README.md) | **Italiano** | [Sito Ufficiale (omniko.space)](https://omniko.space) | [Informativa Privacy](https://omniko.space/privacy)

Assistente personale 100% locale e self-hosted per Windows, Linux, web e Android in modello **Open-Core (AGPL-3.0 + Commercial License)**:
- **Open-Source Core** (questa repo, [AGPL-3.0](LICENSE)): chat locale, selezione modelli locali (`llama.cpp` / GGUF / Strata / Ollama / LM Studio / vLLM) e API opzionali, streaming SSE, **Spazio Personale (Personal Command Cockpit)** con Profilo Adattivo, Motore Ibrido, Morning Briefing, Calendario, Guardaroba Intelligente, Diario e grafico **Ritmo & Carico 7 Giorni**, voce (STT/TTS), gateway OpenAI-compatible (`/v1/*` con enforcement `local_only`), Smart Setup con diagnostica hardware, temi atmosferici (**Cosmos**, **Linear Aurora**, Dark Forest, Dark Ocean, Light Forest), impostazioni Simple/Advanced e backup.
- **Omniko Pro** (moduli privati opzionali in `omnilocal_pro/`, [Commercial License](LICENSE-COMMERCIAL.md)): **Omniko Relay** (URL HTTPS fisso `https://relay.omniko.space/r/<id>` senza VPN/Tailscale), Media Studio (immagini/video/3D), agenti di dominio e scheduler locale, Account Locali & Team, Progetti multi-dispositivo, **App Factory in sandbox isolata** (origine opaca + bridge `postMessage`) e app integrate, memoria semantica v2 / RAG, integrazioni esterne (Email, Google, Health Connect + Apple Health XML, MCP, Device Bridge).

[![CI](https://github.com/todda98/omniko/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/todda98/omniko/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/todda98/omniko)](https://github.com/todda98/omniko/releases)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)](LICENSE)
[![Commercial License](https://img.shields.io/badge/license-Commercial%20%2F%20Pro-amber.svg)](LICENSE-COMMERCIAL.md)

## Download rapido (v3.2.0)

Scarica direttamente da **[omniko.space](https://omniko.space)** o dalla pagina [Releases](https://github.com/todda98/omniko/releases/latest) — **senza clonare la repo e senza Python richiesto**:

- **Windows (x64)**: [Installer diretto (.exe)](https://omniko.space/download/windows) (`Omniko-Pro-Setup-3.2.0.exe`, con aggiornamenti delta atomici con rollback). **Microsoft Store (MSIX firmato da Microsoft, zero SmartScreen) in arrivo.**
  - *Nota beta SmartScreen:* finché non è pubblicata la versione Microsoft Store, se Windows mostra SmartScreen sull'`.exe` diretto clicca **Ulteriori informazioni → Esegui comunque** e verifica l'hash con `SHA256SUMS.txt`.
- **Android (Release firmata + R8)**: [APK firmato diretto (.apk)](https://omniko.space/download/android) (`Omniko-Android-3.2.0.apk`, firmato permanentemente con R8/ProGuard e motore offline LiteRT-LM).
- **Linux / Docker**: `install.sh` oppure `docker compose up -d --build`.

Richiedi una chiave Pro Beta gratuita (180 giorni) su **[omniko.space/#pro-beta](https://omniko.space/#pro-beta)** e attivala offline in **Impostazioni → Licenza / Account** (zero telemetria, verifica Ed25519 offline).

## Novità principali in v3.2.0

- **Spazio Personale (Personal Command Cockpit) + Ritmo & Carico 7 Giorni:** plancia unica giornaliera con Morning Briefing vocale, Piano di Oggi + Outfit 1-click (**Indossa Oggi**), Checklist 72h persistente, Cattura Rapida nel Diario, anelli SVG Energia & Focus, grafico interattivo 7 giorni e log abitudini `+1`.
- **Omniko Relay Live (Pro — URL HTTPS fisso senza VPN):** accedi al tuo PC ovunque tramite `https://relay.omniko.space/r/<id>` con QR 1-click, revoca istantanea, zero salvataggio dei prompt sul relay e blocco HTTP `403` quando Privacy Lock (`local_only`) è attivo.
- **App Factory in Sandbox Isolata:** le app web generate girano in un iframe con origine opaca senza `allow-same-origin` né accesso al token API (`connect-src 'none'`), comunicando solo lo stato della propria app via `postMessage`. Vedi [APP_FACTORY_SECURITY](docs/APP_FACTORY_SECURITY.md).
- **Privacy Lock (`local_only`) completo:** copre ora anche OpenAI Gateway (`/v1/*`), TTS lato server + chiamanti frontend, estrazione memorie in background e Omniko Relay. Vedi [PRIVACY_ENFORCEMENT](docs/PRIVACY_ENFORCEMENT.md).
- **Diagnostica Primo Avvio, Updater Atomico & APK Firmato R8:** controllo GPU/VRAM/disco/LLM/voce/token nello Smart Setup, backup+rollback automatico sugli aggiornamenti desktop, patch delta ridotte di ~140 MB e APK Android firmato in CI.

## Screenshot (v3.2.0 — Installazione Locale Pulita)

Catturati direttamente da un'installazione locale pulita `v3.2.0` con dati di esempio sintetici (nessun dato personale):

| Spazio Personale & Ritmo 7 Giorni | Smart Setup — Diagnostica di Sistema | Omniko Relay — URL HTTPS Fisso (Zero VPN) |
|---|---|---|
| ![Spazio Personale Personal Command Cockpit](docs/screenshots/08-my-space-cockpit.png) | ![Smart Setup Diagnostica di sistema](docs/screenshots/10-smart-setup-diagnostics.png) | ![Omniko Relay URL fisso HTTPS](docs/screenshots/09-omniko-relay.png) |
| **Light Forest & Morning Briefing** | **Hub App & MCP / App Factory Sandbox** | **Temi Atmosferici Dark Forest** |
| ![Home Light Forest con Morning Briefing](docs/screenshots/04-home-light.png) | ![Hub App](docs/screenshots/06-apps-hub.png) | ![Temi Dark Forest](docs/screenshots/12-dark-forest-themes.png) |
| **Agenti Studio** | **App Personal Trainer (`@coach`)** | **Programmi e App Factory** |
| ![Agenti di dominio](docs/screenshots/05-agents-studio.png) | ![App Personal Trainer integrata](docs/screenshots/03-personal-trainer.png) | ![Programmi e App Factory](docs/screenshots/06-programs-app-factory.png) |

## Avvio rapido (Open-Source Core)

- **Windows**: scarica l'ultima [release](https://github.com/todda98/omniko/releases), verifica `SHA256SUMS` e installa con `powershell -ExecutionPolicy Bypass -File .\install.ps1`; guida completa in [INSTALL_WINDOWS](docs/INSTALL_WINDOWS.md).
- **Linux / Docker**: `install.sh` (anche `--docker`) oppure `echo "OMNILOCAL_API_TOKEN=..." > .env` e `docker compose up -d --build`; dettagli in [DOCKER](docs/DOCKER.md).
- **Android**: PWA via HTTPS/Relay/Tailscale oppure APK Capacitor firmato; vedi [ANDROID_BUILD](docs/ANDROID_BUILD.md).
- **Da sorgente**: `pip install --require-hashes -r backend/requirements.lock`, `npm ci && npm run build` in `frontend/`, poi `backend/run_server.py --host 127.0.0.1 --port 8000` ([CONTRIBUTING](CONTRIBUTING.md)).

## Stato funzionalità

| Area | Stato | Dettagli |
|---|---|---|
| Chat locale, provider, Spazio Personale / Personal OS, gateway OpenAI, backup | Stabile | [FEATURES](docs/FEATURES.md) |
| Privacy Lock completo (`local_only`), Omniko Relay, App Factory sandbox | Stabile / Beta | Coperto da suite automatiche di sicurezza e fake di rete |
| Android APK Release firmato (R8/ProGuard) | Beta | Compilato, firmato e verificato con `apksigner` in CI sui tag `v*` |
| Desktop Windows Setup + pacchetto MSIX | Beta | Updater con rollback atomico; pubblicazione Microsoft Store MSIX in preparazione |
| Controllo PC, Live Voice, worker, WebGPU | Sperimentale | Watchdog anti-stallo e recovery OOM attivi; verifiche hardware reali manuali |

## Limiti noti

- `local_only` è un lock applicativo del backend, non un firewall di sistema: download espliciti di modelli/runtime e controllo aggiornamenti usano la rete quando avviati dall'utente (aggiornamenti automatici disattivabili con `OMNIKO_DISABLE_AUTO_UPDATE=1`).
- L'installer diretto `.exe` beta non ha ancora firma Authenticode commerciale fino alla pubblicazione del pacchetto MSIX sul Microsoft Store.
- CLI agent, server MCP e controllo PC usano i permessi dell'utente OS con approvazione esplicita.
- SQLite è pensato per uso locale mono-utente; per l'accesso remoto usa Omniko Relay o Tailscale HTTPS con token API.

## Documentazione

- [Funzionalità](docs/FEATURES.md) · [Architettura](docs/ARCHITECTURE.md) · [Motore Ibrido](docs/HYBRID_ENGINE_ARCHITECTURE.md) · [Privacy enforcement](docs/PRIVACY_ENFORCEMENT.md) · [Inventario Licenze AGPL](docs/THIRD_PARTY_LICENSES.md)
- [API](docs/API.md) · [Sicurezza](SECURITY.md) · [Modello di sicurezza](docs/SECURITY_MODEL.md) · [MCP](docs/MCP.md) · [App Factory Sandbox](docs/APP_FACTORY_SECURITY.md)
- [Installazione Windows](docs/INSTALL_WINDOWS.md) · [App desktop Windows](docs/DESKTOP.md) · [Docker](docs/DOCKER.md) · [Android](docs/ANDROID_BUILD.md)
- [Versioning](docs/VERSIONING.md) · [Migrazioni](docs/MIGRATION.md) · [Release](docs/RELEASING.md) · [Test](docs/TESTING.md)
- [Licenza AGPL-3.0](LICENSE) · [Licenza Commerciale / Pro](LICENSE-COMMERCIAL.md) · [Licenza (dettagli)](docs/LICENSING.md) · [CLA](CLA.md) · [Roadmap](docs/ROADMAP.md) · [Contributi](CONTRIBUTING.md)
