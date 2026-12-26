# OmniLocal AI — immagine server API Core (multi-stage con lockfile).
# Nota: i worker ML pesanti GPU/Windows e i moduli privati `omnilocal_pro/`
# restano separati; il container espone API Core (chat, modelli, voce) e SPA.
# Build: docker build -t omnilocal-ai .
# Run: docker run -p 8000:8000 -e OMNILOCAL_API_TOKEN=... -v omnilocal-data:/data -v omnilocal-models:/models omnilocal-ai

FROM node:24-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS web-builder
WORKDIR /build

COPY frontend/package.json frontend/package-lock.json frontend/
RUN cd frontend && npm ci --no-audit --no-fund
COPY frontend/ frontend/
RUN cd frontend && npm run build

FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14

ARG OMNILOCAL_UID=1000
ARG OMNILOCAL_GID=1000

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OMNILOCAL_DATA_DIR=/data \
    MODELS_DIR=/models \
    HOME=/home/omnilocal

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/requirements.lock backend/requirements.lock
RUN pip install --no-cache-dir --require-hashes -r backend/requirements.lock

COPY backend backend
COPY --from=web-builder /build/frontend/dist frontend/dist

# /data: config.json, app_data.db, media generati
# /models: modelli scaricabili e indici esterni (separati dal DB/config)
# UID/GID configurabili in build (--build-arg OMNILOCAL_UID=... OMNILOCAL_GID=...).
RUN mkdir -p /data/media /models /home/omnilocal \
    && chown -R "${OMNILOCAL_UID}:${OMNILOCAL_GID}" /app /data /models /home/omnilocal

VOLUME ["/data", "/models"]
USER ${OMNILOCAL_UID}:${OMNILOCAL_GID}

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/api/status || exit 1

WORKDIR /app/backend
CMD ["python", "run_server.py", "--host", "0.0.0.0", "--port", "8000"]
