# OmniLocal AI — immagine server API (multi-stage).
# Nota: i worker ML pesanti GPU/Windows e il desktop PC Agent restano sull'host;
# il container espone API, SPA principale e app web interne compilate.
# Build full: docker build -t omnilocal-ai .
# Build slim (senza bundle Spese): docker build --build-arg OMNILOCAL_PROFILE=slim -t omnilocal-ai:slim .
# Run: docker run -p 8000:8000 -e OMNILOCAL_API_TOKEN=... -v omnilocal-data:/data -v omnilocal-models:/models omnilocal-ai

FROM node:24-slim AS web-builder
ARG OMNILOCAL_PROFILE=full
WORKDIR /build

COPY frontend/package.json frontend/package-lock.json frontend/
RUN cd frontend && npm ci --no-audit --no-fund
COPY frontend/ frontend/
RUN cd frontend && npm run build

COPY programs/expense-tracker/package.json programs/expense-tracker/package-lock.json programs/expense-tracker/
COPY programs/expense-tracker/ programs/expense-tracker/
RUN mkdir -p /out/expense-tracker \
    && if [ "$OMNILOCAL_PROFILE" = "full" ]; then \
         cd programs/expense-tracker && npm ci --no-audit --no-fund && npm run build && cp -r dist /out/expense-tracker/dist; \
       fi

FROM python:3.12-slim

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

COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend backend
COPY --from=web-builder /build/frontend/dist frontend/dist
COPY --from=web-builder /out/expense-tracker programs/expense-tracker
COPY programs/expense-tracker/package.json programs/expense-tracker/package.json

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
