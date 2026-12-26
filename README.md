# OmniLocal AI

AI locale e self-hosted per Windows, web e Android in modello **Open-Core (AGPL-3.0 + Commercial License)**:
- **Open-Source Core** (questa repo, [AGPL-3.0](LICENSE)): chat locale, selezione modelli locali (llama.cpp / GGUF / Strata / Ollama / LM Studio) e provider API esterni, streaming SSE, voce (STT/TTS/Omni), gateway OpenAI-compatible (`/v1/chat/completions`), impostazioni e backup.
- **OmniLocal Pro** (moduli privati opzionali in `omnilocal_pro/`, [Commercial License](LICENSE-COMMERCIAL.md)): generazione immagini & Media Studio, agenti di dominio & PC Computer-Use, Progetti multi-dispositivo, App Factory & micro-app interne (`programs/`), memoria semantica v2 / RAG, integrazioni esterne (Email, Google, Health, MCP, Device Bridge, Mesh).

[![CI](https://github.com/todda98/omnilocal-ai/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/todda98/omnilocal-ai/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/todda98/omnilocal-ai)](https://github.com/todda98/omnilocal-ai/releases)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)](LICENSE)
[![Commercial License](https://img.shields.io/badge/license-Commercial%20%2F%20Pro-amber.svg)](LICENSE-COMMERCIAL.md)

## Cosa fa

- **Chat e provider LLM**: llama.cpp, Ollama, LM Studio, Strata, vLLM, ninfer-v100 o API esterne per profilo; streaming SSE e gateway OpenAI-compatible. Dettagli in [FEATURES](docs/FEATURES.md).
- **Agenti di dominio e Privacy Lock**: persona con memoria, runtime locale/API/CLI e blocco `local_only` per ambienti sensibili. Vedi [PRIVACY_ENFORCEMENT](docs/PRIVACY_ENFORCEMENT.md).
- **Estensioni e MCP**: skill `SKILL.md`, regole, hook, plugin e server MCP stdio/HTTP/SSE con lazy schema. Vedi [MCP](docs/MCP.md).
- **Voce e media**: TTS/STT locale e Edge, Qwen3-TTS, LuxTTS, Live Voice e generazione immagini Diffusers.
- **Personal OS e App Factory**: Pantry, Finance, Expense Tracker e micro-app interne in `programs/` con stato SQLite condiviso. Vedi [App Factory](docs/APP_FACTORY_SECURITY.md).
- **Desktop e mobile**: app Windows WebView2, web UI, PWA/Capacitor Android su LAN o Tailscale.

## Screenshot e GIF

Demo registrate su un'installazione pulita con dati di esempio (provider compatibile OpenAI finto, nessun dato personale):

![Chat locale con streaming della risposta](docs/media/chat-locale.gif)

![Agenti e App Factory: elenco agenti, programmi e creazione di un nuovo programma](docs/media/agenti-app-factory.gif)

| Home (tema scuro) | Home (tema chiaro) | API e provider |
|---|---|---|
| ![Home con tema scuro](docs/screenshots/01-home-dark-ocean.png) | ![Home con tema chiaro](docs/screenshots/02-home-light-forest.png) | ![Impostazioni API e provider](docs/screenshots/03-settings-providers.png) |
| **Plugin e skill** | **Agenti** | **Programmi e App Factory** |
| ![Impostazioni plugin e skill](docs/screenshots/04-plugins-skills.png) | ![Agenti di dominio](docs/screenshots/05-agents-studio.png) | ![Programmi e App Factory](docs/screenshots/06-programs-app-factory.png) |

## Avvio rapido

- **Windows**: scarica l'ultima [release](https://github.com/todda98/omnilocal-ai/releases), verifica `SHA256SUMS` e installa con `powershell -ExecutionPolicy Bypass -File .\install.ps1`; guida completa in [INSTALL_WINDOWS](docs/INSTALL_WINDOWS.md).
- **Linux / Docker**: `install.sh` (anche `--docker`) oppure `echo "OMNILOCAL_API_TOKEN=..." > .env` e `docker compose up -d --build`; dettagli in [DOCKER](docs/DOCKER.md).
- **Android**: PWA via HTTPS/Tailscale oppure APK Capacitor; vedi [ANDROID_BUILD](docs/ANDROID_BUILD.md).
- **Da sorgente**: `pip install --require-hashes -r backend/requirements.lock`, `npm ci && npm run build` in `frontend/`, poi `backend/run_server.py --host 127.0.0.1 --port 8000` (per aggiornare le dipendenze vedi [CONTRIBUTING](CONTRIBUTING.md)).

## Stato funzionalità

| Area | Stato | Dettagli |
|---|---|---|
| Chat locale, provider, Personal OS, backup | Stabile | [FEATURES](docs/FEATURES.md) |
| Privacy Lock, agenti, estensioni, MCP, voce, media | Beta | Test automatici e limiti in [FEATURES](docs/FEATURES.md) |
| App Factory, PC control, Live Voice, worker, WebGPU | Beta/Sperimentale | App Factory beta con consenso e limiti documentati; il resto copertura parziale e verifica manuale |
| Android nativo e build firmate | Non supportato in CI | Solo istruzioni e build locale |

## Limiti noti

- `local_only` è un lock applicativo del backend, non un firewall: download/aggiornamenti, gateway OpenAI-compatible, estrazione memorie e alcuni chiamanti TTS restano fuori.
- I download di modelli/runtime e gli aggiornamenti usano la rete anche con `local_only` attivo.
- App Factory esegue codice same-origin: c'è un avviso di consenso locale al browser prima di aprire le app generate, ma non un sandbox o un'origine separata; considera fidato il codice delle app (vedi [APP_FACTORY_SECURITY](docs/APP_FACTORY_SECURITY.md)).
- CLI agent, server MCP e controllo PC usano processi/permessi dell'utente e non sono sandboxati.
- Live Voice, WebGPU, PC control e worker sono sperimentali e non testati su hardware reale in CI.
- SQLite è pensato per un singolo utente/installazione; LAN/Tailscale senza TLS configurabile non è protetta da intercettazione.
- Desktop, Android, sintesi vocale e generazione immagini richiedono smoke test manuali prima di una release.

## Documentazione

- [Funzionalità](docs/FEATURES.md) · [Architettura](docs/ARCHITECTURE.md) · [Privacy enforcement](docs/PRIVACY_ENFORCEMENT.md) · [Ciclo di vita dei dati](docs/DATA_LIFECYCLE.md) · [Modalità di errore](docs/FAILURE_MODES.md)
- [API](docs/API.md) · [Swagger UI](http://127.0.0.1:8000/docs) · [OpenAPI JSON](http://127.0.0.1:8000/openapi.json)
- [Sicurezza](SECURITY.md) · [Modello di sicurezza](docs/SECURITY_MODEL.md) · [MCP](docs/MCP.md) · [App Factory](docs/APP_FACTORY_SECURITY.md)
- [Installazione Windows](docs/INSTALL_WINDOWS.md) · [App desktop Windows](docs/DESKTOP.md) · [Docker](docs/DOCKER.md) · [Android](docs/ANDROID_BUILD.md)
- [Versioning](docs/VERSIONING.md) · [Migrazioni](docs/MIGRATION.md) · [Release](docs/RELEASING.md)
- [Test](docs/TESTING.md) · [Licenza AGPL-3.0](LICENSE) · [Licenza Commerciale / Pro](LICENSE-COMMERCIAL.md) · [Licenza (dettagli)](docs/LICENSING.md) · [CLA](CLA.md) · [Roadmap](docs/ROADMAP.md) · [Contributi](CONTRIBUTING.md)
