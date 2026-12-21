# Contributing to OmniLocal AI

Thanks for your interest in contributing! This guide covers setup, running
tests, and the conventions we follow.

## Setup

1. **Clone the repository**

   ```powershell
   git clone https://github.com/todda98/omnilocal-ai.git
   cd omnilocal-ai
   ```

2. **Backend (Python 3.12)**

   Create a virtual environment and install the dependencies:

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1   # Windows (use `source .venv/bin/activate` on Linux/macOS)
   pip install --require-hashes -r backend/requirements.lock -r backend/requirements-audio.lock -r backend/requirements-dev.lock
   ```

   `backend/requirements.lock`, `requirements-audio.lock` and
   `requirements-dev.lock` are generated with `pip-compile` (hashes included)
   from the corresponding `.txt` inputs. After changing a `.txt` file, or after
   merging a Dependabot Python PR, regenerate the lock from `backend/`:

   ```powershell
   python -m piptools compile --generate-hashes --output-file requirements.lock requirements.txt
   python -m piptools compile --generate-hashes --output-file requirements-audio.lock requirements-audio.txt
   python -m piptools compile --allow-unsafe --generate-hashes --output-file requirements-dev.lock requirements-dev.txt
   ```

   Do not edit `requirements*.lock` by hand; CI installs with
   `--require-hashes`. The `backend/requirements.txt` and
   `requirements-audio.txt` files stay as lower-bound inputs.
   `requirements.txt` include `pywin32; sys_platform == "win32"` (transitivo
   di `mcp`) così il lock generato su Windows resta installabile su Linux,
   Docker e CI Ubuntu. `requirements-dev.lock` va generato con
   `--allow-unsafe` per pinare `pip` e `setuptools` richiesti da `pip-tools`.

3. **Frontend (Node.js 24, come in CI)**

   ```powershell
   cd frontend
   npm ci
   cd ..
   ```

## Running the tests

Run the backend test suite with pytest from the `backend/` directory:

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -q
```

The tests use FastAPI's `TestClient` and set a throwaway API token via the
`OMNILOCAL_API_TOKEN` environment variable, so no real configuration is needed.
Per la guida completa a prerequisiti, marker, test frontend/Expense Tracker,
coverage, E2E, verifiche manuali e troubleshooting vedi
[docs/TESTING.md](docs/TESTING.md); i comandi della CI sono riprodotti in
[Comandi CI](docs/TESTING.md#comandi-ci).

## Building the frontend

```powershell
cd frontend
npm run build
```

The build output goes to `frontend/dist/` and is served by the backend.

## Running the server

Either double-click `avvia-server.bat` (Windows) or run:

```powershell
python backend/run_server.py
```

## Code conventions

### Backend

- HTTP endpoints live in **routers** under `backend/routers/` (one module per
  domain: `chat`, `models`, `media`, `voice`, ...). Register new routers in
  `backend/main.py`.
- Shared helpers (config access, path safety, llama-server management, ...) go
  in `backend/server_core.py` rather than being duplicated across routers.

### Frontend

- React 19 + Vite + Tailwind CSS 4, with `frontend/android/` for the Capacitor
  Android app.
- **All API calls** must go through the helpers in `frontend/src/lib/server.ts`
  — do not call `fetch` directly from components.
- **Token handling** lives in `frontend/src/lib/token.ts` — never hardcode or
  store tokens anywhere else.

### Commit style

Use [conventional commits](https://www.conventionalcommits.org/):

- `feat:` new feature
- `fix:` bug fix
- `docs:` documentation only
- `refactor:`, `chore:`, `test:` as appropriate

Example: `feat: add model download progress bar`

## Security rule

**Never commit `backend/config.json`, API tokens, or any other secrets.**
`config.json` may contain your local API token and machine-specific paths.
If you suspect a token was committed, revoke it immediately.

## Licensing & Contributor Agreement

OmniLocal AI is dual-licensed under **GNU AGPL-3.0** and an optional
**Commercial License**. See [LICENSE](LICENSE) for the AGPL text,
[docs/LICENSING.md](docs/LICENSING.md) for the FAQ and [NOTICE](NOTICE) for
the dual-licensing notice.

**Before opening a Pull Request, sign the CLA** ([CLA.md](CLA.md)): the
project needs sufficient rights to distribute your contribution under both
the AGPL-3.0 and the commercial license. Contributions without a signed CLA
cannot be merged while the project remains dual-licensed. Follow the signature instructions in
`CLA.md` and tick the CLA checklist item in the pull request template. If you
contribute on behalf of an employer or client, use the corporate section.
The CLA text should be reviewed by a lawyer before it is enforced.
