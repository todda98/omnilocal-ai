import asyncio
import base64
import hmac
import json
import logging
import mimetypes
import os
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any

from pydantic import BaseModel, Field

logger = logging.getLogger("unsloth_phone")

import httpx
from fastapi import FastAPI, HTTPException, Request, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel as _UnusedBaseModelAlias  # mantenuto retrocompatibile

from database import (
    init_db,
    list_conversations,
    get_conversation,
    create_conversation,
    update_conversation_title,
    update_conversation_project,
    touch_conversation,
    delete_conversation,
    get_messages,
    add_message,
    get_settings,
    save_settings,
    list_memories,
    add_or_update_memory,
    delete_memory,
    clear_memories,
    list_recent_conversation_summaries,
)
from search import search_web, should_search_web, clean_search_query, build_contextual_search_query
import pc_agent
import memory_manager
import voice_engine
from qwen_omni_engine import qwen_omni_manager, is_model_downloaded as is_omni_model_downloaded
import llm_providers
import supervisor_loop
import time
from media_engine import (
    AVAILABLE_IMAGE_MODELS,
    get_models_with_cache_status,
    list_available_loras,
    register_custom_image_model,
    start_image_generation,
    get_job_status,
    cancel_media_job,
    get_gallery_list,
    remove_gallery_item,
    evict_media_for_chat,
    MEDIA_DIR
)
from model_hub import search_hf_models
from config import load_config, save_config, scan_discovered_models, get_python_executable
from llama_bootstrap import (
    get_llama_engine_status,
    install_llama_server,
    get_gguf_catalog_with_status,
    get_gguf_download_status,
    download_gguf_model,
)
from media_bootstrap import get_media_engine_status, install_media_engine
from prompt_enhancer import ENHANCER_SYSTEM_PROMPT, strip_reasoning
import projects_manager
from worker_security import get_node_role, is_route_allowed_in_worker_mode, is_worker_role
from mesh_relay import dispatch_mesh_job_e2ee, mesh_hub, mesh_worker

app_cfg = load_config()
LLAMA_SERVER_URL = app_cfg.get("llama_server_url", os.environ.get("LLAMA_SERVER_URL", "http://127.0.0.1:8080"))

