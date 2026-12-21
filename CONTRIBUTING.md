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
   pip install -r backend/requirements.txt -r backend/requirements-dev.txt
   ```

3. **Frontend (Node.js 20+)**

   ```powershell
   cd frontend
   npm install
   cd ..
   ```

## Running the tests

Run the backend test suite with pytest from the `backend/` directory:

```powershell
cd backend
pytest
```

The tests use FastAPI's `TestClient` and set a throwaway API token via the
`OMNILOCAL_API_TOKEN` environment variable, so no real configuration is needed.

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
