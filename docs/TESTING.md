# Test e verifiche

La CI in `.github/workflows/ci.yml` esegue sei job:

| Job CI | Cosa verifica |
|---|---|
| `versions` | Allineamento versione prodotto, frontend, Android, config e changelog (`scripts/check_versions.py`) |
| `backend` | Build di `expense-tracker` + pytest con coverage e soglia 48% |
| `backend-windows-paths` | Test dei percorsi Windows (`test_engine_profiles.py -k download_dirs`) |
| `frontend` | `npm ci`, lint, test unitari e build Vite |
| `expense-tracker` | `npm ci`, typecheck/lint, test e build |
| `audit` | `pip-audit` sui lockfile e `npm audit` sui progetti Node (l'eccezione documentata `xlsx` è in [docs/SECURITY_AUDIT.md](SECURITY_AUDIT.md)) |

Un cambio è considerato verificato quando la CI è verde sul commit. I comandi
locali equivalenti sono elencati in [Comandi CI](#comandi-ci).

## Preparare l'ambiente da zero

Servono Python 3.12 e Node 24 (come in CI). Dalla radice del repository, in
PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r backend\requirements.lock -r backend\requirements-audio.lock -r backend\requirements-dev.lock
cd programs\expense-tracker; npm.cmd ci; npm.cmd run build; cd ..\..
cd frontend; npm.cmd ci; cd ..
```

Su Linux/macOS/Git Bash:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r backend/requirements.lock -r backend/requirements-audio.lock -r backend/requirements-dev.lock
(cd programs/expense-tracker && npm ci && npm run build)
(cd frontend && npm ci)
```

Il virtualenv non è obbligatorio se usi un Python 3.12 con le stesse
dipendenze, ma è consigliato. `requirements-audio.lock` serve ai test vocali
(PyAV) e non va omesso. Su Windows `npm` può essere bloccato dalla policy di
esecuzione degli script PowerShell (`npm.ps1`): in tal caso usa `npm.cmd`. Il
comando `npm ci` è consigliato rispetto a `npm install` perché rispetta il
lockfile; se `node_modules` è già allineato al lock, `npm test` funziona senza
reinstallare.

## Makefile

Dalla radice, in Git Bash/Linux/macOS (su Windows `make` va eseguito da Git
Bash; in alternativa usa i comandi PowerShell equivalenti sotto):

```bash
make test            # backend + frontend + expense-tracker
make test-backend    # build expense-tracker (serve al backend) + pytest
make test-frontend
make test-expense
make lint
make build           # build expense-tracker + frontend
make coverage        # pytest con coverage e soglia 48%
make e2e             # solo smoke API end-to-end (pytest -m e2e)
make audit           # npm audit sui due progetti Node (richiede rete)
make versions        # controllo versioni allineate (niente pytest)
```

`make test` non esegue lint, build o audit: per la verifica completa usa i
comandi CI sotto o esegui `make lint build` dopo `make test`.

`PYTHON` è sovrascrivibile; per usare il virtualenv senza attivarlo:

```bash
make test PYTHON=../.venv/Scripts/python.exe
```

`test-backend` dipende da `build-expense` perché i test backend servono
`programs/expense-tracker/dist`, la build Vite reale. In CI la build viene
eseguita prima di pytest.

Equivalenti PowerShell, da `backend/`:

```powershell
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\python.exe -m pytest --cov=. --cov-report=term --cov-fail-under=48 -q
..\.venv\Scripts\python.exe -m pytest -m security -q
..\.venv\Scripts\python.exe -m pytest -m e2e -q
```

### Comandi CI

Tutti i comandi eseguiti dalla CI, riproducibili in locale. Salvo diversa
indicazione, da `backend/` usa l'interprete del virtualenv
(`..\.venv\Scripts\python.exe` su Windows, `.venv/bin/python` su
Linux/macOS). I comandi `npm` vanno eseguiti nelle rispettive cartelle e su
Windows come `npm.cmd`.

| Job | Comando |
|---|---|
| `versions` | `python scripts/check_versions.py` (dalla radice) |
| `backend` | `cd programs/expense-tracker && npm ci && npm run build`, poi da `backend/`: `pytest --cov=. --cov-report=term-missing --cov-report=xml --cov-fail-under=48` |
| `backend-windows-paths` | da `backend/`: `pytest tests/test_engine_profiles.py -k "download_dirs"` |
| `frontend` | da `frontend/`: `npm ci`, `npm run lint`, `npm test`, `npm run build` |
| `expense-tracker` | da `programs/expense-tracker/`: `npm ci`, `npm run lint`, `npm test`, `npm run build` |
| `audit` | `pip-audit -r backend/requirements.lock --ignore-vuln CVE-2026-137940`, `pip-audit -r backend/requirements-audio.lock`, `pip-audit -r backend/requirements-dev.lock` (eccezione Pillow documentata in [SECURITY_AUDIT.md](SECURITY_AUDIT.md)); da `frontend/`: `npm audit --omit=dev --audit-level=high`; da `programs/expense-tracker/`: `npm audit --omit=dev --audit-level=high` (non bloccante per l'eccezione `xlsx` documentata) |

L'audit richiede rete: in un ambiente offline può fallire per assenza del
registro, non per un difetto del codice. La suite pytest, al contrario, non
deve richiedere rete (vedi [Test senza rete](#test-senza-rete)).

## Marker pytest

La configurazione è in `backend/pyproject.toml`; i marker registrati sono:

| Marker | Uso |
|---|---|
| `security` | test di sicurezza (auth, path, sandbox, privacy, segreti) |
| `e2e` | smoke end-to-end con processo uvicorn e DB temporaneo |
| `slow` | test lenti, da escludere nel ciclo di sviluppo rapido |
| `windows` | test specifici per percorsi o comportamenti Windows |

Esempi:

```powershell
..\.venv\Scripts\python.exe -m pytest -m security -q
..\.venv\Scripts\python.exe -m pytest -m e2e -q
..\.venv\Scripts\python.exe -m pytest -m "not e2e" -q
..\.venv\Scripts\python.exe -m pytest -m "security or windows" -q
```

Un test può essere marcato con `@pytest.mark.security` oppure, per un intero
file, con `pytestmark = pytest.mark.security` dopo gli import. I marker non
cambiano il risultato della suite completa: `pytest` esegue tutti i test.

## Eseguire un singolo test

Da `backend/`:

```powershell
..\.venv\Scripts\python.exe -m pytest tests/test_backup.py -q
..\.venv\Scripts\python.exe -m pytest tests/test_backup.py -k "restore" -vv
..\.venv\Scripts\python.exe -m pytest tests/e2e/test_smoke.py::test_api_smoke_status_auth_chat_backup -vv
```

Opzioni utili: `-x` (si ferma al primo errore), `--lf` (riesegue gli ultimi
falliti), `--collect-only -q` (mostra la selezione senza eseguire).

## Organizzazione dei test backend

- `backend/tests/test_*.py`: test per area o regressione (`test_auth.py`,
  `test_api.py`, `test_backup.py`, `test_openai_gateway.py`, `test_openapi.py`,
  `test_engine_profiles.py`, `test_media_jobs.py`, ...).
- `backend/tests/security/`: test di sicurezza marcati `security`
  (`test_app_factory_headers.py`, `test_cli_execution.py`,
  `test_mcp_env_scrub.py`, `test_desktop_launch.py`).
- `backend/tests/e2e/test_smoke.py`: unico smoke API end-to-end marcato `e2e`,
  con processo `uvicorn` reale su loopback e DB temporaneo.
- `backend/tests/conftest.py`: token di test, fixture `client`, `auth` e utility
  condivise.

### Mappa test → funzionalità

La tabella collega le funzioni di [`FEATURES.md`](FEATURES.md) ai test
principali; i file frontend sono in `frontend/tests/`.

| Funzione / area | Test backend | Test frontend o altri |
|---|---|---|
| API, auth, OpenAPI | `test_auth.py`, `test_api.py`, `test_phase2.py`, `test_openapi.py`, `test_phase14_security.py` | — |
| Privacy Lock e sicurezza | `test_privacy_enforcement.py`, `test_worker_security.py`, `test_sandbox.py`, `tests/security/` | — |
| Chat e streaming SSE | `test_chat_sse_contract.py`, `test_chat_empty_reasoning.py`, `test_audit_regressions.py` | `chatSseContract.test.ts`, `chatRouting.test.ts` |
| Provider e modelli locali | `test_personal_domains.py`, `test_engine_profiles.py` | — |
| Memoria persistente e v2 | `test_memory_ops.py`, `test_memory_v2_mirror.py`, `test_memory_v2_permissions.py`, `test_memory_v2_export_import.py`, `test_memory_v2_rerank_shadow.py`, `test_memory_metrics_integration.py` | `extensionsMcp2Memory.test.ts` |
| Voce, Live Voice, TTS | `test_voice_live_turns.py`, `test_voice_loop_guard.py`, `test_luxtts_routing.py` | `voiceLiveState.test.ts` |
| Media e generazione immagini | `test_media_jobs.py` (worker mockato) | `mediaStudioState.test.ts` |
| Gateway OpenAI-compatible | `test_openai_gateway.py` | — |
| Backup, migrazioni, dati | `test_backup.py`, `test_database_pragma.py`, `test_data_lifecycle.py` | — |
| Personal OS (Pantry/Finance) | `test_personal_os.py`, `test_pantry_import.py`, `test_finance_ai.py` | — |
| Estensioni, integrazioni, MCP | `test_extensions_mcp2_memory.py`, `test_integrations.py` | `extensionsMcp2Memory.test.ts` |
| Agenti, PC control, ricerca | `test_agent_safety.py`, `test_pc_improvements.py`, `test_pc_noca_layer.py`, `test_web_trigger.py`, `test_search_query_alias.py` | — |
| App Factory e formazione | `test_app_factory_training.py`, `test_apps_sync.py`, `tests/security/test_app_factory_headers.py` | `appFactoryConsent.test.ts` |
| Docker e packaging | `test_docker_packaging.py` | — |
| Navigazione e UI | — | `navigation.test.ts`, `settingsRegistry.test.ts`, `searchPalette.test.ts`, `themeAppearance.test.ts`, `webllmStream.test.ts` |
| Smoke E2E API | `tests/e2e/test_smoke.py` | — |
| Expense Tracker | — | `programs/expense-tracker/tests/omnilocal.test.ts` |

Le funzioni **Sperimentale** o non testabili in CI (motori vocali reali, GPU,
WebView2, dispositivo Android, LLM reale) richiedono le verifiche manuali
elencate sotto; l'assenza di un test automatico non equivale a una verifica.

## Fixture e isolamento

- `backend/tests/conftest.py` imposta `OMNILOCAL_API_TOKEN=test-token-123` se
  non è già presente, crea `TEST_TOKEN`, una fixture `client` con
  `TestClient(main.app)` e la fixture `auth` con l'header
  `Authorization: Bearer ...`. Il `TestClient` è in-process e non esegue il
  `lifespan` dell'app: i test unitari non avviano motori, widget o scheduler.
- Usa `tmp_path`/`tmp_path_factory` per database, backup e file temporanei.
  Non scrivere nel database reale né in `scratch/computer_agent/STOP`.
- Per test che richiedono un processo reale (come `tests/e2e/test_smoke.py`),
  imposta `OMNILOCAL_DATA_DIR` su una directory temporanea **prima** di
  importare `main` o di avviare `uvicorn`: `database.py` inizializza il DB
  all'import.
- `tests/e2e/test_smoke.py` usa la fixture `live_stack`: avvia `uvicorn` su una
  porta loopback libera con token di test, `OMNILOCAL_MEMORY_V2_EMBEDDINGS=off`,
  `HF_HUB_OFFLINE=1` e un provider OpenAI finto locale. Il test verifica
  `/api/status`, auth, impostazioni con provider finto, chat SSE, export e
  restore del backup.
- `tests/test_engine_profiles.py::test_download_dirs_validation_and_cancel_endpoint`
  è marcato `windows` e viene eseguito anche nel job Windows della CI.

## Aggiungere un test

Convenzioni per nuovi test backend/frontend:

1. Scegli il file per area (`test_<dominio>.py`), `tests/security/` per la
   sicurezza o `tests/e2e/` per lo smoke con processo reale. Se il test copre
   una funzione di `FEATURES.md`, aggiungi la riga nella mappa test →
   funzionalità.
2. Isola lo stato: `tmp_path`/`tmp_path_factory` per DB, backup, config e file;
   `OMNILOCAL_DATA_DIR` temporaneo prima di importare `main` se il test avvia
   un processo; nessuna scrittura in `backend/config.json`, nel DB dell'utente o
   in `scratch/computer_agent/STOP`.
3. Nessuna rete reale: mocka HTTP/subprocess o usa un server finto su
   `127.0.0.1`; imposta `HF_HUB_OFFLINE=1` e
   `OMNILOCAL_MEMORY_V2_EMBEDDINGS=off` quando serve. I test che richiedono
   Internet, GPU o un motore reale non vanno nella suite ordinaria: vanno
   documentati come verifica manuale o in un job separato.
4. Chiudi server, processi, thread e client nel teardown; non usare `sleep`
   arbitrari e non occupare la porta `8000` (usa una porta loopback libera).
5. Usa un marker solo se aggiunge selezione utile (`security`, `e2e`, `slow`,
   `windows`), non per saltare test. Non mascherare fallimenti con
   `skip`/`xfail`.
6. Verifica con il file singolo (`pytest tests/test_x.py -q`), poi con
   `pytest -q` e, per la sicurezza, `pytest -m security -q`; per il frontend
   `npm test` (e `npm run lint`).

## Aggiungere un test di sicurezza

1. Crea `backend/tests/security/test_<argomento>.py` (i test esistenti in
   `backend/tests/security/` sono già marcati).
2. Aggiungi in cima:

   ```python
   import pytest

   pytestmark = pytest.mark.security
   ```

   Per un singolo test usa `@pytest.mark.security`; per la privacy resta valido
   anche `backend/tests/test_privacy_enforcement.py`, già marcato.
3. Il test deve fallire se la protezione viene rimossa (es. 401/403 atteso,
   path traversal respinto, token non loggato) e non deve dipendere dalla rete.
4. Verifica con `..\.venv\Scripts\python.exe -m pytest -m security -q` e con la
   suite completa. Non usare `skip`/`xfail` per nascondere fallimenti: vanno
   corretti o documentati come limite noto.

## Test senza rete

La suite non richiede GPU, Internet o pesi reali: rete, motori vocali, worker
e processi esterni sono simulati nei test. In pratica:

- mocka `httpx`/`urllib`/`subprocess` con `monkeypatch` oppure avvia un server
  finto su `127.0.0.1` (come il provider E2E);
- non chiamare servizi esterni, Hugging Face, API LLM o `localhost:8000` del
  server di sviluppo;
- non scaricare modelli: per `memory_v2` imposta
  `OMNILOCAL_MEMORY_V2_EMBEDDINGS=off` (e `HF_HUB_OFFLINE=1` nei sottoprocessi)
  prima dell'avvio;
- usa `tmp_path` per i file e non lasciare processi/thread attivi dopo il test;
  chiudi server e processi nel teardown;
- niente `sleep` arbitrari: attendi una condizione con timeout (come il poll su
  `/api/version` nello smoke E2E);
- i test che servono `/apps/expense-tracker/` usano la build Vite reale in
  `programs/expense-tracker/dist`; in CI viene compilata prima di pytest.

## Frontend ed Expense Tracker

I test frontend usano il test runner nativo di Node (`node --test`) con
TypeScript; non c'è Vitest o Jest. Dalla cartella `frontend/` (su Windows usa
`npm.cmd` se `npm` è bloccato):

```powershell
npm.cmd ci
npm.cmd run lint          # oxlint
npm.cmd test              # node --test tests/*.test.ts
npm.cmd run build         # tsc -b && vite build
node --test tests/chatSseContract.test.ts   # un solo file
```

I file di test sono in `frontend/tests/`:
`mediaStudioState.test.ts`, `voiceLiveState.test.ts`, `chatRouting.test.ts`,
`webllmStream.test.ts`, `navigation.test.ts`, `settingsRegistry.test.ts`,
`searchPalette.test.ts`, `extensionsMcp2Memory.test.ts`,
`themeAppearance.test.ts`, `chatSseContract.test.ts`,
`appFactoryConsent.test.ts`. La build del frontend (`frontend/dist/`) serve
anche al backend per la SPA.

Per `programs/expense-tracker/`:

```powershell
npm.cmd ci
npm.cmd run lint          # tsc -b --noEmit
npm.cmd test              # node --test tests/*.test.ts
npm.cmd run build         # dist/ usata dai test backend
```

La build di `expense-tracker` (`programs/expense-tracker/dist/`) deve esistere
prima di pytest: in CI viene eseguita nel job `backend`, e in locale con
`make test-backend` o `npm run build` nella cartella.

Non è presente un test E2E browser automatico con Playwright: l'installazione
dei browser è troppo pesante per i sei job attuali. La verifica
dell'interfaccia resta nella smoke manuale qui sotto; se in futuro servirà un
E2E browser, va aggiunto in `e2e/` con `@playwright/test` e un job notturno o
manuale (`workflow_dispatch`), non nei job di ogni push. Lo smoke API
end-to-end esistente è `backend/tests/e2e/test_smoke.py` (`pytest -m e2e`,
oppure `make e2e`).

## Build e artefatti

Dalla radice, i passi che la CI esegue prima dei test o per verificare la build:

```powershell
# Versione allineata su backend, frontend, Android, config e changelog
.\.venv\Scripts\python.exe scripts\check_versions.py

# Build Expense Tracker (serve al backend e all'app interna)
cd programs\expense-tracker; npm.cmd ci; npm.cmd run build; cd ..\..

# Build frontend (SPA servita dal backend, asset in frontend\dist)
cd frontend; npm.cmd ci; npm.cmd run build; cd ..

# Test frontend ed Expense Tracker
cd frontend; npm.cmd run lint; npm.cmd test; cd ..
cd programs\expense-tracker; npm.cmd run lint; npm.cmd test; cd ..\..
```

La build del desktop Windows (`desktop\build_exe.ps1`) e quella Android
(`frontend\android` con Gradle wrapper) non fanno parte della suite automatica
di ogni push: per i requisiti e i comandi verificabili vedi
[`DESKTOP.md`](DESKTOP.md), [`INSTALL_WINDOWS.md`](INSTALL_WINDOWS.md) e
[`ANDROID_BUILD.md`](ANDROID_BUILD.md). Se modifichi questi percorsi, esegui
almeno una build locale o documenta chiaramente cosa non è stato verificato.

## Verifiche manuali non automatizzabili in CI

Alcune funzioni dipendono da hardware o servizi esterni e richiedono una smoke
test manuale prima di una release:

- avvio reale di llama.cpp e download di un modello;
- Desktop Windows `OmniLocal.exe` e WebView2;
- sintesi vocale reale con Piper/Qwen3-TTS/LuxTTS e Live Voice;
- generazione immagini con `media_venv` e GPU;
- server MCP reali, agenti CLI, PC control e Android su dispositivo;
- esposizione LAN/Tailscale con token;
- interfaccia web nel browser (Playwright non è automatizzato).

Quando una verifica manuale non è stata eseguita, dichiaralo nel report del
cambiamento invece di dedurla dai test automatici.

## Troubleshooting

| Sintomo | Causa probabile e rimedio |
|---|---|
| `ModuleNotFoundError` per PyAV/audio o winget in CI | Manca `requirements-audio.lock`: reinstalla con `pip install --require-hashes -r backend/requirements.lock -r backend/requirements-audio.lock -r backend/requirements-dev.lock` |
| Test backend che servono `/apps/expense-tracker/` falliscono | Manca `programs/expense-tracker/dist`: esegui `npm ci && npm run build` in quella cartella oppure `make test-backend` |
| `npm` non riconosciuto o bloccato dalla policy PowerShell | Su Windows usa `npm.cmd` (o `npx.cmd`); non cambiare la policy di sistema |
| Test frontend falliscono per sintassi TypeScript o test runner | Serve Node 24 come in CI; verifica `node --version` e reinstalla con `npm ci` |
| `make` non disponibile su Windows | Esegui i comandi PowerShell equivalenti o usa Git Bash/WSL; `make` non è richiesto dalla suite |
| `pytest` non trova test o usa un DB sbagliato | Esegui da `backend/`; imposta `OMNILOCAL_DATA_DIR` temporaneo prima dell'import per i test con processo reale; non lanciare contro il server live su `8000` |
| `pytest -m e2e` fallisce in avvio del server | La porta loopback è occupata o un firewall/antivirus blocca `python.exe`/`uvicorn`; libera la porta, consenti l'eseguibile o riprova senza servizi concorrenti. Non terminare il server di sviluppo dell'utente |
| Un test PC/agent segnala `STOP` o uno stato residuo | I test devono usare `tmp_path`; controlla di non avere file `STOP` scritti nel percorso reale e non cancellare dati dell'utente |
| `pip-audit` o `npm audit` falliscono offline | L'audit richiede il registro; esegui quando c'è rete. Un errore di rete non è un finding di sicurezza |
| Coverage sotto 48% o inferiore al previsto | Esegui la suite completa da `backend/` con `--cov=.`; aggiungi test per il codice nuovo invece di abbassare la soglia |
| Test Windows di `download_dirs` falliscono solo in locale | Ricontrolla con `pytest tests/test_engine_profiles.py -k "download_dirs" -vv`; sul runner Windows della CI deve passare |
| Un test è lento o lascia processi | Usa `-m "not slow"` durante lo sviluppo e verifica il teardown; `-m slow` va eseguito prima della PR |

Se un test fallisce, non aggiungere `skip`/`xfail` per farlo passare: correggi
la causa o documenta il limite noto in una Issue e nel report della PR.

## Coverage

La soglia minima in CI è **48%** (`--cov-fail-under=48`); il report XML è
caricato come artefatto `backend-coverage`. La soglia è una rete di sicurezza,
non un obiettivo: aggiungi test per il codice nuovo e non abbassarla.

Il job `backend` aggiunge al job summary la copertura per area:

| Area | File inclusi |
|---|---|
| `routers` | `routers/*` |
| `features/apps` | `features/*` |
| `security` | `server_core.py`, `worker_security.py`, `mcp_client.py`, `secrets_vault.py`, `tool_approval.py`, `pc_action_gate.py` |
| `agent` | `agent_*.py` |

Per riprodurre il report per area dopo `make coverage`:

```powershell
..\.venv\Scripts\python.exe -m coverage report --include="routers/*" --format=total
..\.venv\Scripts\python.exe -m coverage report --include="features/*" --format=total
..\.venv\Scripts\python.exe -m coverage report --format=total
```