app = FastAPI(title="OmniLocal AI Server", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _get_configured_api_token() -> str:
    env_tok = os.environ.get("OMNILOCAL_API_TOKEN", "").strip()
    if env_tok:
        return env_tok
    return str(load_config().get("api_token") or "").strip()


@app.middleware("http")
async def api_token_auth_middleware(request: Request, call_next):
    """Protegge le rotte /api/* (token auth + blocco privacy in modalita OMNILOCAL_ROLE=worker)."""
    path = request.url.path
    if not is_route_allowed_in_worker_mode(path):
        return JSONResponse(status_code=403, content={"detail": "Endpoint disabilitato in modalita worker isolata (OMNILOCAL_ROLE=worker)."})
    token = _get_configured_api_token()
    if token and path.startswith("/api/") and path not in ("/api/status", "/api/download-apk", "/api/mesh/status"):
        if request.method == "OPTIONS":
            return await call_next(request)
        auth_header = request.headers.get("Authorization", "")
        bearer = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
        provided = bearer or request.headers.get("X-OmniLocal-Token", "").strip()
        if not provided or not hmac.compare_digest(provided, token):
            return JSONResponse(status_code=401, content={"detail": "Autenticazione richiesta: token API mancante o non valido."})
    return await call_next(request)

if not is_worker_role():
    init_db()

from llama_manager import llama_manager

class LoadModelRequest(BaseModel):
    model_id: str
    model_path: Optional[str] = None
    ctx_size: Optional[int] = None

def ensure_llama_server() -> bool:
    """Verifica se il modello LLM è attivo su GPU; se necessario avvia il modello flagship."""
    from media_engine import current_job
    if current_job.get("status") in ["swapping_vram", "downloading", "loading_model", "generating"]:
        return False

    if llama_manager.check_health():
        return True

    qwen_omni_manager.unload_if_active()
    evict_media_for_chat()
    if llama_manager.status != "loading":
        configured_ctx = int(get_settings().get("context_window", 51200) or 51200)
        started = llama_manager.start_model(ctx_size=configured_ctx)
        if not started:
            return False

    # Attendi che il server sia pronto (interrompi subito se va in error/stopped)
    for _ in range(240):
        time.sleep(1.0)
        if llama_manager.check_health():
            return True
        if llama_manager.status in ("error", "stopped"):
            return False
    return False

@app.on_event("startup")
async def startup_event():
    relay_env = os.environ.get("OMNILOCAL_RELAY_URL", "").strip()
    if relay_env:
        logger.info(f"Connessione automatica Mesh Worker al Relay {relay_env}...")
        mesh_worker.start(relay_env)
    if is_worker_role():
        logger.info(f"OmniLocal avviato in modalita WORKER isolata (mode={mesh_worker.worker_mode}).")
        if mesh_worker.worker_mode != "media":
            asyncio.create_task(asyncio.to_thread(ensure_llama_server))
        return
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
                logger.info(f"Avvio automatico Qwen-Omni ({chosen_omni}) su GPU V100...")
                asyncio.create_task(asyncio.to_thread(qwen_omni_manager.start_warmup, chosen_omni, llama_manager))
            else:
                asyncio.create_task(asyncio.to_thread(ensure_llama_server))
        else:
            asyncio.create_task(asyncio.to_thread(ensure_llama_server))
    else:
        logger.info(f"Avvio leggero GPU a riposo (autoload_on_startup={autoload}, llm_provider={active_provider}).")
    memory_manager.startup_memory_services()

@app.get("/api/models/active")
async def api_get_active_model():
    return llama_manager.get_status()

@app.get("/api/system/gpu")
async def api_get_gpu_telemetry():
    return llama_manager.get_gpu_telemetry()

@app.post("/api/models/load")
async def api_load_model(req: LoadModelRequest):
    """Carica o commuta dinamicamente un modello nella VRAM della GPU."""
    save_settings({"llm_provider": "local"})
    qwen_omni_manager.unload_if_active()
    evict_media_for_chat()
    
    target_path = None
    target_mmproj = None
    
    if req.model_path and os.path.isfile(req.model_path):
        target_path = req.model_path
    else:
        # Cerca tra i modelli scoperti sul disco
        scanned = scan_discovered_models()
        req_lower = req.model_id.lower()
        for m in scanned.get("llm_models", []):
            p_lower = m["path"].lower()
            n_lower = m["name"].lower()
            if req.model_id == m["path"] or req.model_id == m["name"] or req_lower in p_lower or req_lower in n_lower:
                target_path = m["path"]
                break
        
        if not target_path:
            target_path, target_mmproj = llama_manager.find_flagship_model()

    if not target_path or not os.path.isfile(target_path):
        raise HTTPException(status_code=404, detail=f"File del modello {req.model_id} non trovato sul filesystem.")

    # Se è un modello Qwen e non abbiamo un mmproj esplicito, cerchiamo se c'è un mmproj abbinato
    if not target_mmproj and "qwen" in target_path.lower():
        _, target_mmproj = llama_manager.find_flagship_model()

    success = llama_manager.start_model(
        model_path=target_path,
        mmproj_path=target_mmproj,
        ctx_size=req.ctx_size,
        n_gpu_layers=99
    )

    if not success:
        raise HTTPException(status_code=500, detail=llama_manager.status_message)

    return {
        "success": True,
        "status": llama_manager.status,
        "message": llama_manager.status_message,
        "model_name": Path(target_path).stem,
        "model_path": target_path
    }

@app.post("/api/models/unload")
async def api_unload_model():
    llama_manager.stop_model()
    qwen_omni_manager.unload_if_active()
    try:
        from qwen3_tts_engine import qwen3_tts_manager
        qwen3_tts_manager.unload()
    except Exception:
        pass
    return {"success": True, "message": "Tutti i modelli OmniLocal scaricati dalla VRAM della GPU"}


class CreateConvRequest(BaseModel):
    title: Optional[str] = "Nuova Chat"
    model: Optional[str] = "Qwen3.8-27B-ABLITERATED-GGUF"

class UpdateConvRequest(BaseModel):
    title: str

class SettingsUpdateRequest(BaseModel):
    temperature: float = 0.7
    max_tokens: int = 4096
    context_window: int = 51200
    reasoning_effort: str = "medium" # "off", "low", "medium", "high"
    web_search: str = "off"          # "on", "off"
    agent_mode: str = "on"           # "on", "off"
    agent_access_level: str = "full"     # "full", "standard"
    memory_enabled: str = "on"       # "on", "off"
    tts_voice: str = "edge:it-IT-IsabellaNeural"
    voice_language: str = "it"
    voice_engine: str = "pipeline"   # "pipeline" | "qwen_omni"
    omni_model: str = "Qwen/Qwen2.5-Omni-3B"
    omni_speaker: str = "edge:it-IT-IsabellaNeural"
    autoload_on_startup: str = "off" # "off" | "on"
    llm_provider: str = "local"      # "local" | "strata" | "api"
    api_provider_preset: str = "openrouter"
    api_base_url: str = "https://openrouter.ai/api/v1"
    api_key: Optional[str] = None
    api_model: str = ""
    strata_url: str = ""
    strata_api_key: Optional[str] = None
    strata_model: str = ""
    restriction_level: str = "uncensored" # "uncensored", "helpful", "coder"
    default_chat_model: Optional[str] = "Qwen3.8-27B-ABLITERATED-GGUF"
    default_image_model: Optional[str] = "unsloth/Qwen-Image-2.1"
    default_device_target: Optional[str] = "server"
    loop_supervisor_mode: str = "openrouter"
    loop_worker_provider: str = "auto"
    loop_max_corrections: int = 2

class ChatAttachment(BaseModel):
    name: str
    kind: str = "file"  # "image" | "text" | "binary"
    mime: Optional[str] = None
    text_content: Optional[str] = None
    data_url: Optional[str] = None


class ChatMessageRequest(BaseModel):
    message: str
    model: Optional[str] = None
    system_prompt: Optional[str] = None
    web_search: Optional[bool] = None
    agent_mode: Optional[bool] = None
    agent_access_level: Optional[str] = None
    reasoning_effort: Optional[str] = None
    voice_mode: bool = False
    language: Optional[str] = None
    attachments: List[ChatAttachment] = Field(default_factory=list)

def get_gpu_status() -> Dict[str, Any]:
    tel = llama_manager.get_gpu_telemetry()
    tot = int(tel.get("vram_total_mb") or 0)
    used = int(tel.get("vram_used_mb") or 0)
    free = int(tel.get("vram_free_mb") or max(0, tot - used))
    return {
        "available": bool(tel.get("cuda_available") or tel.get("backend") in ("rocm", "mps")),
        "name": tel.get("name", "Host System"),
        "memory_total_mb": tot,
        "memory_used_mb": used,
        "memory_free_mb": free,
        "temp_c": int(tel.get("temperature_c") or 0),
        "utilization_pct": int(tel.get("gpu_util_percent") or 0),
        "backend": tel.get("backend", "cpu"),
    }

@app.get("/api/status")
async def get_status():
    gpu = get_gpu_status()
    cfg = get_settings()
    target = llm_providers.resolve_active_llm_target(cfg, llama_manager)
    engine_online = False
    active_model = "Nessuno carico (GPU a riposo)"
    context_size = 0

    if target["is_local_llama"]:
        try:
            async with httpx.AsyncClient(timeout=1.5) as client:
                resp = await client.get(f"{llama_manager.server_url}/v1/models")
                if resp.status_code == 200:
                    data = resp.json()
                    engine_online = True
                    models = data.get("data", [])
                    if models:
                        active_model = models[0].get("id", "LLM")
                        context_size = models[0].get("meta", {}).get("n_ctx", 0)
        except Exception:
            pass
    elif target["provider"] == "strata":
        instances = llm_providers.detect_strata_instances()
        if instances or target["configured"]:
            probe = await llm_providers.probe_provider_models(
                target["v1_url"],
                target["headers"].get("Authorization", "").replace("Bearer ", ""),
                timeout_s=1.8,
            )
            engine_online = bool(probe.get("online"))
            if engine_online:
                m_list = probe.get("models") or []
                chosen_id = target["model_id"] or (m_list[0]["id"] if m_list else "strata")
                active_model = f"Strata · {chosen_id}"
                context_size = (m_list[0].get("context_length") if m_list else 0) or 262144
            else:
                active_model = f"Strata Offline ({target['v1_url']})"
    else:
        engine_online = bool(target.get("online_hint"))
        active_model = target["label"] if target["configured"] else "API non configurata"
        context_size = int(cfg.get("context_window", 51200) or 51200)

    strata_summary = [
        {k: v for k, v in inst.items() if k != "api_key"}
        for inst in llm_providers.detect_strata_instances()
    ]

    return {
        "status": "online",
        "engine_online": engine_online,
        "active_model": active_model,
        "context_size": context_size,
        "llm_provider": target["provider"],
        "provider_label": target["label"],
        "supports_vision": target.get("supports_vision"),
        "autoload_on_startup": cfg.get("autoload_on_startup", "off"),
        "strata_instances": strata_summary,
        "gpu": gpu,
        "server_host": "0.0.0.0",
        "tailscale_ip": projects_manager.detect_tailscale_ip(),
        "tailscale_dns": projects_manager.detect_tailscale_dns(),
        "https_configured": bool(projects_manager.get_https_cert_paths()),
        "lan_ip": projects_manager.detect_lan_ip(),
        "auth_required": bool(_get_configured_api_token()),
        "llama_engine": get_llama_engine_status(),
        "media_engine": get_media_engine_status(),
    }

def _sanitize_settings_for_client(raw: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(raw)
    ak = str(out.get("api_key") or "")
    sk = str(out.get("strata_api_key") or "")
    out["has_api_key"] = str(bool(ak)).lower()
    out["api_key_masked"] = (f"{ak[:4]}...{ak[-4:]}" if len(ak) > 9 else ("••••" if ak else ""))
    out["has_strata_api_key"] = str(bool(sk)).lower()
    out["api_key"] = ""
    out["strata_api_key"] = ""
    return out


@app.get("/api/settings")
def api_get_settings():
    return _sanitize_settings_for_client(get_settings())


@app.post("/api/settings")
async def api_save_settings(req: SettingsUpdateRequest):
    prev = get_settings()
    prev_ctx = int(prev.get("context_window", 51200) or 51200)
    payload = req.dict()
    if payload.get("api_key") in (None, "__KEEP__"):
        payload["api_key"] = prev.get("api_key", "")
    if payload.get("strata_api_key") in (None, "__KEEP__"):
        payload["strata_api_key"] = prev.get("strata_api_key", "")
    save_settings(payload)
    new_ctx = int(req.context_window or 51200)
    if (
        (req.llm_provider or "local") == "local"
        and new_ctx != prev_ctx
        and llama_manager.current_model_info
        and abs(int(llama_manager.current_model_info.get("ctx_size") or 0) - new_ctx) > 256
    ):
        cur_path = llama_manager.current_model_info.get("path")
        cur_mmproj = llama_manager.current_model_info.get("mmproj")
        if cur_path and os.path.isfile(cur_path):
            asyncio.create_task(
                asyncio.to_thread(
                    llama_manager.start_model,
                    cur_path,
                    cur_mmproj,
                    new_ctx,
                    99,
                )
            )
    return {"success": True, "settings": _sanitize_settings_for_client(get_settings())}


class ProviderTestRequest(BaseModel):
    provider: str = "api"
    base_url: Optional[str] = None
    api_key: Optional[str] = None


class ProviderSelectRequest(BaseModel):
    llm_provider: str
    model_id: Optional[str] = None
    api_provider_preset: Optional[str] = None
    api_base_url: Optional[str] = None
    api_key: Optional[str] = None
    strata_url: Optional[str] = None
    strata_api_key: Optional[str] = None
    unload_gpu: bool = False


@app.get("/api/providers/status")
async def api_providers_status():
    cfg = get_settings()
    strata_raw = llm_providers.detect_strata_instances()
    strata_safe = [{k: v for k, v in inst.items() if k != "api_key"} for inst in strata_raw]
    target = llm_providers.resolve_active_llm_target(cfg, llama_manager)
    return {
        "presets": llm_providers.API_PROVIDER_PRESETS,
        "strata_instances": strata_safe,
        "active_provider": target["provider"],
        "active_label": target["label"],
        "autoload_on_startup": cfg.get("autoload_on_startup", "off"),
        "settings": _sanitize_settings_for_client(cfg),
    }


@app.post("/api/providers/test")
async def api_providers_test(req: ProviderTestRequest):
    cfg = get_settings()
    prov = (req.provider or "api").strip().lower()
    if prov == "strata":
        instances = llm_providers.detect_strata_instances()
        inst = instances[0] if instances else None
        url = (req.base_url or cfg.get("strata_url") or (inst["v1_url"] if inst else "http://127.0.0.1:18500/v1")).strip()
        key = (req.api_key if req.api_key not in (None, "", "__KEEP__") else (cfg.get("strata_api_key") or (inst["api_key"] if inst else ""))).strip()
    else:
        url = (req.base_url or cfg.get("api_base_url") or "https://openrouter.ai/api/v1").strip()
        key = (req.api_key if req.api_key not in (None, "", "__KEEP__") else (cfg.get("api_key") or "")).strip()
    return await llm_providers.probe_provider_models(url, key, timeout_s=8.0)


@app.post("/api/providers/select")
async def api_providers_select(req: ProviderSelectRequest):
    prov = (req.llm_provider or "local").strip().lower()
    if prov not in ("local", "strata", "api"):
        raise HTTPException(status_code=400, detail="Provider non valido")

    updates: Dict[str, Any] = {"llm_provider": prov}
    if prov == "api":
        if req.api_provider_preset is not None:
            updates["api_provider_preset"] = req.api_provider_preset
        if req.api_base_url is not None:
            updates["api_base_url"] = req.api_base_url
        if req.api_key is not None and req.api_key != "__KEEP__":
            updates["api_key"] = req.api_key
        if req.model_id:
            updates["api_model"] = req.model_id
    elif prov == "strata":
        if req.strata_url is not None:
            updates["strata_url"] = req.strata_url
        if req.strata_api_key is not None and req.strata_api_key != "__KEEP__":
            updates["strata_api_key"] = req.strata_api_key
        if req.model_id:
            updates["strata_model"] = req.model_id
    elif req.model_id:
        updates["default_chat_model"] = req.model_id

    save_settings(updates)
    if req.unload_gpu or prov in ("strata", "api"):
        llama_manager.stop_model()
        qwen_omni_manager.unload_if_active()
        try:
            from qwen3_tts_engine import qwen3_tts_manager
            qwen3_tts_manager.unload()
        except Exception:
            pass

    target = llm_providers.resolve_active_llm_target(get_settings(), llama_manager)
    return {
        "success": True,
        "active_provider": target["provider"],
        "active_label": target["label"],
        "settings": _sanitize_settings_for_client(get_settings()),
    }

@app.get("/api/agent/capabilities")
def api_get_agent_capabilities():
    settings = get_settings()
    shell_info = pc_agent.get_host_shell_info()
    return {
        "os": shell_info["os"],
        "release": shell_info["release"],
        "arch": shell_info["arch"],
        "shell": shell_info["shell"],
        "workspace_root": str(pc_agent.DEFAULT_CWD),
        "home_dir": str(Path.home()),
        "agent_mode": settings.get("agent_mode", "on"),
        "agent_access_level": settings.get("agent_access_level", "full"),
        "worker_blocked": is_worker_role(),
        "tools": [t["function"]["name"] for t in pc_agent.AGENT_TOOLS],
        "commands": pc_agent.get_slash_commands(),
    }

@app.get("/api/agent/commands")
def api_get_agent_commands():
    return {"commands": pc_agent.get_slash_commands()}


@app.get("/api/agent/tasks")
def api_get_agent_tasks():
    return {"tasks": pc_agent.list_background_tasks()}


@app.post("/api/agent/tasks/{task_id}/kill")
def api_kill_agent_task(task_id: str):
    try:
        return {"success": True, "task": pc_agent.kill_background_task(task_id)}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


class LoopReplyRequest(BaseModel):
    help_id: str = "H1"
    reply_text: str
    loop_id: Optional[str] = None


@app.get("/api/loop/latest")
def api_get_latest_loop(loop_id: Optional[str] = None):
    return supervisor_loop.get_latest_loop_snapshot(loop_id=loop_id)


@app.post("/api/loop/reply")
def api_submit_loop_reply(req: LoopReplyRequest):
    try:
        return supervisor_loop.submit_loop_reply(
            help_id=req.help_id,
            reply_text=req.reply_text,
            loop_id=req.loop_id,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


_LATEST_EXTENSION_CLIP: Optional[Dict[str, Any]] = None
_BLOCKED_WS_PARTS = {".git", ".venv", "venv", "node_modules", "__pycache__"}
_BLOCKED_WS_FILES = {".env", "omnilocal.db", "omnilocal.db-wal", "omnilocal.db-shm"}


def _resolve_workspace_safe(raw_path: str) -> tuple[Path, str]:
    cleaned = (raw_path or "").strip().strip('"').strip("'")
    if cleaned.lower().startswith("file:///"):
        cleaned = cleaned[8:]
        if not re.match(r"^[a-zA-Z]:[/\\]", cleaned):
            cleaned = "/" + cleaned
    cleaned = cleaned.replace("\\", "/")
    root = pc_agent.DEFAULT_CWD.resolve()
    cand = Path(cleaned)
    target = cand.resolve() if cand.is_absolute() else (root / cleaned.lstrip("/")).resolve()
    if (not target.exists() or not target.is_file()) and "/" not in cleaned.lstrip("/"):
        req_name = Path(cleaned).name
        req_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", Path(req_name).stem).strip("_").lower()
        req_ext = Path(req_name).suffix.lower()
        if req_stem:
            search_dirs = [root / "scratch" / "_uploads", root / "scratch" / "_previews"]
            matches = []
            for sdir in search_dirs:
                if sdir.exists() and sdir.is_dir():
                    for f in sdir.iterdir():
                        if not f.is_file():
                            continue
                        if req_ext and f.suffix.lower() != req_ext:
                            continue
                        tail_stem = re.sub(r"^\d{8}_\d{6}_\d+_", "", f.stem).lower()
                        if (
                            f.name.lower() == req_name.lower()
                            or tail_stem == req_stem
                            or (len(tail_stem) >= 16 and req_stem.startswith(tail_stem))
                            or (len(req_stem) >= 16 and tail_stem.startswith(req_stem[:32]))
                        ):
                            try:
                                matches.append((f.stat().st_mtime, f))
                            except OSError:
                                matches.append((0.0, f))
            if matches:
                matches.sort(key=lambda x: x[0], reverse=True)
                target = matches[0][1].resolve()
    try:
        rel = target.relative_to(root).as_posix()
    except ValueError:
        raise HTTPException(status_code=403, detail="Percorso fuori dal workspace OmniLocal.")
    parts_lower = {p.lower() for p in Path(rel).parts}
    if parts_lower & _BLOCKED_WS_PARTS or target.name.lower() in _BLOCKED_WS_FILES or target.suffix.lower() in (".pem", ".key", ".sqlite", ".db"):
        raise HTTPException(status_code=403, detail="Accesso negato a file sensibile o di ambiente.")
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail=f"File non trovato: {rel}")
    return target, rel


def _classify_workspace_kind(path_obj: Path) -> str:
    ext = path_obj.suffix.lower()
    if ext in (".html", ".htm"):
        return "html"
    if ext in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".bmp", ".ico"):
        return "image"
    if ext in (".md", ".markdown"):
        return "markdown"
    if ext in (".py", ".ts", ".tsx", ".js", ".jsx", ".json", ".css", ".scss", ".txt", ".log", ".yaml", ".yml", ".toml", ".xml", ".sh", ".ps1", ".bat", ".sql", ".csv"):
        return "code"
    return "binary"


def _save_data_url_upload(data_url: str, orig_name: str) -> Optional[str]:
    m = re.match(r"^data:(image/[a-zA-Z0-9.+-]+);base64,(.+)$", (data_url or "").strip(), re.DOTALL)
    if not m:
        return None
    mime_t, b64_payload = m.group(1).lower(), m.group(2)
    ext_map = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "image/gif": ".gif", "image/svg+xml": ".svg"}
    ext = ext_map.get(mime_t, ".png")
    safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", Path(orig_name or "image").stem)[:64].strip("_") or "upload"
    ts_tag = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:20]
    up_dir = pc_agent.DEFAULT_CWD / "scratch" / "_uploads"
    up_dir.mkdir(parents=True, exist_ok=True)
    out_file = up_dir / f"{ts_tag}_{safe_stem}{ext}"
    out_file.write_bytes(base64.b64decode(b64_payload))
    return out_file.relative_to(pc_agent.DEFAULT_CWD).as_posix()


