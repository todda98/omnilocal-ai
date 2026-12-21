# Enforcement del Privacy Lock (`local_only`)

Questo documento descrive cosa succede realmente quando un profilo persona o un
agente personalizzato ha `local_only` attivo. Le affermazioni sono coperte dai test
in `backend/tests/test_privacy_enforcement.py` (fake di rete, nessuna chiamata a
Internet) e dai test esistenti indicati. Per i confini di sicurezza generali vedi
[`SECURITY_MODEL.md`](SECURITY_MODEL.md).

## Comportamento predefinito

Con `local_only` attivo il target LLM deve essere locale o loopback
(`llm_providers.enforce_local_only_target`), e i canali seguenti vengono bloccati
dal backend anche se la UI o la richiesta li abilitano. Non esiste oggi
un'eccezione per singolo server MCP o singolo tool di rete.

| Funzione | Destinazione quando `local_only` è attivo | Punto di enforcement | Test | Eccezioni note |
|---|---|---|---|---|
| **LLM / chat** | Solo modello locale/loopback (llama.cpp, Strata locale, URL loopback) | `backend/routers/chat.py` (`local_only_active`, `enforce_local_only_target`, `apply_agent_runtime_to_settings`); `backend/llm_providers.py` (`enforce_local_only_target`) | `backend/tests/test_personal_domains.py`; `test_privacy_enforcement.py` | Un provider esterno configurato nel profilo viene rifiutato con errore di privacy. |
| **API OpenAI-compatible** (`/v1/models`, `/v1/chat/completions`, `/v1/images/generations`) | Provider attivo nelle impostazioni globali | **Non filtrato da `local_only`**: `backend/routers/openai_gateway.py` usa `resolve_active_llm_target` senza `require_local_only` | Nessun test di blocco: limite noto | Queste route non sono associate a un profilo `local_only`. |
| **CLI agent** (`claude`, `codex`, `gemini`, `agy`, `aider`, `noca`, custom) | Bloccato: nessun `subprocess.run` parte | `backend/routers/chat.py` ramo CLI (`local_only_active`) | `test_privacy_enforcement.py::test_chat_cli_bloccato_con_local_only`; controprova `test_chat_cli_senza_local_only_esegue_agente`; `backend/tests/security/test_cli_execution.py` | `/loop` in chat è bloccato separatamente; `supervisor_loop` forza comunque worker locale e modalità inbox. |
| **Web search** (DuckDuckGo, Google News RSS) | Nessuna chiamata | `backend/routers/chat.py`: `web_search_enabled = False` e blocco dei rami `search_web`; `select_agent_tools` rimuove `web_search`/`fetch_url` | `test_chat_direct_local_only_non_chiama_web_search_ne_meteo`; `test_slash_research_local_only_ignora_enable_web_e_non_aggancia_mcp`; controprova `test_chat_direct_senza_local_only_usa_web_e_meteo` | `/web`, `web_search: true` e slash command con `enable_web` non riattivano la ricerca. |
| **Meteo** (Open-Meteo) | Nessuna chiamata | `backend/routers/chat.py` (blocco meteo dentro `web_search_enabled`); `backend/routers/voice.py` (`ws_local_only`) | `test_chat_direct_local_only_non_chiama_web_search_ne_meteo` | — |
| **Tool PC / computer control / rete / email / calendario / sub-agenti** | Rimossi dal set di tool passato al modello | `backend/pc_agent.py` (`LOCAL_ONLY_BLOCKED_TOOLS`, `select_agent_tools`, `stream_agent_chat`); `backend/routers/chat.py` (`allow_computer_control`); `backend/agent_runner.py` | `test_select_agent_tools_local_only_rimuove_tool_di_rete_e_mcp`; `test_stream_agent_chat_local_only_non_interroga_mcp_e_filtra_i_tool`; `test_agent_runner_*` | `ask_agent`, `delegate_subagent`, `manage_task`, `run_command`, `network_security_audit` e tool browser/email/calendar sono bloccati. |
| **MCP stdio / HTTP / SSE** | Nessun server MCP viene agganciato, anche locale | `backend/routers/chat.py` (`effective_allow_mcp`, `has_mcp`); `backend/pc_agent.py` (`should_attach_mcp`) | `test_stream_agent_chat_local_only_non_interroga_mcp_e_filtra_i_tool`; `test_slash_research_local_only_ignora_enable_web_e_non_aggancia_mcp` | Nessuna eccezione loopback in questa versione; per usare MCP occorre disattivare il lock. |
| **TTS** (Edge, fallback TARS/LuxTTS/Qwen3) | Solo motori locali (Piper, LuxTTS, Qwen3-TTS); Edge e i fallback cloud sono vietati e l'errore indica di scegliere una voce locale | `backend/voice_engine.py` (`_local_only_tts_error`, `synthesize_speech`); `backend/routers/voice.py` (`TtsRequest.local_only`, STT, WebSocket omni) | `test_tts_edge_bloccato_con_local_only`; `test_tts_fallback_edge_bloccato_per_luxtts_qwen3_e_tars`; `test_tts_locale_piper_funziona_con_local_only`; `test_api_voice_tts_local_only_non_usa_edge`; controprove senza `local_only` | I chiamanti frontend che omettono `local_only` (vedi limiti sotto) non attivano il blocco lato API. |
| **Generazione immagini** | Inferenza locale con Diffusers; nessun servizio immagini esterno | `backend/routers/media.py`, `backend/media_engine.py`, `backend/direct_engine.py` | `backend/tests/test_media_jobs.py` | Non dipende dal profilo: `/api/media/enhance-prompt` usa l'URL del provider attivo (anche API esterna) e il primo uso può scaricare pesi/modelli da Hugging Face. |
| **Embedding / memoria** | Embedder e reranker locali con `local_files_only=True`; estrazione memoria verso il target LLM attivo | `backend/memory_manager.py` (`_get_v2_embedder`, `_get_v2_reranker`, estrazione via `httpx`) | Test esistenti della suite memoria | L'estrazione memoria non riceve il flag `local_only`: con un target esterno configurato può usare quell'URL; il download iniziale dei modelli locali non è coperto dal lock. |
| **Telemetria** | Solo metadati GPU/uso salvati in SQLite locale; nessun servizio di telemetria esterno | `backend/llama_manager.py`, `backend/routers/system.py`, `backend/pc_agent.py` | Test esistenti | — |
| **Aggiornamenti / download modelli / estensioni** | **Non bloccati** da `local_only` | `backend/llama_bootstrap.py` (`api.github.com`, `huggingface.co`); `backend/model_hub.py`; `backend/direct_engine.py` (`snapshot_download`); `backend/download_qwen38.py`; `backend/extensions_engine.py` (`api.github.com`) | Nessun test di blocco: limite noto | Sono azioni esplicite di download/installazione; restano possibili chiamate in uscita anche con un profilo `local_only`. |
| **Sub-agenti** | Bloccati dai tool e dai sotto-flussi | `backend/pc_agent.py` (`run_subagent` propaga `local_only`); `backend/agent_runner.py`; `backend/supervisor_loop.py` (`local_only=True` forza worker `local` e modalità `inbox`) | `test_stream_agent_chat_*`; `test_agent_runner_*`; `test_supervisor_loop_local_only_forza_inbox_e_worker_locale` | — |
| **`/loop` e worker/supervisore** | Bloccato in chat con messaggio esplicito; il loop non parte | `backend/routers/chat.py`; `backend/supervisor_loop.py` | `test_chat_loop_bloccato_con_local_only`; `test_supervisor_loop_local_only_forza_inbox_e_worker_locale` | — |

