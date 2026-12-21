# Funzionalità

Stato aggiornato al commit corrente. Le righe marcate **Stabile** hanno test
automatici verdi in CI; **Beta** indica funzioni utilizzabili ma con integrazioni
o requisiti esterni ancora in evoluzione; **Sperimentale** indica codice presente
con copertura parziale o limiti noti. "Dove si configura" indica la UI o il file
di configurazione; i test sono in `backend/tests/` salvo diversa indicazione.

| Funzione | Stato | Prerequisiti | Dove si configura | Test / verifica |
|---|---|---|---|---|
| **Chat locale con streaming SSE** | Stabile | Backend Python avviato; modello locale tramite llama.cpp o server compatibile | `frontend/` Chat; `backend/routers/chat.py` | `test_chat_sse_contract.py`, `test_chat_empty_reasoning.py`, `test_audit_regressions.py` |
| **Provider LLM locali e auto-discovery** (llama.cpp, Ollama, LM Studio, Strata, vLLM, ninfer-v100) | Stabile | Un server locale in ascolto o llama.cpp avviato dal backend | Settings → Provider; `backend/llm_providers.py`, `llama_manager.py` | `test_personal_domains.py`, `test_engine_profiles.py` |
| **Provider esterni OpenRouter/OpenAI/Groq/custom** | Beta | Chiave API inserita dall'utente; endpoint raggiungibile | Settings → Provider; chiavi cifrate in SQLite | `test_personal_domains.py`, `test_api.py` |
| **Privacy Lock per profilo (`local_only`)** | Stabile | Profilo persona con `local_only=True` o override in Agents | Agents → profilo / `backend/personas.py`; `backend/routers/chat.py`; dettagli in [`PRIVACY_ENFORCEMENT.md`](PRIVACY_ENFORCEMENT.md) | `test_privacy_enforcement.py`, `test_personal_domains.py`; `tests/security/` |
| **Persona e agenti di dominio** (`@salute`, `@mail`, `@coach`, `@casa`, `@coder`, ecc.) | Beta | Profilo persona predefinito o custom | Agents; `backend/personas.py`, `database.py` | `test_personal_domains.py`, `test_agent_safety.py` |
| **Agenti personalizzati con scheduling e run history** | Beta | Agente creato in Agents; esecuzione manuale o schedulata | Agents; `backend/agent_runner.py`, `agent_scheduler.py` | `test_agent_safety.py`, `test_privacy_enforcement.py` |
| **Runtime multipli degli agenti** (Auto, Local GPU, External API, CLI) | Beta | Modello locale o API configurata; per CLI un eseguibile installato | Agents → runtime; `backend/personas.py`, `routers/chat.py` | `test_personal_domains.py`, `tests/security/test_cli_execution.py`; CLI esterna non testata con eseguibili reali in CI |
| **Ricerca web e meteo** | Beta | Provider Internet raggiungibili; `web_search = on` | Toggle Web in chat / Settings → Dati e permessi; `backend/search.py`, `weather.py` | `test_web_trigger.py`, `test_search_query_alias.py`, `test_privacy_enforcement.py` |
| **Controllo PC / computer control** | Sperimentale | Permessi OS e finestra desktop; gate di sicurezza attivo | Settings → Controllo/permessi; `backend/pc_agent.py`, `pc_computer_agent.py`, `pc_action_gate.py` | `test_pc_improvements.py`, `test_pc_noca_layer.py` (con input simulato; nessun test su desktop reale) |
| **MCP 2.0 e server MCP** (stdio, HTTP/SSE, lazy schemas, `ui://`) | Beta | Server MCP configurato; per stdio eseguibile raggiungibile | Settings → Connessioni e MCP; `backend/mcp_client.py`; vedi [`MCP.md`](MCP.md) | `test_extensions_mcp2_memory.py`, `test_privacy_enforcement.py`, `tests/security/test_mcp_env_scrub.py` |
| **Estensioni: Skill, regole, hook, plugin** | Beta | Cartelle `skills/`, `rules/`, `hooks.json` o import da locale/GitHub | Settings → Estensioni; `backend/extensions_engine.py` | `test_extensions_mcp2_memory.py`, `test_phase14_security.py`; import remoto non testato in CI |
| **Memoria persistente e Memoria v2** | Beta | SQLite locale; modelli di embedding opzionali in cache | Chat (pill memoria) / Settings → Memoria; `backend/memory_manager.py`, `memory_v2.py` | `test_memory_ops.py`, `test_memory_v2_*.py`, `test_memory_metrics_integration.py` |
| **Voce: TTS/STT locale e Edge, Qwen3-TTS, LuxTTS, Piper** | Beta | Motore vocale/voce installati; Qwen3 richiede runtime e modello locale | Settings → Voce / Media Studio; `backend/routers/voice.py`, `voice_engine.py` | `test_luxtts_routing.py`, `test_voice_live_turns.py`, `test_privacy_enforcement.py`; la sintesi reale dipende dai motori installati |
| **Live Voice / Qwen-Omni** | Sperimentale | Runtime omni e modello locale; microfono e WebSocket | Voice Live; `backend/qwen_omni_engine.py`, `qwen_omni_worker.py`, `routers/voice.py` | `test_voice_live_turns.py`, `test_voice_loop_guard.py`; il worker reale non è eseguito in CI |
| **Generazione immagini Diffusers** | Beta | Ambiente `media_venv` con torch/diffusers; GPU o CPU; pesi del modello | Media Studio; `backend/media_engine.py`, `direct_engine.py`, `routers/media.py` | `test_media_jobs.py` (mock del worker); download e inferenza reali dipendono dalla macchina |
| **Personal OS: Pantry e Finance** | Stabile | SQLite locale | App → Pantry / Finance; `backend/features/pantry/`, `features/finance/` | `test_personal_os.py`, `test_pantry_import.py`, `test_finance_ai.py` |
| **App Factory e micro-app interne** | Beta | Frontend compilato; cartella `programs/<slug>/dist` | Programs → App Web Interna; `backend/features/apps/`, `main.py`; vedi [`APP_FACTORY_SECURITY.md`](APP_FACTORY_SECURITY.md) | `test_app_factory_training.py`, `test_apps_sync.py`, `tests/security/test_app_factory_headers.py`, `appFactoryConsent.test.ts`; esegue codice same-origin con consenso locale e validazione ID, non ancora isolata su origine separata |
| **Backup export/import** | Stabile | Accesso al database e alla cartella dati | Settings → Backup; `backend/routers/backup.py` | `test_backup.py` |
| **OpenAI-compatible gateway** (`/v1/models`, `/v1/chat/completions`, `/v1/images/generations`) | Beta | Token OmniLocal valido; provider attivo | `backend/routers/openai_gateway.py` | `test_openai_gateway.py`; non applica `local_only` |
| **CLI agent (preset e custom)** | Beta | Eseguibile CLI installato; comando in allowlist | Agents → runtime CLI; `backend/personas.py`, `routers/chat.py` | `tests/security/test_cli_execution.py`; bloccato con `local_only` |
| **Loop e supervisore** (`/loop`) | Sperimentale | Modello worker e supervisore configurati | Chat `/loop`; `backend/supervisor_loop.py` | Test di `supervisor_loop` in `test_privacy_enforcement.py`; loop completo dipende da modelli reali |
| **Desktop Windows WebView2** | Beta | Windows 10/11 x64 con WebView2; build con `desktop/build_exe.ps1` | `desktop/omnilocal_desktop.py`; vedi [`DESKTOP.md`](DESKTOP.md) e [`INSTALL_WINDOWS.md`](INSTALL_WINDOWS.md) | `tests/security/test_desktop_launch.py`; la finestra reale e la VM senza WebView2 non sono testate in CI |
| **Android companion (PWA / Capacitor APK)** | Sperimentale | PWA: browser mobile + server raggiungibile; APK: JDK/Android SDK | `frontend/android/`; vedi [`ANDROID_BUILD.md`](ANDROID_BUILD.md) | Smoke test frontend/backend; build debug in CI, release firmata solo su tag con secret; nessun test automatico su dispositivo |
| **Docker / LAN / Tailscale** | Beta | Docker Compose oppure Python + TLS/Tailscale | `Dockerfile`, `docker-compose.yml`; vedi [`DOCKER.md`](DOCKER.md) | `test_docker_packaging.py`, `test_auth.py`, `test_phase14_security.py` |
| **Modalità worker isolata** | Sperimentale | Avvio come worker; variabili e percorsi dedicati | `backend/worker_security.py`, `run_server.py` | `test_worker_security.py` |
| **WebGPU on-device (browser)** | Sperimentale | Browser compatibile WebGPU e modello scaricato | Frontend; `@mlc-ai/web-llm` | Nessun test automatico in CI: funzione non verificata su device |

## Note di lettura

- Le voci **Sperimentale** non sono garantite come stabili e possono richiedere
  configurazione manuale o hardware specifico.
- I test mockano rete, motori vocali, worker e processi dove possibile; i test
  che richiedono Internet o GPU non fanno parte della suite automatica.
