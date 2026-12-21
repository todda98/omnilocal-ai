# Test e verifiche

La CI in `.github/workflows/ci.yml` esegue cinque job: backend con coverage,
validazione percorsi Windows, build/lint/test frontend, Expense Tracker e audit
dipendenze (`pip-audit` e `npm audit`; l'eccezione documentata `xlsx` è in
[docs/SECURITY_AUDIT.md](SECURITY_AUDIT.md)). Un cambio è considerato verificato
quando la CI è verde sul commit.

## Preparare l'ambiente da zero

Serve Python 3.12 e Node 24. Dalla radice del repository, in PowerShell:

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
dipendenze, ma è consigliato. Su Windows `npm` può essere bloccato dalla policy
di esecuzione degli script PowerShell (`npm.ps1`): in tal caso usa `npm.cmd`.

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
```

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

CI esegue, nelle rispettive cartelle:

```bash
npm ci
npm run lint
npm test
npm run build
```

La build del frontend serve anche al backend per la SPA.

Non è presente un test E2E browser automatico con Playwright: l'installazione
dei browser è troppo pesante per i quattro job attuali. La verifica
dell'interfaccia resta nella smoke manuale qui sotto; se in futuro servirà un
E2E browser, va aggiunto in `e2e/` con `@playwright/test` e un job notturno o
manuale (`workflow_dispatch`), non nei job di ogni push.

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
