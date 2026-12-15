"""
OmniLocal AI — composition root.

Le rotte REST/SSE/WebSocket sono organizzate in `backend/routers/*` (per dominio
funzionale); helper condivisi (token API, sandbox workspace, bootstrap llama)
vivono in `backend/server_core.py`. Questo file resta responsible solo di:
app FastAPI, middleware (auth + worker mode), CORS, lifespan e static SPA.
"""
import asyncio
import hmac
import logging
import os
import time
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from database import get_settings, init_db
from llama_manager import llama_manager  # noqa: F401 (richiesto dal bootstrap/health)
import memory_manager
import projects_manager
from media_tickets import verify_media_ticket
from mesh_relay import mesh_worker
from qwen_omni_engine import is_model_downloaded as is_omni_model_downloaded
from qwen_omni_engine import qwen_omni_manager
from server_core import ensure_llama_server, get_configured_api_token
from worker_security import is_route_allowed_in_worker_mode, is_worker_role

from routers import agent, agents, backup, chat, integrations, media, mesh, models, openai_gateway, projects, system, voice

logger = logging.getLogger("omnilocal")


# --- Lifespan (startup/shutdown moderno, al posto dei deprecated on_event) ----
@asynccontextmanager
async def lifespan(_app: FastAPI):
    _agent_sched_task = None
    relay_env = os.environ.get("OMNILOCAL_RELAY_URL", "").strip()
    if relay_env:
        logger.info(f"Connessione automatica Mesh Worker al Relay {relay_env}...")
        mesh_worker.start(relay_env)
    if is_worker_role():
        logger.info(f"OmniLocal avviato in modalita WORKER isolata (mode={mesh_worker.worker_mode}).")
        if mesh_worker.worker_mode != "media":
            asyncio.create_task(asyncio.to_thread(ensure_llama_server))
    else:
        if not get_configured_api_token():
            logger.warning(
                "Nessun OMNILOCAL_API_TOKEN impostato: le API sono aperte a chi raggiunge la porta. "
                "Imposta un token (env o 'api_token' in config.json) se il server è esposto su LAN/Tailscale."
            )

        logger.info("Avvio automatico OmniLocal AI: inizializzazione modello flagship su GPU...")
        # Pre-riscalda cache Tailscale prima di avviare worker ML pesanti
        try:
            projects_manager.detect_tailscale_ip()
            projects_manager.detect_tailscale_dns()
        except Exception:
            pass
        # Avvia memoria semantica/progetti; NESSUN modello caricato su GPU all'avvio se autoload_on_startup != 'on'
        startup_cfg = get_settings()
        autoload = (startup_cfg.get("autoload_on_startup") or "off").strip().lower() == "on"
        active_provider = (startup_cfg.get("llm_provider") or "local").strip().lower()
        if autoload and active_provider == "local":
            if startup_cfg.get("voice_engine") == "qwen_omni":
                chosen_omni = (startup_cfg.get("omni_model") or "Qwen/Qwen2.5-Omni-3B").strip()
                if is_omni_model_downloaded(chosen_omni):
                    logger.info(f"Avvio automatico Qwen-Omni ({chosen_omni}) su GPU...")
                    asyncio.create_task(asyncio.to_thread(qwen_omni_manager.start_warmup, chosen_omni, llama_manager))
                else:
                    asyncio.create_task(asyncio.to_thread(ensure_llama_server))
            else:
                asyncio.create_task(asyncio.to_thread(ensure_llama_server))
        else:
            # Voce OFF di default: la GPU resta dedicata a Strata. Il modello vocale Omni si
            # carica solo su richiesta (UI/modalità live), con attesa ~2-3 min la prima volta.
            logger.info(f"Avvio leggero GPU a riposo (autoload_on_startup={autoload}, llm_provider={active_provider}).")
        memory_manager.startup_memory_services()
        # Fase 6: loop scheduler per agenti personalizzati (giornalieri/settimanali)
        import agent_scheduler
        _agent_sched_task = asyncio.create_task(agent_scheduler.scheduler_loop(interval_s=60))
    try:
        yield
    finally:
        # Shutdown pulito: disconnetti il worker mesh se attivo
        try:
            mesh_worker.stop()
        except Exception:
            pass
        try:
            if _agent_sched_task is not None:
                _agent_sched_task.cancel()
        except Exception:
            pass


app = FastAPI(title="OmniLocal AI Server", version="2.0.0", lifespan=lifespan)

