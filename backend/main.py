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
from fastapi.openapi.utils import get_openapi
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import database
from database import get_settings, init_db
from llama_manager import llama_manager  # noqa: F401 (richiesto dal bootstrap/health)
from version import PRODUCT_VERSION
import net_utils
import pro_bridge
from media_tickets import verify_media_ticket
from qwen_omni_engine import is_model_downloaded as is_omni_model_downloaded
from qwen_omni_engine import qwen_omni_manager
from server_core import ensure_llama_server, get_configured_api_token
from worker_security import is_route_allowed_in_worker_mode, is_worker_role

# Carica i moduli privati Pro (se presenti in `omnilocal_pro/` e non disabilitati)
pro_bridge.install_pro_aliases()

memory_manager = pro_bridge.optional_import("memory_manager")
_mesh_relay_mod = pro_bridge.optional_import("mesh_relay")
mesh_worker = getattr(_mesh_relay_mod, "mesh_worker", None)

from routers import backup, chat, models, notifications, openai_gateway, system, voice
from features.briefing.router import router as briefing_router
from features.calendar.router import router as calendar_router
from features.journal.router import router as journal_router
from features.profile.router import router as profile_router
from features.stats.router import router as stats_router
from features.wardrobe.router import router as wardrobe_router
from hybrid_engine.router import router as hybrid_router

_PRO_ROUTERS = [
    ("routers.media", "router", "Media"),
    ("routers.projects", "router", "Progetti"),
    ("routers.agent", "router", "Loop agente"),
    ("routers.mesh", "router", "Mesh"),
    ("routers.agents", "router", "Agenti"),
    ("routers.messaging", "router", "Messaging"),
    ("routers.extensions", "router", "Estensioni"),
    ("routers.integrations", "router", "Integrazioni"),
    ("features.pantry.router", "router", "Personal OS"),
    ("features.programs.router", "router", "Personal OS"),
    ("features.finance.router", "router", "Personal OS"),
    ("features.apps.router", "router", "App"),
    ("features.training.router", "router", "Formazione"),
    ("routers.device_bridge", "router", "Device Bridge"),
    ("routers.teams", "router", "Teams"),
    ("routers.worldfin", "router", "WorldFin"),
    ("routers.vinted", "router", "Vinted Radar"),
    ("features.cad.router", "router", "CAD & Elettronica"),
]

logger = logging.getLogger("omnilocal")

APP_DESCRIPTION = (
    "API REST, SSE e WebSocket di OmniLocal AI Server. "
    "La documentazione utente (autenticazione, esempi curl/PowerShell, gateway OpenAI, "
    "limiti ed errori) è in docs/API.md. "
    "Le rotte /api/* e /v1/* richiedono il token OmniLocal quando configurato."
)

# Rotte esenti dal token API nel middleware di main.py (oltre a /docs, /redoc e /openapi.json).
PUBLIC_API_PATHS = {
    "/api/status",
    "/api/download-apk",
    "/api/version",
    "/api/mesh/status",
    "/api/local-token",
    "/api/integrations/google/callback",
}

OPENAPI_TAGS = [
    {"name": "Sistema", "description": "Stato, configurazione, impostazioni, provider e aggiornamenti."},
    {"name": "Modelli", "description": "Scoperta, download e caricamento di modelli LLM e immagine."},
    {"name": "Chat", "description": "Conversazioni, memoria, streaming SSE e chat di progetto."},
    {"name": "Media", "description": "Generazione immagini, galleria, LoRA e ticket per file multimediali."},
    {"name": "Voce", "description": "Sintesi vocale, clonazione, STT e WebSocket voce live."},
    {"name": "Progetti", "description": "Workspace di progetto, file e chat associata."},
    {"name": "Agenti", "description": "Agenti di dominio, run, notifiche e interazioni."},
    {"name": "Loop agente", "description": "Loop agente, task, controllo computer e approvazioni."},
    {"name": "Estensioni", "description": "Plugin, skill, regole, hook ed estensione browser."},
    {"name": "Integrazioni", "description": "Email, Google, health, MCP e import/export."},
    {"name": "Mesh", "description": "Worker, relay e peer della rete mesh."},
    {"name": "Backup", "description": "Export e ripristino di dati e configurazione."},
    {"name": "Personal OS", "description": "Pantry, Finance, Expense Tracker e programmi pianificati."},
    {"name": "Formazione", "description": "Esempi, dataset e run di training/adattamento."},
    {"name": "CAD & Elettronica", "description": "Progettazione 3D parametrica (STEP/STL), PCB KiCad e calcoli/simulazioni SPICE (Pro)."},
    {"name": "App", "description": "App Factory e stato sincronizzato delle micro-app."},
    {"name": "OpenAI Gateway", "description": "Endpoint OpenAI-compatibili: modelli, chat e immagini."},
    {"name": "Diagnostica", "description": "Diagnostica richieste del server."},
    {"name": "profile", "description": "Adaptive user profile, multi-role identity & polymorphic UI manifest."},
    {"name": "hybrid", "description": "Hybrid Decision Engine: deterministic pipelines, insights & explainability."},
    {"name": "calendar", "description": "Local agenda, RFC-5545 .ics sync, occasions & gift-memory linker."},
    {"name": "wardrobe", "description": "Smart Wardrobe inventory, photo tagging drafts & outfit matcher."},
    {"name": "journal", "description": "Daily Journal & non-GPS indirect signal snapshots."},
    {"name": "briefing", "description": "Morning Voice & Text Briefing, wake-check & local TTS playback."},
]


