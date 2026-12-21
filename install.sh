#!/usr/bin/env bash
# Installa OmniLocal AI su Linux/macOS (best effort) senza sudo.
# Uso: ./install.sh [--docker] [--no-start]
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE="native"
NO_START=0

usage() {
  cat <<'EOF'
Uso: ./install.sh [--docker] [--no-start]

  --docker     mostra come avviare OmniLocal con Docker Compose e termina
  --no-start   installa e compila senza avviare il server
  -h, --help   mostra questo aiuto

Prerequisiti nativi: Python 3.12+, Node.js 24+, git.
Nessun comando richiede sudo e non vengono modificati file di sistema.
EOF
}

for arg in "$@"; do
  case "$arg" in
    --docker) MODE="docker" ;;
    --no-start) NO_START=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Opzione sconosciuta: $arg" >&2; usage >&2; exit 2 ;;
  esac
done

if [ "$MODE" = "docker" ]; then
  cat <<'EOF'
Uso Docker Compose (consigliato per Linux server):

  echo "OMNILOCAL_API_TOKEN=$(python3 -c 'import secrets; print(secrets.token_hex(32))')" > .env
  docker compose up -d --build
  curl -fsS http://127.0.0.1:8000/api/status

Il token in .env e' obbligatorio: il container ascolta su 0.0.0.0 e rifiuta
l'avvio senza OMNILOCAL_API_TOKEN. Dettagli, volumi e backup in docs/DOCKER.md.
EOF
  exit 0
fi

missing=0

find_python() {
  for candidate in python3.12 python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then
      if "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)' >/dev/null 2>&1; then
        echo "$candidate"
        return 0
      fi
    fi
  done
  return 1
}

if ! PYTHON_BIN="$(find_python)"; then
  echo "ERRORE: serve Python 3.12 o superiore (python3.12/python3)." >&2
  echo "Suggerimento: installa Python 3.12 dal gestore pacchetti della distribuzione o da https://www.python.org/downloads/." >&2
  missing=1
fi

if ! command -v node >/dev/null 2>&1; then
  echo "ERRORE: serve Node.js 24 o superiore (node non trovato)." >&2
  echo "Suggerimento: installa Node 24 da https://nodejs.org/ o con nvm." >&2
  missing=1
elif ! node -e 'const major = Number(process.versions.node.split(".")[0]); process.exit(major >= 24 ? 0 : 1)' >/dev/null 2>&1; then
  echo "ERRORE: serve Node.js 24 o superiore; trovato $(node --version)." >&2
  missing=1
fi

if ! command -v git >/dev/null 2>&1; then
  echo "ERRORE: git non trovato. Installalo dal gestore pacchetti della distribuzione." >&2
  missing=1
fi

if ! command -v npm >/dev/null 2>&1; then
  echo "ERRORE: npm non trovato (incluso con Node.js)." >&2
  missing=1
fi

if [ "$missing" -ne 0 ]; then
  echo "Installazione interrotta: installa i prerequisiti mancanti e riprova." >&2
  exit 1
fi

cd "$ROOT_DIR"
echo "==> OmniLocal AI in $ROOT_DIR"
echo "==> Python: $PYTHON_BIN ($("$PYTHON_BIN" --version 2>&1))"
echo "==> Node: $(node --version)"

if [ ! -x ".venv/bin/python" ]; then
  echo "==> Creo il virtualenv .venv"
  "$PYTHON_BIN" -m venv .venv
fi

REQUIREMENTS="backend/requirements.lock"
if [ ! -f "$REQUIREMENTS" ]; then
  REQUIREMENTS="backend/requirements.txt"
fi
if [ ! -f "$REQUIREMENTS" ]; then
  echo "ERRORE: $REQUIREMENTS non trovato." >&2
  exit 1
fi

echo "==> Installo le dipendenze Python da $REQUIREMENTS"
.venv/bin/python -m pip install --upgrade pip
if [ "$REQUIREMENTS" = "backend/requirements.lock" ]; then
  .venv/bin/python -m pip install --require-hashes -r "$REQUIREMENTS"
else
  .venv/bin/python -m pip install -r "$REQUIREMENTS"
fi

echo "==> Compilo il frontend"
if [ -f frontend/package-lock.json ]; then
  (cd frontend && npm ci)
else
  (cd frontend && npm install)
fi
(cd frontend && npm run build)

if [ -f programs/expense-tracker/package.json ] && [ -f programs/expense-tracker/package-lock.json ]; then
  echo "==> Compilo Expense Tracker"
  (cd programs/expense-tracker && npm ci && npm run build)
fi

echo "==> Installazione completata."
echo "    Dati e configurazione: backend/config.json, backend/app_data.db, backend/media/"
echo "    Avvio manuale: .venv/bin/python backend/run_server.py --host 127.0.0.1 --port 8000"

if [ "$NO_START" -eq 1 ]; then
  exit 0
fi

if [ -n "${OMNILOCAL_API_TOKEN:-}" ]; then
  echo "    OMNILOCAL_API_TOKEN impostato: il server ascoltera' su 127.0.0.1 e richiedera' il token."
fi
echo "==> Avvio server su http://127.0.0.1:8000 (Ctrl+C per fermarlo)"
exec .venv/bin/python backend/run_server.py --host 127.0.0.1 --port "${PORT:-8000}"