# --- CORS ---------------------------------------------------------------------
# Default: wildcard. Il frontend web è same-origin, ma l'app nativa Capacitor
# carica la bundle da un'origine locale del dispositivo (http://localhost, ecc.)
# e con allowlist strette le sue fetch verso il server fallivano il preflight
# ("server non raggiungibile" a dispetto di Test connessione riuscito). Con
# token API obbligatorio su LAN/Tailscale il rischio è accettato: un sito
# esterno non può leggere le rotte protette (senza token riceve 401) e quelle
# pubbliche (/api/status, download APK) sono già aperte per progetto.
# Override più restrittivo: OMNILOCAL_CORS_ORIGINS="http://localhost:5173,..."
_cors_origins = [o.strip() for o in os.environ.get("OMNILOCAL_CORS_ORIGINS", "").split(",") if o.strip()] or ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_origin_regex=r"^(chrome-extension|moz-extension)://[A-Za-z0-9.:-]+$",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Middleware auth + worker mode -------------------------------------------
@app.middleware("http")
async def api_token_auth_middleware(request: Request, call_next):
    """Protegge le rotte /api/* (token auth + blocco privacy in modalita OMNILOCAL_ROLE=worker)."""
    path = request.url.path
    if not is_route_allowed_in_worker_mode(path):
        return JSONResponse(status_code=403, content={"detail": "Endpoint disabilitato in modalita worker isolata (OMNILOCAL_ROLE=worker)."})
    token = get_configured_api_token()
    if token and path.startswith("/api/") and path not in ("/api/status", "/api/download-apk", "/api/version", "/api/mesh/status", "/api/local-token", "/api/integrations/google/callback"):
        if request.method == "OPTIONS":
            return await call_next(request)
        auth_header = request.headers.get("Authorization", "")
        bearer = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
        provided = bearer or request.headers.get("X-OmniLocal-Token", "").strip()
        if not provided and path.startswith("/api/media/file/"):
            # Spec Fase 1.4: i tag <img>/<a> non possono inviare header; si accetta
            # un ticket HMAC breve (?ticket=...) oppure, per compatibilita, il
            # token API come query parameter (?token=...).
            ticket = request.query_params.get("ticket", "").strip()
            if ticket:
                file_name = path.rsplit("/", 1)[-1]
                if verify_media_ticket(ticket, file_name):
                    return await call_next(request)
            provided = request.query_params.get("token", "").strip()
        if not provided or not hmac.compare_digest(provided, token):
            return JSONResponse(status_code=401, content={"detail": "Autenticazione richiesta: token API mancante o non valido."})
    return await call_next(request)


# --- Diagnostica richieste (ring buffer) ---------------------------------------
# Ultimi 1000 hit (metodo, path, stato, origine, client, UA) per debugging da
# remoto senza log di stdout: GET /api/diag/requests (protetto dal token).
# Registrato come middleware DOPO quello di auth (Starlette: l'ultimo aggiunto
# e' il piu' esterno) cosi' cattura anche i 401/403.
_REQ_DIAG: "deque[dict]" = deque(maxlen=1000)


@app.middleware("http")
async def request_diag_middleware(request: Request, call_next):
    response = await call_next(request)
    try:
        _REQ_DIAG.appendleft(
            {
                "t": round(time.time(), 1),
                "m": request.method,
                "p": request.url.path[:90],
                "s": response.status_code,
                "o": (request.headers.get("origin") or "-")[:40],
                "r": (request.headers.get("referer") or "-")[:60],
                "n": response.headers.get("content-length") or "-",
                "c": request.client.host if request.client else "-",
                "ua": (request.headers.get("user-agent") or "-")[:120],
            }
        )
    except Exception:
        pass
    return response


@app.get("/api/diag/requests")
async def diag_requests():
    return {"requests": list(_REQ_DIAG)}


if not is_worker_role():
    init_db()


# --- Router (per dominio) -------------------------------------------------------
app.include_router(system.router)
app.include_router(models.router)
app.include_router(chat.router)
app.include_router(media.router)
app.include_router(projects.router)
app.include_router(voice.router)
app.include_router(agent.router)
app.include_router(mesh.router)
app.include_router(backup.router)
app.include_router(openai_gateway.router)
app.include_router(agents.router)
app.include_router(integrations.router)


# --- Frontend statico (SPA) ------------------------------------------------------
FRONTEND_DIST = Path(__file__).parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")

    @app.get("/")
    async def serve_root():
        return FileResponse(
            str(FRONTEND_DIST / "index.html"),
            headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
        )

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        clean = full_path.lstrip("/")
        if clean.startswith("api/") or clean == "api":
            raise HTTPException(status_code=404, detail="Endpoint API non trovato.")
        dist_root = FRONTEND_DIST.resolve()
        file_path = (FRONTEND_DIST / clean).resolve()
        try:
            file_path.relative_to(dist_root)
            if file_path.is_file():
                return FileResponse(str(file_path))
        except ValueError:
            pass
        return FileResponse(
            str(FRONTEND_DIST / "index.html"),
            headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
        )