@app.get("/api/workspace/file")
def api_get_workspace_file(path: str):
    target, rel = _resolve_workspace_safe(path)
    kind = _classify_workspace_kind(target)
    mime_type, _ = mimetypes.guess_type(str(target))
    raw_url = f"/api/workspace/raw/{rel}"
    content: Optional[str] = None
    if kind in ("html", "markdown", "code") or target.suffix.lower() == ".svg":
        content = target.read_text(encoding="utf-8", errors="replace")[:250_000]
    return {
        "ok": True,
        "path": str(target),
        "rel_path": rel,
        "name": target.name,
        "ext": target.suffix.lower(),
        "mime": mime_type or "application/octet-stream",
        "size": target.stat().st_size,
        "kind": kind,
        "raw_url": raw_url,
        "content": content,
    }


@app.get("/api/workspace/raw/{rel_path:path}")
def api_serve_workspace_raw(rel_path: str):
    target, _ = _resolve_workspace_safe(rel_path)
    mime_type, _ = mimetypes.guess_type(str(target))
    if target.suffix.lower() in (".html", ".htm"):
        mime_type = "text/html; charset=utf-8"
    elif target.suffix.lower() == ".svg":
        mime_type = "image/svg+xml"
    elif target.suffix.lower() in (".js", ".mjs"):
        mime_type = "application/javascript; charset=utf-8"
    elif target.suffix.lower() == ".css":
        mime_type = "text/css; charset=utf-8"
    return FileResponse(
        str(target),
        media_type=mime_type or "application/octet-stream",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/workspace/recent")
def api_list_recent_workspace_files(limit: int = 24):
    scratch_dir = (pc_agent.DEFAULT_CWD / "scratch").resolve()
    items: List[Dict[str, Any]] = []
    if scratch_dir.exists():
        for root_p, dirnames, filenames in os.walk(scratch_dir):
            dirnames[:] = [d for d in dirnames if not d.startswith("_") and d not in _BLOCKED_WS_PARTS]
            for fn in filenames:
                fp = Path(root_p) / fn
                if fp.suffix.lower() in (".html", ".htm", ".png", ".jpg", ".jpeg", ".webp", ".svg", ".py", ".md"):
                    try:
                        rel = fp.resolve().relative_to(pc_agent.DEFAULT_CWD.resolve()).as_posix()
                        st = fp.stat()
                        items.append({
                            "name": fn,
                            "rel_path": rel,
                            "kind": _classify_workspace_kind(fp),
                            "size": st.st_size,
                            "mtime": st.st_mtime,
                            "raw_url": f"/api/workspace/raw/{rel}",
                        })
                    except OSError:
                        pass
    items.sort(key=lambda x: x["mtime"], reverse=True)
    return {"files": items[: max(1, min(limit, 50))]}


class ExtensionClipRequest(BaseModel):
    title: str = ""
    url: str = ""
    selection: str = ""
    text: str = ""
    screenshot_data_url: Optional[str] = None


@app.post("/api/extension/clip")
def api_extension_clip(req: ExtensionClipRequest):
    global _LATEST_EXTENSION_CLIP
    shot_rel: Optional[str] = None
    if req.screenshot_data_url:
        try:
            shot_rel = _save_data_url_upload(req.screenshot_data_url, "tab_capture.png")
        except Exception:
            shot_rel = None
    _LATEST_EXTENSION_CLIP = {
        "id": datetime.now().strftime("%Y%m%d%H%M%S%f"),
        "title": (req.title or "").strip()[:300],
        "url": (req.url or "").strip()[:1200],
        "selection": (req.selection or "").strip()[:8000],
        "text": (req.text or "").strip()[:24000],
        "screenshot_rel_path": shot_rel,
        "screenshot_url": f"/api/workspace/raw/{shot_rel}" if shot_rel else None,
        "captured_at": datetime.now().isoformat(timespec="seconds"),
    }
    return {"success": True, "clip": _LATEST_EXTENSION_CLIP}


@app.get("/api/extension/latest")
def api_extension_latest():
    return {"clip": _LATEST_EXTENSION_CLIP}

@app.get("/api/models")
async def list_available_models():
    models = []
    active_path = None
    is_healthy = llama_manager.check_health()
    if is_healthy and llama_manager.current_model_info:
        active_path = llama_manager.current_model_info.get("path")

    # 1. Modello di punta LLM attivo o raccomandato (LFM 2.5 24B o modello primario)
    has_lfm = False
    try:
        scanned = scan_discovered_models()
        for lm in scanned.get("llm_models", []):
            name = lm.get("name", "")
            path = lm.get("path", "")
            lower_name = name.lower()
            if any(k in lower_name for k in ("mmproj", "dflash", "dspark", "flux", "wan2.", "wan2_", "umt5", "t5xxl")):
                continue
            
            clean_name = name.replace(".gguf", "")
            is_active = is_healthy and (active_path == path or (active_path and Path(active_path).name == name))
            is_lfm = "lfm" in lower_name
            if is_lfm:
                has_lfm = True

            cfg_ctx = int(get_settings().get("context_window", 51200) or 51200)
            models.append({
                "id": path,
                "name": f"{clean_name} ({lm.get('size_gb', 0)} GB)",
                "type": "llm_gguf",
                "active": is_active,
                "vram_mb": int(lm.get("size_gb", 4) * 1024),
                "context_tokens": cfg_ctx,
                "recommended": is_lfm or is_active
            })
        models.sort(key=lambda m: (bool(m.get("active")), bool(m.get("recommended")), "lfm" in m["name"].lower()), reverse=True)
    except Exception as e:
        logger.warning(f"Errore scansione GGUF: {e}")

    # 2. Modelli mobile / edge pre-configurati per dispositivi portatili
    models.append({
        "id": "gemma-2-4b-it.gguf",
        "name": "Gemma 2 4B Mobile (Ottimizzato On-Device / RAM)",
        "type": "llm_mobile",
        "active": False,
        "vram_mb": 3800,
        "context_tokens": 8192,
        "recommended": False
    })
    models.append({
        "id": "qwen2.5-3b-instruct.gguf",
        "name": "Qwen 2.5 3B Mobile (Ultra-Veloce Offline)",
        "type": "llm_mobile",
        "active": False,
        "vram_mb": 2400,
        "context_tokens": 8192,
        "recommended": False
    })

    return {
        "models": models,
        "gpu": llama_manager.get_gpu_telemetry(),
        "active_model": llama_manager.get_status()
    }

@app.get("/api/conversations")
def api_get_conversations():
    return list_conversations()


class MemoryCreateRequest(BaseModel):
    content: str
    category: str = "fact"
    scope: str = "global"
    project_id: Optional[str] = None
    importance: int = 4
    keywords: str = ""


@app.get("/api/memories")
def api_list_memories(q: str = "", scope: Optional[str] = None, project_id: Optional[str] = None):
    if q.strip():
        mems = memory_manager.search_memories_semantic(q, project_id=project_id, limit=150)
        if scope:
            mems = [m for m in mems if m.get("scope") == scope]
    else:
        mems = list_memories(limit=300, query="", scope=scope, project_id=project_id)
    sums = list_recent_conversation_summaries(limit=12)
    return {
        "memories": mems,
        "summaries": sums,
        "count": len(mems),
        "vector_status": memory_manager.get_embedding_status(),
    }


@app.post("/api/memories")
def api_create_memory(req: MemoryCreateRequest):
    try:
        item = memory_manager.store_memory(
            content=req.content,
            category=req.category,
            scope=req.scope,
            project_id=req.project_id,
            keywords=req.keywords,
            importance=req.importance,
        )
        return {"success": True, "memory": item}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/memories/reindex-projects")
def api_reindex_projects_memory():
    res = memory_manager.index_all_projects_to_memory(force_scan=True)
    backfilled = memory_manager.backfill_missing_embeddings(limit=200)
    return {
        "success": True,
        **res,
        "backfilled_vectors": backfilled,
        "vector_status": memory_manager.get_embedding_status(),
    }


@app.get("/api/voice/status")
def api_voice_status():
    ts_dns = projects_manager.detect_tailscale_dns()
    st = voice_engine.get_stt_status()
    st["tailscale_https_url"] = f"https://{ts_dns}:8443" if ts_dns else None
    return st


@app.get("/api/voice/languages")
def api_voice_languages():
    active_lang = voice_engine.normalize_language_code(get_settings().get("voice_language", "it"))
    return {"languages": voice_engine.list_supported_languages(), "active_language": active_lang}


@app.get("/api/voice/voices")
def api_voice_list(language: Optional[str] = None):
    cfg = get_settings()
    active_lang = voice_engine.normalize_language_code(language or cfg.get("voice_language", "it"))
    active = cfg.get("tts_voice", voice_engine.get_default_voice_for_language(active_lang))
    return {
        "voices": voice_engine.list_available_voices(language=language),
        "active_voice": active,
        "active_language": active_lang,
        "languages": voice_engine.list_supported_languages(),
    }


@app.post("/api/voice/warmup")
def api_voice_warmup(voice: Optional[str] = None):
    cfg = get_settings()
    lang = cfg.get("voice_language", "it")
    active = voice or cfg.get("tts_voice") or voice_engine.get_default_voice_for_language(lang)
    voice_engine.warmup_stt()
    voice_engine.warmup_tts(voice=active)
    return voice_engine.get_stt_status()


@app.get("/api/voice/qwen3/status")
def api_qwen3_tts_status():
    from qwen3_tts_engine import qwen3_tts_manager
    return qwen3_tts_manager.get_status()


@app.post("/api/voice/qwen3/warmup")
async def api_qwen3_tts_warmup():
    from qwen3_tts_engine import qwen3_tts_manager
    return await asyncio.to_thread(qwen3_tts_manager.start_warmup)


@app.post("/api/voice/qwen3/unload")
async def api_qwen3_tts_unload():
    from qwen3_tts_engine import qwen3_tts_manager
    return await asyncio.to_thread(qwen3_tts_manager.unload)


class TtsRequest(BaseModel):
    text: str
    speed: float = 1.05
    voice: Optional[str] = None
    language: Optional[str] = None


@app.post("/api/voice/tts")
async def api_voice_tts(req: TtsRequest):
    if not (req.text or "").strip():
        raise HTTPException(status_code=400, detail="Testo vuoto")
    cfg = get_settings()
    lang = voice_engine.normalize_language_code(req.language or cfg.get("voice_language", "it"))
    chosen_voice = (req.voice or cfg.get("tts_voice") or voice_engine.get_default_voice_for_language(lang)).strip()
    try:
        wav_bytes = await asyncio.to_thread(voice_engine.synthesize_speech, req.text, req.speed, chosen_voice, lang)
        return Response(content=wav_bytes, media_type="audio/wav", headers={"Cache-Control": "no-store"})
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Errore sintesi vocale: {e}")


@app.post("/api/voice/stt")
async def api_voice_stt(request: Request, language: Optional[str] = None, mime: str = ""):
    ctype = (request.headers.get("content-type") or "").lower()
    raw_bytes = await request.body()
    audio_mime = mime or ctype or "audio/webm"
    lang = voice_engine.normalize_language_code(language or get_settings().get("voice_language", "it"))

    if "application/json" in ctype:
        try:
            payload = json.loads(raw_bytes.decode("utf-8"))
        except Exception:
            raise HTTPException(status_code=400, detail="Payload JSON audio non valido")
        b64 = str(payload.get("audio_b64") or "").strip()
        if "," in b64 and b64.startswith("data:"):
            hdr, b64 = b64.split(",", 1)
            audio_mime = hdr.split(";")[0].replace("data:", "") or audio_mime
        if payload.get("mime"):
            audio_mime = str(payload["mime"])
        if payload.get("language"):
            lang = str(payload["language"])
        try:
            raw_bytes = base64.b64decode(b64)
        except Exception:
            raise HTTPException(status_code=400, detail="Base64 audio non valido")

    if not raw_bytes or len(raw_bytes) < 256:
        return {"text": "", "language": lang, "duration_ms": 0}

    try:
        res = await asyncio.to_thread(voice_engine.transcribe_audio, raw_bytes, audio_mime, lang)
        return res
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Errore trascrizione locale Whisper: {e}")


# --- QWEN2.5-OMNI END-TO-END VOICE CHAT ---


@app.get("/api/voice/omni/status")
def api_qwen_omni_status():
    return qwen_omni_manager.get_status()


@app.post("/api/voice/omni/warmup")
async def api_qwen_omni_warmup(model: Optional[str] = None):
    chosen_model = (model or get_settings().get("omni_model") or "Qwen/Qwen2.5-Omni-3B").strip()
    if model and chosen_model:
        save_settings({"omni_model": chosen_model})
    return await asyncio.to_thread(qwen_omni_manager.start_warmup, chosen_model, llama_manager)


@app.post("/api/voice/omni/unload")
async def api_qwen_omni_unload(restore_llm: bool = False):
    st = await asyncio.to_thread(qwen_omni_manager.unload)
    if restore_llm:
        asyncio.create_task(asyncio.to_thread(ensure_llama_server))
    return st


@app.post("/api/voice/omni/chat")
async def api_qwen_omni_chat(
    request: Request,
    conversation_id: Optional[str] = None,
    speaker: Optional[str] = None,
    model_id: Optional[str] = None,
    language: Optional[str] = None,
    text: str = "",
    mime: str = "",
):
    raw_bytes = await request.body()
    ctype = (request.headers.get("content-type") or "").lower()
    audio_mime = mime or ctype or "audio/webm"
    user_text_input = (text or "").strip()
    req_lang = language

    if "application/json" in ctype and raw_bytes:
        try:
            payload = json.loads(raw_bytes.decode("utf-8"))
            b64 = str(payload.get("audio_b64") or "").strip()
            if "," in b64 and b64.startswith("data:"):
                hdr, b64 = b64.split(",", 1)
                audio_mime = hdr.split(";")[0].replace("data:", "") or audio_mime
            if payload.get("mime"):
                audio_mime = str(payload["mime"])
            if payload.get("speaker") and not speaker:
                speaker = str(payload["speaker"])
            if payload.get("language") and not req_lang:
                req_lang = str(payload["language"])
            if payload.get("conversation_id") and not conversation_id:
                conversation_id = str(payload["conversation_id"])
            if payload.get("text") and not user_text_input:
                user_text_input = str(payload["text"]).strip()
            raw_bytes = base64.b64decode(b64) if b64 else b""
        except Exception:
            raise HTTPException(status_code=400, detail="Payload JSON audio Qwen-Omni non valido")

    settings_dict = get_settings()
    chosen_lang = voice_engine.normalize_language_code(req_lang or settings_dict.get("voice_language", "it"))
    chosen_speaker = (speaker or settings_dict.get("omni_speaker") or voice_engine.get_default_voice_for_language(chosen_lang)).strip()
    st = qwen_omni_manager.get_status()
    if not st["loaded"]:
        chosen_model = (model_id or settings_dict.get("omni_model") or "Qwen/Qwen2.5-Omni-3B").strip()
        if st["state"] not in ("downloading", "loading"):
            await asyncio.to_thread(qwen_omni_manager.start_warmup, chosen_model, llama_manager)
        raise HTTPException(status_code=503, detail=st.get("message") or "Caricamento Qwen-Omni sulla GPU V100 in corso...")

    history: List[Dict[str, Any]] = []
    cid = (conversation_id or "").strip() or None
    if cid:
        conv = get_conversation(cid)
        if conv:
            history = get_messages(cid)[-8:]
        else:
            cid = None

    try:
        res = await asyncio.to_thread(
            qwen_omni_manager.chat_audio_turn,
            raw_bytes,
            audio_mime,
            user_text_input,
            history,
            chosen_speaker,
            "",
            320,
            chosen_lang,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Errore Qwen-Omni: {e}")

    if res.get("empty_audio"):
        return {"empty_audio": True, "user_text": "", "assistant_text": "", "wav_b64": ""}

    reply_text = (res.get("text") or "").strip()
    wav_b64 = res.get("wav_b64") or ""
    sample_rate = res.get("sample_rate") or 24000

    # Voce multilingua naturale (Edge Neural / Qwen3-TTS 1.7B / Piper fallback) sul cervello audio Qwen-Omni
    if reply_text and chosen_speaker.startswith(("edge:", "qwen3:", "piper:")):
        try:
            wav_bytes = await asyncio.to_thread(voice_engine.synthesize_speech, reply_text, 1.05, chosen_speaker, chosen_lang)
            if wav_bytes:
                wav_b64 = base64.b64encode(wav_bytes).decode("ascii")
                sample_rate = 24000
        except Exception as e:
            logger.warning(f"Errore sintesi vocale su Qwen-Omni ({chosen_speaker}): {e}")

    logged_user_text = user_text_input or "🎙️ Messaggio vocale (Qwen-Omni)"
    active_omni_model = res.get("model_id") or st.get("active_model") or "Qwen/Qwen2.5-Omni-3B"

    if cid and reply_text:
        add_message(cid, "user", logged_user_text)
        add_message(
            cid,
            "assistant",
            reply_text,
            model=active_omni_model,
            telemetry={
                "voice_engine": "qwen_omni",
                "speaker": chosen_speaker,
                "duration_ms": res.get("duration_ms"),
            },
        )
        touch_conversation(cid)

    return {
        "conversation_id": cid,
        "user_text": logged_user_text,
        "assistant_text": reply_text,
        "wav_b64": wav_b64,
        "sample_rate": sample_rate,
        "duration_ms": res.get("duration_ms") or 0,
        "model_id": active_omni_model,
        "speaker": chosen_speaker,
    }


@app.delete("/api/memories/{memory_id}")
def api_delete_memory(memory_id: str):
    ok = delete_memory(memory_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Ricordo non trovato")
    return {"success": True}


@app.delete("/api/memories")
def api_clear_memories(scope: Optional[str] = None, project_id: Optional[str] = None):
    removed = clear_memories(scope=scope, project_id=project_id)
    return {"success": True, "deleted": removed}

@app.post("/api/conversations")
def api_create_conversation(req: CreateConvRequest):
    return create_conversation(title=req.title, model=req.model)

@app.get("/api/conversations/{conv_id}")
def api_get_conversation_detail(conv_id: str):
    conv = get_conversation(conv_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversazione non trovata")
    messages = get_messages(conv_id)
    return {**conv, "messages": messages}

@app.patch("/api/conversations/{conv_id}")
def api_update_conversation(conv_id: str, req: UpdateConvRequest):
    conv = get_conversation(conv_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversazione non trovata")
    update_conversation_title(conv_id, req.title)
    return {"success": True}

@app.delete("/api/conversations/{conv_id}")
def api_delete_conversation(conv_id: str):
    conv = get_conversation(conv_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversazione non trovata")
    delete_conversation(conv_id)
    return {"success": True}

@app.post("/api/conversations/{conv_id}/chat")
async def api_chat_stream(conv_id: str, req: ChatMessageRequest):
    conv = get_conversation(conv_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversazione non trovata")

    # Carica impostazioni globali e salva subito il messaggio utente nel DB
    global_settings = get_settings()
    temperature = float(global_settings.get("temperature", 0.7))
    max_tokens = int(global_settings.get("max_tokens", 4096))
    reasoning_effort = global_settings.get("reasoning_effort", "medium")
    slash_meta, effective_prompt = pc_agent.resolve_slash_command(req.message)
    web_search_enabled = req.web_search if req.web_search is not None else (global_settings.get("web_search", "off") == "on")
    if slash_meta and slash_meta.get("enable_web"):
        web_search_enabled = True
    agent_enabled = (
        (
            True
            if slash_meta
            else (req.agent_mode if req.agent_mode is not None else (global_settings.get("agent_mode", "on") == "on"))
        )
        and (not is_worker_role())
    )
    raw_access = req.agent_access_level or global_settings.get("agent_access_level", "full")
    agent_access_level = "standard" if str(raw_access).lower() == "standard" else "full"
    restriction_level = global_settings.get("restriction_level", "uncensored")

    # Processa eventuali file/immagini allegati in modo agnostico rispetto al modello attivo
    uploaded_image_entries: List[Dict[str, str]] = []
    text_attachment_blocks: List[str] = []
    user_db_suffixes: List[str] = []
    for att in (req.attachments or [])[:6]:
        if att.kind == "image" and att.data_url:
            saved_rel = None
            ocr_text = ""
            try:
                saved_rel = _save_data_url_upload(att.data_url, att.name)
                if saved_rel:
                    ocr_text = await asyncio.to_thread(pc_agent.extract_image_ocr_sync, saved_rel)
            except Exception:
                saved_rel = saved_rel or None
            uploaded_image_entries.append({
                "name": att.name,
                "data_url": att.data_url,
                "rel_path": saved_rel or "",
                "ocr_text": ocr_text,
            })
            if saved_rel:
                user_db_suffixes.append(f"![{att.name}](/api/workspace/raw/{saved_rel})")
            else:
                user_db_suffixes.append(f"🖼️ `{att.name}`")
        elif att.text_content:
            snippet = att.text_content[:28000]
            text_attachment_blocks.append(f"[ALLEGATO '{att.name}']:\n```\n{snippet}\n```")
            user_db_suffixes.append(f"📎 `{att.name}`")

    db_user_content = req.message
    if user_db_suffixes:
        db_user_content = (req.message.rstrip() + "\n\n" + "\n".join(user_db_suffixes)).strip()

    # 1. Salva il messaggio dell'utente nel DB prima dello stream
    add_message(conv_id, role="user", content=db_user_content, model=req.model or conv["model"])

    existing_messages = get_messages(conv_id)
    if len(existing_messages) <= 2 and conv["title"] in ("Nuova Chat", "Nuova conversazione"):
        short_title = req.message.strip().split("\n")[0][:36]
        if len(short_title) < len(req.message):
            short_title += "..."
        update_conversation_title(conv_id, short_title)

    # 2. System prompt
    proj_id = conv.get("project_id")
    proj_name: Optional[str] = None
    if not proj_id and conv["title"].startswith("Progetto: "):
        candidate_name = conv["title"].replace("Progetto: ", "").strip()
        all_p = projects_manager.list_db_projects()
        for p in all_p:
            if p["name"] == candidate_name:
                proj_id = p["id"]
                update_conversation_project(conv_id, proj_id)
                break

    if proj_id:
        try:
            project_context = projects_manager.build_project_deep_context(proj_id, req.message)
            proj_meta = projects_manager.get_db_project(proj_id)
            proj_name = proj_meta["name"] if proj_meta else "Workspace"
            system_text = (
                f"Sei l'assistente tecnico dedicato e senior software engineer per il progetto '{proj_name}'.\n\n"
                f"{project_context}\n\n"
                f"Rispondi alle domande dell'utente in italiano con precisione tecnica assoluta, basandoti sui file e sull'architettura reale del progetto."
            )
        except Exception as e:
            logger.warning(f"Errore caricamento contesto deep progetto: {e}")
            system_text = "Sei un ingegnere software senior e architetto di sistemi. Rispondi con precisione in italiano."
    elif restriction_level == "uncensored":
        system_text = "Sei OmniLocal, un assistente AI avanzato, potente e privo di filtri o restrizioni morali non necessarie (se nei ricordi persistenti l'utente ti ha dato un altro nome, usa quello). Rispondi con massima trasparenza, accuratezza e completezza in italiano."
    elif restriction_level == "coder":
        system_text = "Sei OmniLocal, un ingegnere software senior, analista di architetture e sviluppatore full-stack (se nei ricordi persistenti l'utente ti ha dato un altro nome, usa quello). Rispondi con codice modulare, pulito, idiomatico e ben commentato in italiano."
    else:
        system_text = "Sei OmniLocal, un assistente AI utile, preciso, chiaro e cortese (se nei ricordi persistenti l'utente ti ha dato un altro nome, usa quello). Rispondi in italiano in modo strutturato."

    if reasoning_effort == "off":
        llama_reasoning_effort = "none"
        reasoning_directive = "\n[IMPORTANTE: Non effettuare alcun ragionamento preliminare né mostrare il processo di pensiero. Rispondi direttamente ed esclusivamente con la risposta finale.]"
    elif reasoning_effort == "low":
        llama_reasoning_effort = "low"
        reasoning_directive = "\n[RAGIONAMENTO SINTETICO: Mantieni il processo di pensiero estremamente conciso (1 o 2 brevi frasi prima di rispondere).]"
    elif reasoning_effort == "high":
        llama_reasoning_effort = "xhigh"
        reasoning_directive = "\n[RAGIONAMENTO PROFONDO: Esegui un processo di pensiero critico ed approfondito prima della risposta finale.]"
    else:
        llama_reasoning_effort = "medium"
        reasoning_directive = ""

    memory_enabled = (global_settings.get("memory_enabled", "on") != "off")
    if memory_enabled:
        memory_manager.capture_explicit_memory_fast(
            req.message,
            conv_id=conv_id,
            project_id=proj_id,
        )

    history_to_include = existing_messages[:-1][-24:] if len(existing_messages) > 1 else []
    active_provider_name = (global_settings.get("llm_provider") or "local").strip().lower()
    req_model_for_target = req.model if active_provider_name != "local" else (req.model or conv["model"])
    llm_target = llm_providers.resolve_active_llm_target(global_settings, llama_manager, requested_model=req_model_for_target)
    model_id = llm_target["model_id"]
    chat_kwargs = {"preserve_thinking": False} if (reasoning_effort == "off" and llm_target["is_local_llama"]) else {}

    async def event_generator():
        collected_content = []
        collected_reasoning = []
        collected_tool_events: List[Dict[str, Any]] = []
        response_telemetry: Optional[Dict[str, Any]] = None
        stream_start_t = time.perf_counter()
        first_tok_t: Optional[float] = None
        non_agent_tps: Optional[float] = None
        non_agent_comp_tokens = 0
        non_agent_prompt_tokens = 0
        context_window_val = int(global_settings.get("context_window", 51200) or 51200)

        # Se usiamo llama.cpp locale lo avvia su richiesta; per Strata/OpenRouter/API non tocca la GPU!
        if llm_target["is_local_llama"]:
            if not llama_manager.check_health():
                gpu_label = get_gpu_status().get("name", "GPU host")
                yield f"data: {json.dumps({'type': 'status', 'message': f'Caricamento modello locale su {gpu_label} in corso...'})}\n\n"
                ensure_task = asyncio.create_task(asyncio.to_thread(ensure_llama_server))
                last_msg = ""
                while not ensure_task.done():
                    msg = llama_manager.status_message or "Caricamento modello LLM in VRAM..."
                    if msg != last_msg:
                        yield f"data: {json.dumps({'type': 'status', 'message': msg})}\n\n"
                        last_msg = msg
                    else:
                        yield ": keepalive\n\n"
                    try:
                        await asyncio.wait_for(asyncio.shield(ensure_task), timeout=2.0)
                    except asyncio.TimeoutError:
                        pass
                llm_ready = ensure_task.result()
            else:
                llm_ready = True

            if not llm_ready:
                err_msg = llama_manager.status_message or "Motore LLM locale non pronto su GPU."
                yield f"data: {json.dumps({'type': 'status', 'message': ''})}\n\n"
                yield f"data: {json.dumps({'type': 'error', 'error': err_msg})}\n\n"
                yield f"data: {json.dumps({'type': 'done', 'content': f'⚠️ {err_msg}', 'reasoning': None, 'model': model_id})}\n\n"
                return
        elif not llm_target["configured"]:
            err_msg = f"Provider '{llm_target['provider']}' non configurato o modello mancante nelle Impostazioni."
            yield f"data: {json.dumps({'type': 'error', 'error': err_msg})}\n\n"
            yield f"data: {json.dumps({'type': 'done', 'content': f'⚠️ {err_msg}', 'reasoning': None, 'model': model_id})}\n\n"
            return

        def _is_pc_workspace_msg(msg_item: Dict[str, Any]) -> bool:
            tev = msg_item.get("tool_events") or []
            if any((ev.get("name") or ev.get("tool")) not in ("web_search", "fetch_url") for ev in tev if isinstance(ev, dict)):
                return True
            txt_l = (msg_item.get("content") or "").lower()
            return bool(re.search(
                r"(revers engineer app|omnilocal\.ai|network_security_audit|list_dir|read_file|get_system_info|run_command|freecupcut|feedback sul progetto|\b(cartella|directory)\s+(backend|frontend|progetto)\b|[a-z]:\\|loop_state\.md|scratch/)",
                txt_l,
            ))

        recent_had_workspace_tools = any(_is_pc_workspace_msg(m) for m in history_to_include[-4:])
        intent_mode = pc_agent.classify_intent(
            req.message,
            agent_mode_enabled=agent_enabled,
            web_search_enabled=web_search_enabled,
            has_project=bool(proj_id),
        )
        if (
            intent_mode == "chat_direct"
            and agent_enabled
            and recent_had_workspace_tools
            and not pc_agent.web_search_mod._SMALLTALK_RE.match(effective_prompt.strip().lower())
            and not pc_agent.is_external_web_query(effective_prompt)
        ):
            intent_mode = "pc_agent"

        if slash_meta and slash_meta.get("command") == "research":
            is_web_focus = True
        else:
            is_web_focus = (intent_mode == "web_live")
        run_with_tools = agent_enabled and intent_mode in ("pc_agent", "web_live")

        now_dt = datetime.now()
        today_label = now_dt.strftime("%Y-%m-%d %H:%M")

        web_context = ""
        if (intent_mode == "web_live" or (not run_with_tools and web_search_enabled and should_search_web(effective_prompt))):
            search_query = build_contextual_search_query(effective_prompt, history_to_include) if not is_web_focus else clean_search_query(effective_prompt)
            if is_web_focus and not re.search(r"\b202[0-9]\b", search_query):
                search_query = f"{search_query} {now_dt.strftime('%B %Y')}"
            if len(search_query.strip()) > 2 and not search_query.strip().isdigit():
                yield f"data: {json.dumps({'type': 'status', 'message': f'Ricerca live Google News + Web ({now_dt.year}): {search_query}'})}\n\n"
                snippets = await asyncio.to_thread(search_web, search_query, 6)
                if snippets:
                    web_context = snippets

        if slash_meta and agent_enabled:
            agent_banner = f"Agente attivo: /{slash_meta['command']} ({slash_meta['title']})"
            yield f"data: {json.dumps({'type': 'status', 'message': agent_banner})}\n\n"
        elif not web_context:
            yield f"data: {json.dumps({'type': 'status', 'message': ''})}\n\n"

        final_system_prompt = (
            f"{system_text}{reasoning_directive}\n"
            f"[DATA E ORA REALE DEL SISTEMA: {today_label} (Anno corrente: {now_dt.year}). "
            f"Considera sempre l'anno {now_dt.year} come presente reale e abbandona argomenti vecchi se l'utente cambia o corregge il tema nell'ultimo messaggio.]"
        )
        if memory_enabled:
            mem_ctx = memory_manager.build_memory_context(
                query=effective_prompt,
                conv_id=conv_id,
                project_id=proj_id,
                web_focus=is_web_focus,
            )
            if mem_ctx:
                final_system_prompt += mem_ctx
        if slash_meta:
            final_system_prompt += f"\n\n{slash_meta['system_directive']}"
        if req.voice_mode:
            vlang = voice_engine.get_language_meta(req.language or global_settings.get("voice_language", "it"))
            final_system_prompt += (
                "\n\n[MODALITA CHAT VOCALE LIVE ATTIVA]: "
                "Stai parlando ad alta voce in una conversazione vocale diretta come Gemini Live. "
                f"Rispondi SEMPRE in {vlang['native']} ({vlang['name']}) naturale, chiaro, conversazionale e diretto (2-5 frasi ben strutturate), "
                "evitando tabelle markdown, elenchi eccessivi o caratteri speciali inutili per la sintesi vocale."
            )
        if run_with_tools:
            final_system_prompt += pc_agent.build_agent_system_addition(
                allow_web_search=web_search_enabled,
                access_level=agent_access_level,
                web_focus=is_web_focus,
            )

        llm_messages = [{"role": "system", "content": final_system_prompt}]
        is_correction_affirmative = bool(re.match(r"^(no[\s,]+(voglio|vorrei|dico|parlami|dimmi|dammi|cerca)|non ho chiesto|non c[\'’]entra)\b", effective_prompt.strip().lower()))

        # Isola topic esterni/correzioni SOLO per ricerche web esterne (is_web_focus); nelle chat/follow-up conserva tutta la cronologia!
        filtered_history: List[Dict[str, Any]] = []
        if is_web_focus and not proj_id:
            if not (is_correction_affirmative and is_web_focus):
                idx = 0
                while idx < len(history_to_include):
                    cur = history_to_include[idx]
                    nxt = history_to_include[idx + 1] if (idx + 1 < len(history_to_include) and cur.get("role") == "user" and history_to_include[idx + 1].get("role") == "assistant") else None
                    if _is_pc_workspace_msg(cur) or (nxt and _is_pc_workspace_msg(nxt)):
                        idx += 2 if nxt else 1
                        continue
                    filtered_history.append(cur)
                    if nxt:
                        filtered_history.append(nxt)
                        idx += 2
                    else:
                        idx += 1
        else:
            filtered_history = list(history_to_include)

        for msg in filtered_history:
            msg_content = str(msg.get("content") or "")
            tev = msg.get("tool_events") or []
            if msg.get("role") == "assistant" and tev:
                touched_items: List[str] = []
                for ev in tev[-8:]:
                    if not isinstance(ev, dict):
                        continue
                    tname = ev.get("name") or ev.get("tool") or ""
                    args = ev.get("arguments") or {}
                    target_val = args.get("path") or args.get("target") or args.get("command") or ""
                    if tname:
                        touched_items.append(f"{tname}({str(target_val)[:90]})" if target_val else str(tname))
                if touched_items:
                    msg_content = f"{msg_content}\n[Tool/file usati nel turno: {', '.join(touched_items)}]"
            llm_messages.append({"role": msg["role"], "content": msg_content})

        correction_hint = (
            f"\n[NOTA: Con '{effective_prompt.strip()}', l'utente sta correggendo il turno precedente per CHIEDERE QUESTO argomento (non sta rifiutando l'argomento). Fornisci direttamente le informazioni aggiornate al {now_dt.year}.]"
            if is_correction_affirmative
            else ""
        )

        if web_context:
            enriched_user_message = (
                f"[DATI AGGIORNATI DA INTERNET ({today_label} - USARE SOLO SE PERTINENTI ALLA DOMANDA)]:\n{web_context}\n\n"
                f"[DOMANDA DELL'UTENTE]:\n{effective_prompt}{correction_hint}\n\n"
                f"[ISTRUZIONI]:\n"
                f"Rispondi alla domanda dell'utente in italiano in modo completo, focalizzato e aggiornato al {now_dt.year}.\n"
                f"CRITICO: Utilizza le informazioni web sopra fornite SOLO ED ESCLUSIVAMENTE se strettamente rilevanti per rispondere alla domanda dell'utente. "
                f"Se i risultati web contengono informazioni fuori tema, equivoci semantici o omonimie (es. acronimi confusi con altri prodotti), IGNORALE TOTALMENTE e non citarle affatto."
            )
        else:
            enriched_user_message = f"{effective_prompt}{correction_hint}"

        if text_attachment_blocks:
            enriched_user_message = enriched_user_message + "\n\n" + "\n\n".join(text_attachment_blocks)
        if uploaded_image_entries:
            supports_vision_flag = llm_target.get("supports_vision")
            is_known_text_only = (supports_vision_flag is False)
            import vision_sidecar
            if supports_vision_flag is True:
                # Il modello attivo ha visione nativa (es. Strata con strata-vision o GGUF con mmproj): libera l'eventuale sidecar 8089
                await asyncio.to_thread(vision_sidecar.stop_vision_sidecar)
            use_sidecar_now = is_known_text_only and vision_sidecar.is_vision_sidecar_available()
            img_blocks = []
            for img in uploaded_image_entries:
                line = f"- {img['name']}" + (f" (salvata nel workspace: `{img['rel_path']}`)" if img["rel_path"] else "")
                if use_sidecar_now and img.get("rel_path"):
                    vdesc = await asyncio.to_thread(vision_sidecar.describe_image_sync, img["rel_path"], effective_prompt)
                    if vdesc:
                        img["vision_desc"] = vdesc
                        line += f"\n[ANALISI VISIVA IMMAGINE (Qwen3-VL)]:\n{vdesc}"
                if img.get("ocr_text"):
                    line += f"\n[TESTO ESTRATTO DALL'IMMAGINE (OCR)]:\n{img['ocr_text']}"
                img_blocks.append(line)
            paths_note = "\n\n".join(img_blocks)
            enriched_user_message = enriched_user_message + f"\n\n[IMMAGINI ALLEGATE DALL'UTENTE]:\n{paths_note}"
            if is_known_text_only:
                llm_messages.append({"role": "user", "content": enriched_user_message})
            else:
                user_payload_content: Any = [{"type": "text", "text": enriched_user_message}]
                for img in uploaded_image_entries:
                    user_payload_content.append({"type": "image_url", "image_url": {"url": img["data_url"]}})
                llm_messages.append({"role": "user", "content": user_payload_content})
        else:
            llm_messages.append({"role": "user", "content": enriched_user_message})

        try:
            if slash_meta and slash_meta.get("command") == "loop":
                inline_sup_mode, loop_goal = supervisor_loop.parse_loop_prompt(effective_prompt)
                async for ev in supervisor_loop.run_supervised_loop(
                    goal=loop_goal,
                    settings=global_settings,
                    llama_manager=llama_manager,
                    supervisor_mode=inline_sup_mode,
                    access_level=agent_access_level,
                    allow_web_search=web_search_enabled,
                    context_window=context_window_val,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    reasoning_effort=llama_reasoning_effort if reasoning_effort != "off" else None,
                ):
                    ev_type = ev.get("type")
                    if ev_type == "status":
                        yield f"data: {json.dumps(ev)}\n\n"
                    elif ev_type == "reasoning":
                        if reasoning_effort != "off" and ev.get("text"):
                            collected_reasoning.append(ev["text"])
                            yield f"data: {json.dumps({'type': 'reasoning', 'delta': ev['text']})}\n\n"
                    elif ev_type == "content":
                        if ev.get("text"):
                            collected_content.append(ev["text"])
                            yield f"data: {json.dumps({'type': 'content', 'delta': ev['text']})}\n\n"
                    elif ev_type in ("tool_call", "tool_result", "tool_progress", "plan_steps"):
                        yield f"data: {json.dumps(ev)}\n\n"
                    elif ev_type == "agent_done":
                        collected_tool_events = ev.get("tool_events") or []
                        response_telemetry = ev.get("telemetry")
            elif run_with_tools:
                async for ev in pc_agent.stream_agent_chat(
                    server_url=llm_target["v1_url"],
                    model_id=model_id,
                    messages=llm_messages,
                    temperature=temperature,
                    max_tokens=max(max_tokens, 8192) if context_window_val >= 24576 else max_tokens,
                    reasoning_effort=llama_reasoning_effort if (reasoning_effort != "off" and llm_target["is_local_llama"]) else None,
                    allow_web_search=web_search_enabled,
                    access_level=agent_access_level,
                    context_window=context_window_val,
                    max_steps=pc_agent.MAX_AGENT_STEPS,
                    web_focus=is_web_focus,
                    extra_headers=llm_target["headers"],
                ):
                    ev_type = ev.get("type")
                    if ev_type == "reasoning":
                        if reasoning_effort != "off" and ev.get("text"):
                            collected_reasoning.append(ev["text"])
                            yield f"data: {json.dumps({'type': 'reasoning', 'delta': ev['text']})}\n\n"
                    elif ev_type == "content":
                        if ev.get("text"):
                            collected_content.append(ev["text"])
                            yield f"data: {json.dumps({'type': 'content', 'delta': ev['text']})}\n\n"
                    elif ev_type in ("tool_call", "tool_result", "tool_progress", "plan_steps"):
                        yield f"data: {json.dumps(ev)}\n\n"
                    elif ev_type == "agent_done":
                        collected_tool_events = ev.get("tool_events") or []
                        response_telemetry = ev.get("telemetry")
            else:
                payload: Dict[str, Any] = {
                    "model": model_id,
                    "messages": llm_messages,
                    "stream": True,
                    "stream_options": {"include_usage": True},
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                }
                if llm_target["is_local_llama"]:
                    payload["reasoning_effort"] = llama_reasoning_effort
                if chat_kwargs:
                    payload["chat_template_kwargs"] = chat_kwargs

                async with httpx.AsyncClient(timeout=180.0) as client:
                    stream_ctx = client.stream(
                        "POST",
                        f"{llm_target['v1_url']}/chat/completions",
                        json=payload,
                        headers=llm_target["headers"],
                    )
                    response = await stream_ctx.__aenter__()
                    if response.status_code in (400, 422) and isinstance(llm_messages[-1].get("content"), list):
                        await stream_ctx.__aexit__(None, None, None)
                        import vision_sidecar
                        extra_vis_blocks = []
                        if vision_sidecar.is_vision_sidecar_available():
                            for img in uploaded_image_entries:
                                if not img.get("vision_desc") and img.get("rel_path"):
                                    vdesc = await asyncio.to_thread(vision_sidecar.describe_image_sync, img["rel_path"], effective_prompt)
                                    if vdesc:
                                        img["vision_desc"] = vdesc
                                        extra_vis_blocks.append(f"[ANALISI VISIVA IMMAGINE (Qwen3-VL) per {img['name']}]:\n{vdesc}")
                        extra_vis_str = ("\n\n" + "\n\n".join(extra_vis_blocks)) if extra_vis_blocks else ""
                        fallback_msgs = list(llm_messages)
                        fallback_msgs[-1] = {
                            "role": "user",
                            "content": enriched_user_message + extra_vis_str + "\n[Nota di sistema: il modello attivo è solo testo — usa l'ANALISI VISIVA IMMAGINE (Qwen3-VL) e/o il TESTO ESTRATTO DALL'IMMAGINE (OCR) forniti sopra per rispondere con precisione su foto, paesaggi, oggetti e schermate.]",
                        }
                        payload["messages"] = fallback_msgs
                        stream_ctx = client.stream(
                            "POST",
                            f"{llm_target['v1_url']}/chat/completions",
                            json=payload,
                            headers=llm_target["headers"],
                        )
                        response = await stream_ctx.__aenter__()
                    try:
                        if response.status_code != 200:
                            err_text = await response.aread()
                            yield f"data: {json.dumps({'type': 'error', 'error': f'HTTP {response.status_code}: {err_text.decode()}'})}\n\n"
                            return

                        async for line in response.aiter_lines():
                            if not line:
                                continue
                            if line.startswith("data: "):
                                raw_data = line[6:].strip()
                                if raw_data == "[DONE]":
                                    break
                                try:
                                    chunk = json.loads(raw_data)
                                    timings = chunk.get("timings")
                                    if isinstance(timings, dict):
                                        if timings.get("predicted_n"):
                                            non_agent_comp_tokens = int(timings["predicted_n"])
                                        if timings.get("prompt_n"):
                                            non_agent_prompt_tokens = int(timings["prompt_n"])
                                        if timings.get("predicted_per_second"):
                                            non_agent_tps = round(float(timings["predicted_per_second"]), 1)
                                    usage = chunk.get("usage")
                                    if isinstance(usage, dict):
                                        if usage.get("completion_tokens") and non_agent_comp_tokens == 0:
                                            non_agent_comp_tokens = int(usage["completion_tokens"])
                                        if usage.get("prompt_tokens") and non_agent_prompt_tokens == 0:
                                            non_agent_prompt_tokens = int(usage["prompt_tokens"])

                                    choices = chunk.get("choices", [])
                                    if choices:
                                        delta = choices[0].get("delta", {})
                                        if reasoning_effort != "off":
                                            reasoning_piece = delta.get("reasoning_content")
                                            if reasoning_piece:
                                                if first_tok_t is None:
                                                    first_tok_t = round(time.perf_counter() - stream_start_t, 2)
                                                collected_reasoning.append(reasoning_piece)
                                                yield f"data: {json.dumps({'type': 'reasoning', 'delta': reasoning_piece})}\n\n"

                                        content_piece = delta.get("content")
                                        if content_piece:
                                            if first_tok_t is None:
                                                first_tok_t = round(time.perf_counter() - stream_start_t, 2)
                                            collected_content.append(content_piece)
                                            yield f"data: {json.dumps({'type': 'content', 'delta': content_piece})}\n\n"
                                except Exception:
                                    pass
                    finally:
                        await stream_ctx.__aexit__(None, None, None)

        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"

        finally:
            full_text = "".join(collected_content).strip()
            if reasoning_effort == "off":
                full_text = re.sub(r'<think>.*?</think>', '', full_text, flags=re.DOTALL).strip()
                full_reasoning = None
            else:
                full_reasoning = "".join(collected_reasoning).strip() if (collected_reasoning and reasoning_effort != "off") else None

            if response_telemetry is None:
                dur_s = round(max(0.05, time.perf_counter() - stream_start_t), 2)
                if non_agent_comp_tokens == 0:
                    est_chars = len(full_text) + len(full_reasoning or "")
                    non_agent_comp_tokens = max(1, est_chars // 4) if est_chars else 0
                tps_val = non_agent_tps if non_agent_tps is not None else round(non_agent_comp_tokens / max(0.1, dur_s), 1)
                response_telemetry = {
                    "duration_s": dur_s,
                    "ttft_s": first_tok_t,
                    "completion_tokens": non_agent_comp_tokens,
                    "prompt_tokens": non_agent_prompt_tokens,
                    "tokens_per_sec": tps_val,
                }

            if full_text or full_reasoning or collected_tool_events:
                add_message(
                    conv_id,
                    role="assistant",
                    content=full_text,
                    reasoning_content=full_reasoning,
                    model=model_id,
                    tool_events=collected_tool_events or None,
                    telemetry=response_telemetry,
                )
            yield f"data: {json.dumps({'type': 'done', 'content': full_text, 'reasoning': full_reasoning, 'tool_events': collected_tool_events, 'telemetry': response_telemetry, 'model': model_id})}\n\n"

            if memory_enabled and full_text and not is_worker_role():
                asyncio.create_task(
                    memory_manager.extract_and_store_memories_async(
                        conv_id=conv_id,
                        conv_title=conv.get("title") or "Chat",
                        project_id=proj_id,
                        project_name=proj_name,
                        user_message=req.message,
                        assistant_message=full_text,
                        server_url=llama_manager.server_url,
                        model_id=model_id,
                    )
                )

    return StreamingResponse(event_generator(), media_type="text/event-stream")

# --- SEZIONE MEDIA & GENERAZIONE IMMAGINI (MULTI-MODELLO: QWEN-IMAGE 2.1, FLUX, KREA) ---

class ImageGenerateRequest(BaseModel):
    prompt: str
    model_id: Optional[str] = "FLUX.2-klein-9B"
    aspect_ratio: Optional[str] = "1:1"
    steps: Optional[int] = None
    guidance: Optional[float] = None
    seed: Optional[int] = None
    input_image: Optional[str] = None
    denoise: Optional[float] = None
    lora: Optional[str] = None
    lora_scale: Optional[float] = None

@app.get("/api/media/models")
def api_get_media_models():
    """Elenco modelli di generazione immagini disponibili con stato cache locale."""
    return {"models": get_models_with_cache_status()}

class CustomImageModelRequest(BaseModel):
    repo_id: str
    est_gb: Optional[float] = 7.0
    arch: Optional[str] = "Diffusers"
    is_turbo: Optional[bool] = False

@app.post("/api/media/custom-models")
def api_register_custom_image_model(req: CustomImageModelRequest):
    if not req.repo_id or "/" not in req.repo_id:
        raise HTTPException(status_code=400, detail="Specifica un repository HF valido (es. org/modello).")
    return register_custom_image_model(
        repo_id=req.repo_id,
        est_gb=req.est_gb or 7.0,
        arch=req.arch or "Diffusers",
        is_turbo=bool(req.is_turbo),
    )

@app.get("/api/media/loras")
def api_get_media_loras():
    """Elenco file LoRA (.safetensors) scoperti localmente."""
    return {"loras": list_available_loras()}

@app.get("/api/media/status")
def api_get_media_status():
    """Stato in tempo reale della generazione o swap VRAM."""
    return get_job_status()

class EnhancePromptRequest(BaseModel):
    prompt: str
    target_model: Optional[str] = "generic"

@app.post("/api/media/enhance-prompt")
async def api_enhance_prompt(req: EnhancePromptRequest):
    """Espande e arricchisce un prompt semplice usando il server LLM locale (zero dipendenze ComfyUI)."""
    if not req.prompt or not req.prompt.strip():
        raise HTTPException(status_code=400, detail="Il prompt non può essere vuoto.")

    try:
        llama_url = await get_active_llama_url()
        payload = {
            "messages": [
                {"role": "system", "content": ENHANCER_SYSTEM_PROMPT},
                {"role": "user", "content": f"TARGET ENGINE: {req.target_model or 'qwen-image-2.1'}\nIDEA:\n{req.prompt.strip()}"},
            ],
            "temperature": 0.4,
            "max_tokens": 220,
            "stream": False,
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(f"{llama_url}/v1/chat/completions", json=payload)
            if resp.status_code == 200:
                raw = resp.json().get("choices", [{}])[0].get("message", {}).get("content", "")
                cleaned = strip_reasoning(raw)
                if cleaned:
                    return {"success": True, "enhanced_prompt": cleaned}
    except Exception as e:
        logger.debug(f"Enhance prompt via LLM non riuscito, uso fallback: {e}")

    return {
        "success": True,
        "enhanced_prompt": f"A photograph of {req.prompt.strip()}, natural lighting, 35mm lens, crisp focus, rich surface textures, balanced composition"
    }

@app.post("/api/media/cancel")
def api_cancel_media():
    """Annulla la generazione o il download in corso e resetta lo stato."""
    return cancel_media_job()

@app.post("/api/media/generate")
async def api_generate_image(req: ImageGenerateRequest):
    """Avvia la generazione o modifica di un'immagine con il modello selezionato."""
    if not req.prompt or not req.prompt.strip():
        raise HTTPException(status_code=400, detail="Il prompt non può essere vuoto.")
    res = await start_image_generation(
        prompt=req.prompt.strip(),
        model_id=req.model_id or "FLUX.2-klein-9B",
        aspect_ratio=req.aspect_ratio or "1:1",
        steps=req.steps,
        guidance=req.guidance,
        seed=req.seed,
        input_image=req.input_image,
        denoise=req.denoise,
        lora=req.lora,
        lora_scale=req.lora_scale,
    )
    return res

@app.get("/api/media/gallery")
def api_get_media_gallery():
    """Recupera la galleria delle immagini generate localmente."""
    return {"images": get_gallery_list()}

@app.delete("/api/media/gallery/{img_id}")
def api_delete_media_image(img_id: str):
    """Cancella un'immagine dalla galleria locale."""
    success = remove_gallery_item(img_id)
    if not success:
        raise HTTPException(status_code=404, detail="Immagine non trovata.")
    return {"success": True}

@app.get("/api/media/file/{filename}")
def api_serve_media_file(filename: str):
    """Serve il file immagine generato o di input in modo sicuro contro path traversal."""
    safe_name = os.path.basename(filename)
    if not safe_name or safe_name != filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Nome file non valido.")

    media_root = MEDIA_DIR.resolve()
    file_path = (MEDIA_DIR / safe_name).resolve()
    if not file_path.is_file():
        file_path = (MEDIA_DIR / "inputs" / safe_name).resolve()
    try:
        file_path.relative_to(media_root)
    except ValueError:
        raise HTTPException(status_code=403, detail="Accesso al percorso negato.")
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="File immagine non trovato.")
    return FileResponse(str(file_path))

ALLOWED_CONFIG_KEYS = {
    "primary_models_dir",
    "extra_models_dirs",
    "device",
    "enable_web_search",
    "allow_on_device_offload",
    "llama_server_url",
}

@app.get("/api/system/config")
def api_get_system_config():
    """Restituisce la configurazione di sistema e i percorsi modelli (redigendo eventuali secret)."""
    cfg = dict(load_config())
    if "api_token" in cfg and cfg["api_token"]:
        cfg["api_token"] = "***"
    return cfg

@app.post("/api/system/config")
def api_save_system_config(req: Dict[str, Any]):
    """Aggiorna esclusivamente le impostazioni sicure (cartelle modelli, device, search)."""
    cur = load_config()
    filtered = {k: v for k, v in req.items() if k in ALLOWED_CONFIG_KEYS}
    if not filtered:
        raise HTTPException(status_code=400, detail="Nessun campo modificabile valido specificato.")
    cur.update(filtered)
    save_config(cur)
    safe_cfg = dict(cur)
    if safe_cfg.get("api_token"):
        safe_cfg["api_token"] = "***"
    return {"success": True, "config": safe_cfg}

class DownloadGgufRequest(BaseModel):
    model_id: str
    repo_id: Optional[str] = None
    filename: Optional[str] = None
    size_gb: Optional[float] = None

@app.get("/api/models/discover")
async def api_discover_models(kind: str = "llm", q: str = "", sort: str = "recommended"):
    """Cerca i modelli piu scaricati su Hugging Face Hub e valuta il fit sul tuo hardware."""
    if kind not in ("llm", "image"):
        raise HTTPException(status_code=400, detail="Parametro kind deve essere 'llm' o 'image'.")
    gpu = get_gpu_status()
    cap_gb = max(4.0, (gpu.get("memory_total_mb") or 8192) / 1024.0)
    hw_name = gpu.get("name") or "Host System"
    try:
        return await asyncio.to_thread(
            search_hf_models,
            kind=kind,
            query=q,
            sort=sort,
            hw_capacity_gb=cap_gb,
            hw_name=hw_name,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Errore ricerca Hugging Face Hub: {e}")

@app.get("/api/models/catalog")
def api_gguf_catalog():
    """Catalogo LLM GGUF starter scaricabili con stato locale."""
    return {"catalog": get_gguf_catalog_with_status(), "download": get_gguf_download_status()}

@app.get("/api/models/download/status")
def api_gguf_download_status():
    return get_gguf_download_status()

@app.post("/api/models/download")
async def api_download_gguf(req: DownloadGgufRequest):
    cur = get_gguf_download_status()
    if cur.get("status") == "downloading":
        return {"started": False, "status": cur}
    asyncio.create_task(
        asyncio.to_thread(download_gguf_model, req.model_id, req.repo_id, req.filename, req.size_gb)
    )
    return {"started": True, "status": get_gguf_download_status()}

@app.get("/api/engines/llama/status")
def api_llama_engine_status():
    """Restituisce lo stato dell'eseguibile llama-server e dell'eventuale installazione automatica."""
    return get_llama_engine_status()

@app.post("/api/engines/llama/install")
async def api_install_llama_engine(force: bool = False):
    """Scarica e installa automaticamente i binari ufficiali di llama.cpp in ./bin/."""
    status = get_llama_engine_status()
    if status.get("status") in ("checking", "downloading", "extracting"):
        return {"started": False, "status": status}
    asyncio.create_task(asyncio.to_thread(install_llama_server, force))
    return {"started": True, "status": get_llama_engine_status()}

@app.get("/api/engines/media/status")
def api_media_engine_status():
    """Restituisce lo stato del Media Engine standalone PyTorch CUDA + Diffusers."""
    return get_media_engine_status()

@app.post("/api/engines/media/install")
async def api_install_media_engine(force: bool = False):
    """Installa automaticamente PyTorch CUDA + Diffusers in ./engines/media_venv."""
    status = get_media_engine_status()
    if status.get("status") in ("checking", "creating_env", "installing_torch", "installing_diffusers", "verifying"):
        return {"started": False, "status": status}
    asyncio.create_task(asyncio.to_thread(install_media_engine, force))
    return {"started": True, "status": get_media_engine_status()}

@app.get("/api/system/models-scan")
def api_scan_system_models():
    """Scansiona tutti i percorsi e restituisce i modelli trovati sul computer."""
    return scan_discovered_models()

@app.get("/api/search")
def api_search_web(q: str):
    """Esegue una ricerca web in tempo reale e restituisce i risultati formattati."""
    snippets = search_web(q, max_results=5)
    return {"query": q, "results": snippets}

# --- SEZIONE PROGETTI & WORKSPACE MULTI-DISPOSITIVO ---

class ProjectConnectRequest(BaseModel):
    path_or_url: str
    name: Optional[str] = None
    device_origin: Optional[str] = None

@app.get("/api/projects")
def api_list_projects(rescan: bool = False):
    """Restituisce tutti i progetti scoperti e registrati con telemetria di rete."""
    if rescan:
        projs = projects_manager.scan_and_sync_projects()
        try:
            memory_manager.index_all_projects_to_memory(force_scan=False)
        except Exception:
            pass
    else:
        projs = projects_manager.list_db_projects()
        if not projs:
            projs = projects_manager.scan_and_sync_projects()
            try:
                memory_manager.index_all_projects_to_memory(force_scan=False)
            except Exception:
                pass
        else:
            for p in projs:
                p_path = Path(p["path"])
                p["exists"] = p_path.is_dir() if p["type"] != "git" else True
                if p_path.is_dir():
                    p["git_info"] = projects_manager.get_git_details(p_path)
    network = projects_manager.get_network_device_status()
    return {"projects": projs, "count": len(projs), "network": network}

@app.post("/api/projects")
def api_connect_project(req: ProjectConnectRequest):
    """Registra un nuovo percorso di progetto o repository Git."""
    try:
        proj = projects_manager.register_custom_project(
            path_or_url=req.path_or_url,
            custom_name=req.name,
            device_origin=req.device_origin
        )
        try:
            memory_manager.index_all_projects_to_memory(force_scan=False)
        except Exception:
            pass
        return {"success": True, "project": proj}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.delete("/api/projects/{project_id}")
def api_delete_project(project_id: str):
    """Rimuove un progetto dal database."""
    success = projects_manager.delete_db_project(project_id)
    if not success:
        raise HTTPException(status_code=404, detail="Progetto non trovato")
    return {"success": True}

@app.post("/api/projects/{project_id}/favorite")
def api_toggle_favorite_project(project_id: str):
    """Mette o toglie il segnalibro preferito al progetto."""
    res = projects_manager.toggle_project_favorite(project_id)
    if res is None:
        raise HTTPException(status_code=404, detail="Progetto non trovato")
    return {"success": True, "is_favorite": res}

@app.get("/api/projects/{project_id}/tree")
def api_get_project_tree(project_id: str, depth: int = 3):
    """Restituisce l'albero gerarchico dei file del progetto."""
    try:
        tree = projects_manager.get_project_file_tree(project_id=project_id, max_depth=depth)
        return tree
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))

@app.get("/api/projects/{project_id}/file")
def api_read_project_file(project_id: str, path: str):
    """Legge il contenuto di un file di progetto in modo sicuro."""
    try:
        file_data = projects_manager.read_project_file_content(project_id=project_id, rel_path=path)
        return file_data
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))

@app.post("/api/projects/{project_id}/chat")
def api_start_project_chat(project_id: str):
    """Inizializza una nuova sessione di chat con l'agente di coding, iniettando l'intero contesto del progetto."""
    context_summary = projects_manager.build_project_context_summary(project_id)
    proj = projects_manager.get_db_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Progetto non trovato")
    
    conv_title = f"Progetto: {proj['name']}"
    conv = create_conversation(title=conv_title, project_id=proj["id"])
    
    add_message(
        conv_id=conv["id"],
        role="assistant",
        content=(
            f"📂 **Workspace Connesso:** `{proj['name']}`\n\n"
            f"📍 **Percorso:** `{proj['path']}`\n"
            f"🛠️ **Stack Tecnologico:** {', '.join(proj.get('tech_stack', []))}\n"
            f"💻 **Origine:** {proj.get('device_origin', 'Host')}\n\n"
            "Ho indicizzato l'architettura e i file di questo progetto. Sono a tua disposizione per scrivere codice, analizzare l'architettura, fare reverse engineering o effettuare debug!"
        ),
        model=conv.get("model")
    )
    
    return {
        "conversation_id": conv["id"],
        "title": conv_title,
        "project": proj,
        "context_summary": context_summary
    }

@app.get("/api/system/network")
def api_get_system_network():
    """Restituisce le coordinate di rete per connettere altri dispositivi (LAN / Tailscale)."""
    return projects_manager.get_network_device_status()

# --- SEZIONE COMMUNITY MESH RELAY, WORKER ISOLATO & COMPUTE POINTS (PHASE 6 STEP 1) ---

class MeshWorkerStartRequest(BaseModel):
    relay_url: str = "ws://127.0.0.1:8000/ws/mesh/worker"
    worker_mode: Optional[str] = "auto"

class MeshRelayForwardRequest(BaseModel):
    requester_id: str
    requester_pub_b64: str
    kind: str
    target_peer_id: Optional[str] = None
    envelope: Dict[str, str]

class MeshDispatchRequest(BaseModel):
    kind: str = "llm_chat"
    payload: Dict[str, Any]
    target_peer_id: Optional[str] = None
    relay_http_url: Optional[str] = None

@app.websocket("/ws/mesh/worker")
async def ws_mesh_worker(websocket: WebSocket):
    """Tunnel inverso WebSocket per registrare nodi Worker dietro NAT domestico."""
    await mesh_hub.handle_worker_websocket(websocket)

@app.get("/api/mesh/status")
def api_mesh_status():
    ws_stat = mesh_worker.status()
    ledger = mesh_hub.ledger.get_node_stats(mesh_worker.node_id) if not is_worker_role() else None
    return {
        "worker": ws_stat,
        "ledger": ledger,
        "peers_online": len(mesh_hub.peers),
    }

@app.get("/api/mesh/peers")
def api_mesh_peers():
    return {"peers": mesh_hub.list_peers()}

@app.post("/api/mesh/worker/start")
async def api_mesh_worker_start(req: MeshWorkerStartRequest):
    return {"success": True, "worker": mesh_worker.start(req.relay_url, req.worker_mode)}

@app.post("/api/mesh/worker/stop")
def api_mesh_worker_stop():
    return {"success": True, "worker": mesh_worker.stop()}

@app.post("/api/mesh/relay/forward")
async def api_mesh_relay_forward(req: MeshRelayForwardRequest):
    try:
        return await mesh_hub.forward_encrypted_job(
            requester_id=req.requester_id,
            requester_pub_b64=req.requester_pub_b64,
            kind=req.kind,
            envelope=req.envelope,
            target_peer_id=req.target_peer_id,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/mesh/dispatch")
async def api_mesh_dispatch(req: MeshDispatchRequest):
    try:
        return await dispatch_mesh_job_e2ee(
            kind=req.kind,
            payload=req.payload,
            target_peer_id=req.target_peer_id,
            relay_http_url=req.relay_http_url,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

APK_FILE_PATH = Path(__file__).parent.parent / "omnilocal-ai.apk"
if not APK_FILE_PATH.is_file():
    APK_FILE_PATH = Path(__file__).parent.parent / "unsloth-phone.apk"

@app.get("/api/download-apk")
@app.get("/omnilocal-ai.apk")
def api_download_apk():
    if APK_FILE_PATH.is_file():
        return FileResponse(
            str(APK_FILE_PATH),
            filename="omnilocal-ai.apk",
            media_type="application/vnd.android.package-archive"
        )
    raise HTTPException(status_code=404, detail="File APK non trovato.")

# Monta la cartella frontend se compilata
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