def _apply_openapi_security(schema: dict) -> None:
    """Dichiara gli schemi di sicurezza e le rotte protette senza toccare l'auth runtime."""
    components = schema.setdefault("components", {})
    schemes = components.setdefault("securitySchemes", {})
    schemes.update({
        "BearerAuth": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "token API OmniLocal",
            "description": "Token OmniLocal inviato come `Authorization: Bearer <token>`.",
        },
        "OmniLocalToken": {
            "type": "apiKey",
            "in": "header",
            "name": "X-OmniLocal-Token",
            "description": "Token OmniLocal inviato nell'header `X-OmniLocal-Token`.",
        },
        "MediaTicket": {
            "type": "apiKey",
            "in": "query",
            "name": "ticket",
            "description": "Ticket HMAC breve per `/api/media/file/{filename}`, alternativo al token.",
        },
    })
    for path, methods in schema.get("paths", {}).items():
        if path in PUBLIC_API_PATHS or not path.startswith(("/api/", "/v1/")):
            continue
        for operation in methods.values():
            if not isinstance(operation, dict):
                continue
            if path.startswith("/api/media/file/"):
                operation["security"] = [
                    {"BearerAuth": []},
                    {"OmniLocalToken": []},
                    {"MediaTicket": []},
                ]
            else:
                operation["security"] = [{"BearerAuth": []}, {"OmniLocalToken": []}]


def custom_openapi() -> dict:
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(
        title=app.title,
        version=app.version,
        openapi_version=app.openapi_version,
        description=app.description,
        routes=app.routes,
        tags=OPENAPI_TAGS,
    )
    _apply_openapi_security(schema)
    app.openapi_schema = schema
    return schema


# --- Lifespan (startup/shutdown moderno, al posto dei deprecated on_event) ----
@asynccontextmanager
async def lifespan(_app: FastAPI):
    _agent_sched_task = None
    relay_env = os.environ.get("OMNILOCAL_RELAY_URL", "").strip()
    if relay_env and mesh_worker is not None:
        logger.info(f"Connessione automatica Mesh Worker al Relay {relay_env}...")
        mesh_worker.start(relay_env)
    if is_worker_role():
        _wmode = getattr(mesh_worker, "worker_mode", "llm") if mesh_worker is not None else "llm"
        logger.info(f"OmniLocal avviato in modalita WORKER isolata (mode={_wmode}).")
        if _wmode != "media":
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
            net_utils.detect_tailscale_ip()
            net_utils.detect_tailscale_dns()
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
        if memory_manager is not None:
            try:
                memory_manager.startup_memory_services()
            except Exception:
                logger.exception("Servizi memoria Pro non avviati")
        # Dashboard: campionamento periodico risorse (CPU/RAM/disco/GPU), retention 30 gg
        try:
            from features.stats import collector as stats_collector
            stats_collector.start_sampler(interval_s=15)
        except Exception:
            logger.exception("Sampler risorse non avviato")
        # Widget desktop "PC Agent" (Pro)
        _widget_mod = pro_bridge.optional_import("pc_agent_widget")
        if _widget_mod is not None:
            try:
                _widget_mod.ensure_widget_running()
            except Exception:
                logger.exception("Widget PC Agent non avviato")
        # Loop scheduler per agenti personalizzati (Pro)
        _sched_mod = pro_bridge.optional_import("agent_scheduler")
        if _sched_mod is not None:
            _agent_sched_task = asyncio.create_task(_sched_mod.scheduler_loop(interval_s=60))
    try:
        yield
    finally:
        # Shutdown pulito: disconnetti il worker mesh se attivo
        try:
            from features.stats import collector as stats_collector
            stats_collector.stop_sampler()
        except Exception:
            pass
        try:
            if mesh_worker is not None:
                mesh_worker.stop()
        except Exception:
            pass
        try:
            if _agent_sched_task is not None:
                _agent_sched_task.cancel()
        except Exception:
            pass


