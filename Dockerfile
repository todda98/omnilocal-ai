# OmniLocal AI — immagine server API (leggera: il backend core non richiede torch/GPU;
# i worker ML pesanti restano sull'host Windows con la GPU dedicata).
# Build:  docker build -t omnilocal-ai .
# Run:    docker run -p 8000:8000 -v omnilocal-data:/data omnilocal-ai
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OMNILOCAL_DATA_DIR=/data

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Livello dependencies: riutilizzato finché requirements.txt non cambia
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

# Codice backend + SPA già compilata (eseguire `npm run build` in frontend/ prima)
COPY backend backend
COPY frontend/dist frontend/dist

# Dati persistenti: config.json (con token API auto-generato al primo avvio)
# e app_data.db vivono nel volume /data grazie a OMNILOCAL_DATA_DIR.
VOLUME /data

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/api/status || exit 1

WORKDIR /app/backend
CMD ["python", "run_server.py", "--host", "0.0.0.0", "--port", "8000"]