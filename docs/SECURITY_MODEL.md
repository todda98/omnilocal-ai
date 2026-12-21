# Modello di sicurezza di OmniLocal AI

Questo documento descrive i confini di fiducia reali del progetto allo stato
attuale. Non è una certificazione: ogni affermazione va verificata nel codice
e nei test indicati. Le righe cambiano nel tempo: valgono i nomi di funzione
e i test come riferimento stabile.

## 1. Confini di fiducia

| Componente | Fiducia | Rischio principale | Riferimento |
|---|---|---|---|
| Browser / Web UI | stessa origine del backend | XSS e app interne same-origin; il token API è in `localStorage` | `frontend/src/lib/token.ts`; `backend/main.py` |
| App Factory / `/apps/<slug>/` | codice considerato trusted same-origin | accesso a `localStorage`, API locali e state senza isolamento di origine | `backend/main.py` (`INTERNAL_APP_CSP`); `backend/tests/security/test_app_factory_headers.py` |
| API HTTP | protetta da token salvo eccezioni | token in chiaro in `config.json`; endpoint esenti | `backend/main.py` (`api_token_auth_middleware`); `backend/server_core.py` (`get_configured_api_token`); `backend/config.py` |
| Desktop Windows | avvia e controlla il backend | bind di rete e token mancante | `desktop/omnilocal_desktop.py` (`build_backend_launch`); `backend/tests/security/test_desktop_launch.py` |
| MCP stdio | processo figlio locale | ereditarietà variabili d'ambiente sensibili | `backend/mcp_client.py` (`_with_mcp_session`); `backend/tests/security/test_mcp_env_scrub.py` |
| MCP HTTP/SSE | servizio esterno configurato | chiamate verso URL esterni; i dati inviati dipendono dal server MCP | `backend/mcp_client.py` (`_with_mcp_session`) |
| CLI agent | eseguibile locale scelto dall'utente | iniezione argomenti, ambiente con segreti | `backend/personas.py` (`build_cli_agent_argv`); `backend/routers/chat.py`; `backend/tests/security/test_cli_execution.py` |
| LLM locale/esterno | provider scelto dal profilo | `local_only` filtra target LLM, ricerca web, MCP, tool di rete/PC, CLI e TTS Edge; restano fuori download/aggiornamenti e gateway OpenAI | `backend/llm_providers.py` (`enforce_local_only_target`); `backend/tests/test_privacy_enforcement.py`; `docs/PRIVACY_ENFORCEMENT.md` |
| Docker / LAN / Tailscale | rete potenzialmente non fidata | CORS wildcard di default, token obbligatorio su host non locale | `backend/main.py` (CORS); `backend/run_server.py` |
| Android / Capacitor | dispositivo dell'utente | token e traffico verso il server configurato | `frontend/android/`; `frontend/src/lib/token.ts` |

## 2. Autenticazione API e token

- Il token API è accettato come `Authorization: Bearer ...` oppure header
  `X-OmniLocal-Token` (`backend/main.py`, `api_token_auth_middleware`).
- Route esenti dal token: `/api/status`, `/api/download-apk`, `/api/version`,
  `/api/mesh/status`, `/api/local-token`,
  `/api/integrations/google/callback` (`backend/main.py`). Tutte le altre
  `/api/*` rispondono `401` senza token valido.
- `/api/local-token` restituisce il token solo a richieste loopback
  (`request.client.host` in `127.0.0.1`/`::1`/`localhost`) e con `Origin`
  assente o locale (`backend/routers/system.py`, `api_get_local_token`; test
  `backend/tests/test_phase2.py`). Dietro un reverse proxy che termina la
  connessione, `request.client.host` può diventare loopback: **non esporre
  `/api/local-token` tramite il proxy**.
- Il token è salvato in chiaro in `backend/config.json` (generato al primo
  avvio se manca, `backend/config.py`) o passato via `OMNILOCAL_API_TOKEN`.
  I segreti dei provider LLM sono invece cifrati con Fernet
  (`backend/secrets_vault.py`, `backend/database.py`). Non dichiarare quindi
  che "tutti i segreti sono cifrati".
- CORS: default `allow_origins=["*"]` con `allow_credentials=False`
  (`backend/main.py`). È override-abile con `OMNILOCAL_CORS_ORIGINS`. Il token
  resta necessario per le rotte protette, ma il default ampio è un rischio
  accettato da ridurre (vedi piano, P2).
- In modalità `OMNILOCAL_ROLE=worker` le rotte non consentite sono bloccate
  con `403` dallo stesso middleware (`backend/worker_security.py`).

## 3. Desktop Windows

`desktop/omnilocal_desktop.py` avvia il backend con
`build_backend_launch(project_root, port, api_token)`:

- senza token (né env né `config.json`), l'host è forzato a `127.0.0.1`,
  anche se `config.json` contiene `server_host: "0.0.0.0"`;
- con token, usa `server_host` configurato oppure `0.0.0.0`;
- passa sempre `--host` e `--port` espliciti a `run_server.py` (o a uvicorn);
- rimuove `OMNILOCAL_INSECURE_LAN` dall'ambiente del figlio: il desktop non
  forza mai l'override insicuro.

Test: `backend/tests/security/test_desktop_launch.py`. `backend/run_server.py`
rifiuta comunque di partire su host non locale senza token, salvo
`OMNILOCAL_INSECURE_LAN=1` impostato consapevolmente dall'utente.

## 4. MCP

- **stdio:** `_with_mcp_session` non copia più `os.environ`; usa
  `pc_noca_layer.scrub_subprocess_env()` e aggiunge solo l'env esplicito
  cifrato in `env_enc` del server MCP
  (`backend/mcp_client.py`; `backend/tests/security/test_mcp_env_scrub.py`).
  Un server MCP resta comunque un processo con accesso alla rete: questo
  punto non impedisce chiamate esterne, solo l'ereditarietà di credenziali.