app = FastAPI(
    title="Omniko Server",
    version=PRODUCT_VERSION,
    description=APP_DESCRIPTION,
    openapi_tags=OPENAPI_TAGS,
    lifespan=lifespan,
)
app.openapi = custom_openapi  # type: ignore[method-assign]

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
    if token and path.startswith("/api/") and path not in PUBLIC_API_PATHS:
        if request.method == "OPTIONS":
            return await call_next(request)
        # Team Hub (Model B1): remote teammates joining via cryptographic invite code
        # or holding a team-scoped HMAC token (`X-Omniko-Team-Token`) may ONLY access
        # `/api/teams*` for their invited team — never the host's private PC/chat/health APIs.
        if path == "/api/teams/join" and request.method == "POST":
            return await call_next(request)
        if path == "/api/teams" or path.startswith("/api/teams/"):
            team_tok = request.headers.get("X-Omniko-Team-Token", "").strip()
            if team_tok:
                _tm = pro_bridge.optional_import("teams_manager")
                claims = _tm.verify_team_hub_token(team_tok) if _tm is not None else None
                if claims is not None:
                    request.state.team_hub_claims = claims
                    return await call_next(request)
                return JSONResponse(status_code=401, content={"detail": "Invalid or expired Team Hub token."})
        auth_header = request.headers.get("Authorization", "")
        bearer = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
        provided = bearer or request.headers.get("X-OmniLocal-Token", "").strip()
        if not provided and (
            path.startswith("/api/media/file/")
            or path.startswith("/api/workspace/raw/")
            or (path.startswith("/api/cad/projects/") and "/file/" in path)
            or path == "/api/cad/fusion/package.zip"
        ):
            # Spec Fase 1.4: i tag <img>/<iframe>/<a> non possono inviare header; si accetta
            # un ticket HMAC breve (?ticket=...) su media oppure il token API (?token=...).
            if path.startswith("/api/media/file/"):
                ticket = request.query_params.get("ticket", "").strip()
                if ticket:
                    file_name = path.rsplit("/", 1)[-1]
                    if verify_media_ticket(ticket, file_name):
                        return await call_next(request)
            provided = request.query_params.get("token", "").strip()
        if not provided or not hmac.compare_digest(provided, token):
            return JSONResponse(status_code=401, content={"detail": "Autenticazione richiesta: token API mancante o non valido."})
    if database.is_maintenance_mode() and path.startswith("/api/") and path not in ("/api/status", "/api/backup/restore") and request.method != "OPTIONS":
        return JSONResponse(
            status_code=503,
            content={
                "detail": "Servizio in manutenzione: ripristino database in corso. Riprova tra poco.",
                "maintenance": database.get_maintenance_status(),
            },
        )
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


@app.get("/api/diag/requests", tags=["Diagnostica"])
async def diag_requests():
    return {"requests": list(_REQ_DIAG)}


if not is_worker_role():
    init_db()


# --- Router Core (Open-Source AGPL-3.0) ---------------------------------------
app.include_router(system.router, tags=["Sistema"])
app.include_router(models.router, tags=["Modelli"])
app.include_router(chat.router, tags=["Chat"])
app.include_router(voice.router, tags=["Voce"])
app.include_router(backup.router, tags=["Backup"])
app.include_router(openai_gateway.router, tags=["OpenAI Gateway"])
app.include_router(notifications.router, tags=["Sistema"])
app.include_router(stats_router, tags=["Sistema"])
app.include_router(profile_router)
app.include_router(hybrid_router)
app.include_router(calendar_router)
app.include_router(wardrobe_router)
app.include_router(journal_router)
app.include_router(briefing_router)

# --- Router Pro opzionali (caricati automaticamente da `omnilocal_pro/`) ------
for _mod_name, _attr, _tag in _PRO_ROUTERS:
    _mod = pro_bridge.optional_import(_mod_name)
    if _mod is not None and hasattr(_mod, _attr):
        app.include_router(getattr(_mod, _attr), tags=[_tag])


# --- Frontend statico (SPA) ------------------------------------------------------
FRONTEND_DIST = Path(__file__).parent.parent / "frontend" / "dist"

# App web interne (Pro): serve programs/<slug>/dist senza mount statici hardcoded.
from fastapi.responses import Response as FastApiResponse
_apps_factory_mod = pro_bridge.optional_import("features.apps.factory")
_gesture_shim_mod = pro_bridge.optional_import("gesture_shim")