## Cosa `local_only` non garantisce

`local_only` è un blocco applicativo lato backend, non un firewall di sistema.
Anche con il lock attivo restano possibili traffico o dati in uscita nei casi
seguenti:

- **Download e aggiornamenti:** bootstrap di `llama.cpp` e release GitHub
  (`backend/llama_bootstrap.py`), hub modelli (`backend/model_hub.py`), download
  di modelli Diffusers (`backend/direct_engine.py`), `backend/download_qwen38.py`,
  installazione estensioni da GitHub (`backend/extensions_engine.py`).
- **API OpenAI-compatible** (`backend/routers/openai_gateway.py`): usa il
  provider globale senza applicare `local_only`.
- **Estrazione memoria** (`backend/memory_manager.py`): non riceve il flag e può
  chiamare il target LLM attivo.
- **Chiamanti TTS che non passano `local_only`:** ad esempio
  `frontend/src/lib/ttsPlayer.ts`, `frontend/src/views/AgentsView.tsx`,
  `frontend/src/hooks/useAgents.ts` e
  `frontend/src/components/VoiceManagerModal.tsx` in alcuni percorsi. Se il profilo UI non invia il flag, l'endpoint non sa che il lock è
  attivo.
- **Contenuti inviati altrove dall'utente:** testo incollato in app/browser
  esterni, account email/calendario configurati e usati fuori dal profilo,
  Tailscale/LAN per accesso remoto al server.
- **Processi MCP/CLI già avviati o app same-origin:** un processo esterno o
  un'app interna trusted può accedere alla rete e alle API locali con il token.
- **Modelli e server esterni** (llama.cpp, Ollama, LM Studio, vLLM, Strata):
  hanno i propri modelli di sicurezza e non sono coperti da questo documento.

In sintesi: con `local_only` attivo il backend blocca i canali di chat (LLM
esterni, ricerca web, meteo, MCP, tool PC/rete, CLI, sub-agenti, `/loop`) e i
fallback cloud di TTS. I download/aggiornamenti, il gateway OpenAI e alcuni
chiamanti TTS restano fuori dal lock finché non vengono chiusi nei punti indicati.
