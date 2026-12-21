# Architettura

OmniLocal AI è un'applicazione self-hosted composta da un backend FastAPI, una
SPA React/Vite, un wrapper desktop Windows e un contenitore Capacitor per
Android. I dati persistenti stanno in SQLite e in file locali sotto `DATA_DIR`.
La rete è usata solo dalle funzioni esplicitamente configurate (provider
esterni, ricerca web, MCP/connettori, download, TTS Edge): vedi
[`PRIVACY_ENFORCEMENT.md`](PRIVACY_ENFORCEMENT.md) e
[`SECURITY_MODEL.md`](SECURITY_MODEL.md).

## Componenti reali

| Componente | Percorso | Responsabilità |
|---|---|---|
| Backend FastAPI | `backend/main.py`, `backend/server_core.py` | Monta i router `/api/*`, autenticazione bearer/token, CORS, worker mode, serve la SPA e le app interne |
| Router API | `backend/routers/` | `chat`, `models`, `media`, `projects`, `voice`, `agent`, `mesh`, `backup`, `openai_gateway`, `agents`, `extensions`, `integrations`, `system` più i router delle funzioni (`pantry`, `finance`, `apps`, `programs`, `stats`, `training`) |
| Dominio e persistenza | `backend/database.py`, `config.py`, `features/` | Schema SQLite, migrazioni leggere, `DATA_DIR`, profili persona, memoria, backup, App Factory |
| Orchestrazione LLM | `backend/routers/chat.py`, `llm_providers.py`, `llama_manager.py`, `llama_bootstrap.py`, `model_hub.py` | Scelta del target, streaming SSE, avvio/rilevamento llama.cpp e server locali, download modelli |
| Agenti e sicurezza | `backend/personas.py`, `agent_runner.py`, `agent_scheduler.py`, `pc_agent.py`, `pc_action_gate.py`, `pc_computer_agent.py`, `mcp_client.py`, `extensions_engine.py` | Profili e runtime, esecuzione agenti, strumenti PC, gate di approvazione, client MCP, skill/regole/hook |
| Voce e media | `backend/voice_engine.py`, `lux_tts_engine.py`, `qwen3_tts_engine.py`, `qwen_omni_engine.py`, `routers/voice.py`, `media_engine.py`, `direct_engine.py`, `routers/media.py` | TTS/STT, Live Voice, generazione immagini headless con ambiente separato |
| Frontend React | `frontend/` | Vite + React, viste in `frontend/src/views/`, componenti in `frontend/src/components/`, test in `frontend/tests/` |
| Desktop Windows | `desktop/omnilocal_desktop.py`, `desktop/build_exe.ps1` | Shell Edge WebView2, tray, hotkey, avvio del backend e dell'istanza singola |
| Android | `frontend/android/`, `capacitor.config.*` | Wrapper Capacitor e PWA; istruzioni in [`ANDROID_BUILD.md`](ANDROID_BUILD.md) |
| App interne | `programs/`, `backend/features/apps/` | Micro-app statiche servite sotto `/apps/<slug>/`; vedi [`APP_FACTORY_SECURITY.md`](APP_FACTORY_SECURITY.md) |
| Avvio e deploy | `backend/run_server.py`, `start_*.bat`, `Dockerfile`, `docker-compose.yml` | Avvio locale, HTTPS Tailscale, container; vedi [`DOCKER.md`](DOCKER.md) e [`INSTALL_WINDOWS.md`](INSTALL_WINDOWS.md) |

## Flusso di una richiesta chat

```text
Browser / Desktop WebView2 / Android
        │  HTTP + token (se configurato)
        ▼
FastAPI (main.py: auth, CORS, worker mode)
        │
        ├─► /api/conversations/{id}/chat  (routers/chat.py)
        │       ├─ risolve profilo persona e runtime (personas.py)
        │       ├─ applica Privacy Lock local_only
        │       ├─ sceglie target LLM (llm_providers.py / llama_manager.py)
        │       ├─ aggiunge strumenti: web, meteo, MCP, PC, agenti
        │       ├─ stream SSE verso la UI
        │       └─ salva messaggi e memorie in SQLite
        │
        ├─► /api/voice/*  (routers/voice.py → voice_engine.py)
        ├─► /api/media/*  (routers/media.py → media_engine.py)
        └─► /api/extensions, /api/integrations, /apps/<slug>/
```

Il frontend non parla direttamente con i provider LLM: passa sempre dal backend,
che applica token, limiti e controlli `local_only`.

## Dati e file

- `DATA_DIR` (`OMNILOCAL_DATA_DIR`, default `backend/`): `config.json`,
  `app_data.db`, `media/`, backup e log applicativi.
- `config.json` contiene impostazioni e, secondo la versione, segreti locali:
  non va committato né condiviso. Vedi i limiti in
  [`PRIVACY_ENFORCEMENT.md`](PRIVACY_ENFORCEMENT.md).
- I modelli stanno in `MODELS_DIR`/`models/` (o nelle cartelle configurate);
  i binari e gli ambienti opzionali in `engines/` e `.venv`.
- Il backup (`routers/backup.py`) esporta e ripristina i dati applicativi; non
  è un backup completo dell'intero disco.

## Confini di fiducia

| Confine | Cosa è affidabile | Cosa attraversa il confine |
|---|---|---|
| Browser/desktop → backend | Solo se il token API è impostato e il bind non è esposto senza TLS | Prompt, allegati, token bearer; in LAN senza TLS il traffico è in chiaro |
| Backend → LLM locale | Processo sulla stessa macchina o host di fiducia | Prompt e contesto; nessun controllo su ciò che il server locale logga |
| Backend → provider esterno / ricerca / MCP / CLI | Solo se configurato dall'utente e non bloccato da `local_only` | Prompt, query, credenziali, risultati degli strumenti |
| Backend → filesystem / PC | Gate di approvazione e allowlist | Comandi, percorsi, input tastiera/mouse; non è un sandbox OS |
| App Factory → backend | Apps interne considerate affidabili (same-origin) | HTML/JS eseguito nel browser con accesso alle API del backend |
| Rete locale / Tailscale | Rete privata dell'utente | API OmniLocal, potenzialmente senza TLS se non configurato |

## Scelte e limiti strutturali

- SQLite è pensato per un singolo utente/installazione: non è un database
  multi-tenant e non va condiviso tra più utenti non fidati.
- Gli agenti CLI, i server MCP e i processi già avviati non sono isolati da
  `local_only`: il lock è applicato dal backend, non dal sistema operativo.
- I download di modelli e runtime non sono bloccati da `local_only` e restano
  visibili nella matrice di [`PRIVACY_ENFORCEMENT.md`](PRIVACY_ENFORCEMENT.md).
- Le funzioni sperimentali (App Factory, PC control, Live Voice, worker, WebGPU)
  hanno copertura parziale e non offrono garanzie di isolated execution.