def _serve_internal_app_file(file_path: Path, *, is_factory: bool = False):
    ext = file_path.suffix.lower()
    if ext in (".html", ".htm") and _gesture_shim_mod is not None:
        try:
            html_txt = file_path.read_text(encoding="utf-8", errors="replace")
            return FastApiResponse(
                content=_gesture_shim_mod.inject_gesture_shim(html_txt),
                media_type="text/html; charset=utf-8",
                headers=_internal_app_headers(ext, is_factory=is_factory),
            )
        except Exception:
            pass
    return FileResponse(str(file_path), headers=_internal_app_headers(ext, is_factory=is_factory))


# CSP per app first-party bundled (es. expense-tracker) che usano same-origin /api/apps/*.
INTERNAL_APP_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "frame-src 'none'; "
    "form-action 'none'; "
    "base-uri 'none'; "
    "object-src 'none'"
)

# CSP forte per app generate da App Factory: origine opaca + connect-src 'none'
# (tutta la persistenza passa esclusivamente dal bridge postMessage parent-scoped).
FACTORY_SANDBOX_APP_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "connect-src 'none'; "
    "frame-src 'none'; "
    "form-action 'none'; "
    "base-uri 'none'; "
    "object-src 'none'; "
    "frame-ancestors 'self'"
)

FACTORY_SANDBOX_HTML_CSP = (
    "sandbox allow-scripts allow-forms allow-downloads; " + FACTORY_SANDBOX_APP_CSP
)


def _internal_app_headers(ext: str = "", *, is_factory: bool = False) -> dict[str, str]:
    low = ext.lower()
    if is_factory:
        csp = FACTORY_SANDBOX_HTML_CSP if low in (".html", ".htm") else FACTORY_SANDBOX_APP_CSP
        headers = {
            "Content-Security-Policy": csp,
            "X-Omniko-App-Isolation": "opaque-sandbox-bridge",
        }
    else:
        headers = {"Content-Security-Policy": INTERNAL_APP_CSP}
    if low in (".html", ".json", ".js", ".css", ".mjs"):
        headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return headers


@app.get("/apps/{slug}", include_in_schema=False)
@app.get("/apps/{slug}/{subpath:path}", include_in_schema=False)
async def serve_internal_app(slug: str, subpath: str = ""):
    if _apps_factory_mod is None:
        raise HTTPException(status_code=404, detail="App interne disponibili solo in Omniko Pro.")
    root = _apps_factory_mod.app_root_for(slug)
    if not root:
        raise HTTPException(status_code=404, detail="App non trovata.")
    is_factory = bool(getattr(_apps_factory_mod, "is_factory_generated", lambda _s: False)(slug))
    clean = (subpath or "").lstrip("/")
    if is_factory and clean.lower() == "omnilocal.js" and hasattr(_apps_factory_mod, "get_bridge_omnilocal_js"):
        return FastApiResponse(
            content=_apps_factory_mod.get_bridge_omnilocal_js(),
            media_type="application/javascript; charset=utf-8",
            headers=_internal_app_headers(".js", is_factory=True),
        )
    root_resolved = root.resolve()
    if clean:
        target = (root_resolved / clean).resolve()
        try:
            target.relative_to(root_resolved)
        except ValueError:
            raise HTTPException(status_code=404, detail="File non trovato.")
        if target.is_file():
            return _serve_internal_app_file(target, is_factory=is_factory)
        if target.is_dir():
            index = target / "index.html"
            if index.is_file():
                return _serve_internal_app_file(index, is_factory=is_factory)
    index_file = root_resolved / "index.html"
    if index_file.is_file():
        return _serve_internal_app_file(index_file, is_factory=is_factory)
    raise HTTPException(status_code=404, detail="File non trovato.")

if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")

    @app.get("/", include_in_schema=False)
    async def serve_root(request: Request):
        referer = request.headers.get("referer") or ""
        if "/worldfin/" in referer:
            from fastapi.responses import RedirectResponse
            return RedirectResponse(
                url="/worldfin/",
                status_code=302,
                headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
            )
        return FileResponse(
            str(FRONTEND_DIST / "index.html"),
            headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
        )

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        clean = full_path.lstrip("/")
        if clean.startswith("api/") or clean == "api":
            raise HTTPException(status_code=404, detail="Endpoint API non trovato.")
        dist_root = FRONTEND_DIST.resolve()
        file_path = (FRONTEND_DIST / clean).resolve()
        try:
            file_path.relative_to(dist_root)
            if file_path.is_file():
                headers = (
                    {"Cache-Control": "no-store, no-cache, must-revalidate"}
                    if file_path.name in ("sw.js", "index.html", "manifest.json", "manifest.webmanifest")
                    else None
                )
                return FileResponse(str(file_path), headers=headers)
        except ValueError:
            pass
        return FileResponse(
            str(FRONTEND_DIST / "index.html"),
            headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
        )