- **HTTP/SSE:** l'URL e gli header sono configurati dall'utente; non esiste
  un flag per-server `local_only`. Con un profilo `local_only` il backend non
  aggancia **nessun** server MCP (stdio, HTTP o SSE), anche loopback
  (`backend/routers/chat.py`, `backend/pc_agent.py`; test
  `test_privacy_enforcement.py`).

## 5. CLI agent

`personas.build_cli_agent_argv` restituisce sempre una lista di argomenti
(`argv`), mai una stringa di shell:

- i preset (`claude`, `codex`, `gemini`, `agy`, `aider`, `noca`) usano argv;
- i comandi custom sono tokenizzati con `shlex.split`, i metacaratteri
  (`; & | < > \`` e newline) sono rifiutati, `{prompt}` viene sostituito
  dentro un singolo token;
- `backend/routers/chat.py` esegue con `shell=False` e
  `env=pc_noca_layer.scrub_subprocess_env()`; un eventuale `shell_cmd` viene
  scartato.

Test: `backend/tests/security/test_cli_execution.py` e
`backend/tests/test_extensions_mcp2_memory.py`.

## 6. App Factory e app interne

- Le app in `programs/<slug>/dist` sono servite same-origin su
  `/apps/<slug>/`. Il path traversal è bloccato dalla risoluzione sotto la
  root dell'app (`backend/main.py`, `serve_internal_app`; test
  `test_internal_app_path_traversal_still_404`).
- Le risposte hanno `Content-Security-Policy` con
  `default-src 'self'`, `connect-src 'self'`, `frame-src 'none'`,
  `form-action 'none'`, `object-src 'none'` (`INTERNAL_APP_CSP`). Serve a
  limitare exfiltration e framing; **non** impedisce a un'app same-origin di
  chiamare le API locali con il token in `localStorage`. `'unsafe-inline'`
  resta necessario finché le app generate usano script inline.
- Gli iframe delle app generate hanno
  `sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-downloads"`:
  è un irrobustimento, non un confine di sicurezza, perché `allow-same-origin`
  è necessario per `window.OmniApp`, `localStorage` e l'accesso allo state.
  L'isolamento su origine separata con token scoped è un lavoro successivo.
- Prima di aprire un'app generata l'interfaccia mostra un avviso bloccante di
  consenso; il consenso è locale al browser (`localStorage`,
  `omnilocal_allow_app_factory`) e si gestisce da Impostazioni → App Factory o
  dal banner in App/Programs. Non è un controllo lato server.
- `owner_id` e `app_id` sono validati sugli endpoint di stato (rifiuto con
  HTTP 400 di valori malformati o con path traversal), ma `owner_id` resta una
  chiave di partizione, non un'autenticazione: lo stesso token accede a tutte
  le partizioni.
- Le pagine e gli asset `/apps/*` sono serviti senza token; `/api/apps/*` è
  dietro il middleware del token quando `OMNILOCAL_API_TOKEN` è impostato.
- Dettagli, capacità di un'app malevola e mitigazioni in
  [`APP_FACTORY_SECURITY.md`](APP_FACTORY_SECURITY.md). Resta limite noto
  l'assenza di un interruttore per disabilitare App Factory su LAN/Tailscale.

## 7. Dati in uscita e `local_only`

`llm_providers.enforce_local_only_target` filtra il **target LLM** quando un
profilo ha `local_only`: consente modelli locali (llama.cpp, Strata, URL
loopback) e blocca provider esterni. Con `local_only` attivo il backend blocca
anche ricerca web, meteo, MCP, tool PC/computer control/rete, CLI agent,
sub-agenti, `/loop` e i fallback Edge TTS (`backend/routers/chat.py`,
`backend/pc_agent.py`, `backend/voice_engine.py`, `backend/agent_runner.py`,
`backend/supervisor_loop.py`). Restano fuori dal lock download/aggiornamenti di
modelli e runtime, il gateway OpenAI-compatible, l'estrazione memoria e alcuni
chiamanti TTS frontend: elenco completo in `docs/PRIVACY_ENFORCEMENT.md`.
Test: `backend/tests/test_privacy_enforcement.py`. Non usare `local_only` come
garanzia assoluta di assenza di traffico in uscita.

## 8. Cosa non è garantito

- XSS: il token in `localStorage` è leggibile da script eseguiti nella stessa
  origine, incluse app generate. La CSP è una mitigazione, non una prova.
- Isolamento tra app interne: condividono origine, token e storage.
- Segreti in chiaro: `api_token` in `config.json` non è cifrato.
- MCP e CLI: possono accedere alla rete e a file concessi dall'OS; lo scrub
  dell'ambiente non è un sandbox di processo. Con `local_only` attivo il backend
  non li avvia, ma questo non isola processi già in esecuzione o avviati fuori
  dall'app.
- Modelli e server esterni (llama.cpp, Ollama, LM Studio, vLLM, ecc.) hanno
  i propri modelli di sicurezza e non sono coperti da questo documento.
- Aggiornamenti, backup e telemetria: non sono ancora descritti qui in modo
  esaustivo; vedi Known Limitations nel README e il piano di remediation.

## 9. Test di riferimento

- `backend/tests/security/test_desktop_launch.py`
- `backend/tests/security/test_mcp_env_scrub.py`
- `backend/tests/security/test_cli_execution.py`
- `backend/tests/security/test_app_factory_headers.py`
- `backend/tests/test_phase2.py`
- `backend/tests/test_pc_noca_layer.py`
- `backend/tests/test_phase14_security.py`
- `backend/tests/test_auth.py`
- `backend/tests/test_worker_security.py`
