"""Router: gestione modelli LLM (attivo/load/unload/list), catalogo GGUF, download e engine."""
import asyncio
import logging
import os
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from llama_manager import llama_manager
from config import (
    get_llm_download_targets,
    get_python_executable,
    load_config,
    register_model_dir,
    save_config,
    scan_discovered_models,
    validate_download_dir,
)
from database import get_settings, save_settings
import smart_router
from llm_providers import detect_strata_instances
from model_hub import get_hf_repo_detail, list_hf_repo_files, search_hf_models
from llama_bootstrap import (
    cancel_gguf_download,
    download_gguf_model,
    get_gguf_catalog_with_status,
    get_gguf_download_status,
    get_llama_engine_status,
    install_llama_server,
)
from media_bootstrap import get_media_engine_status, install_media_engine
import pro_bridge
from qwen_omni_engine import qwen_omni_manager
from server_core import ensure_llama_server, get_gpu_status

logger = logging.getLogger("omnilocal")
router = APIRouter()

class LoadModelRequest(BaseModel):
    model_id: str
    model_path: Optional[str] = None
    ctx_size: Optional[int] = None

@router.get("/api/models/active")
async def api_get_active_model():
    return llama_manager.get_status()

@router.post("/api/models/load")
async def api_load_model(req: LoadModelRequest):
    """Carica o commuta dinamicamente un modello nella VRAM della GPU."""
    qwen_omni_manager.unload_if_active()
    _media_mod = pro_bridge.optional_import("media_engine")
    if _media_mod is not None and hasattr(_media_mod, "evict_media_for_chat"):
        _media_mod.evict_media_for_chat()
    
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

    success = llama_manager.start_model(
        model_path=target_path,
        mmproj_path=target_mmproj,
        ctx_size=req.ctx_size,
        n_gpu_layers=99
    )

    if not success:
        raise HTTPException(status_code=500, detail=llama_manager.status_message)

    save_settings({"llm_provider": "local", "default_chat_model": Path(target_path).name})

    return {
        "success": True,
        "status": llama_manager.status,
        "message": llama_manager.status_message,
        "model_name": Path(target_path).stem,
        "model_path": target_path
    }

_EXTERNAL_GPU_ENGINE_NAMES = {
    "strata.exe",
    "llama-server.exe",
    "ollama.exe",
    "ollama_llama_server.exe",
    "ninfer.exe",
    "ninfer-v100.exe",
}


def _stop_external_gpu_engines() -> list[str]:
    """Termina solo processi motore LLM esterni noti che occupano VRAM (mai processi di sistema)."""
    import os
    import subprocess

    freed: list[str] = []
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        res = subprocess.run(
            ["nvidia-smi", "--query-compute-apps=pid,process_name", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=creationflags,
        )
        if res.returncode != 0:
            return freed
        own_pid = os.getpid()
        seen_pids: set[int] = set()
        for line in (res.stdout or "").splitlines():
            parts = [p.strip() for p in line.split(",", 1)]
            if len(parts) != 2 or not parts[0].isdigit():
                continue
            pid = int(parts[0])
            pname = parts[1]
            if pid == own_pid or pid in seen_pids:
                continue
            seen_pids.add(pid)
            base = os.path.basename(pname).lower()
            if base in _EXTERNAL_GPU_ENGINE_NAMES:
                try:
                    subprocess.run(
                        ["taskkill", "/PID", str(pid), "/F"],
                        capture_output=True,
                        text=True,
                        timeout=5,
                        creationflags=creationflags,
                    )
                    freed.append(f"{os.path.basename(pname)} (PID {pid})")
                except Exception:
                    pass
    except Exception:
        pass
    return freed


@router.post("/api/models/unload")
async def api_unload_model(include_external: bool = False):
    llama_manager.stop_model()
    qwen_omni_manager.unload_if_active()
    try:
        from qwen3_tts_engine import qwen3_tts_manager
        qwen3_tts_manager.unload()
    except Exception:
        pass
    freed_external = _stop_external_gpu_engines() if include_external else []
    msg = (
        f"VRAM liberata (chiusi anche motori esterni: {', '.join(freed_external)})"
        if freed_external
        else "Tutti i modelli OmniLocal scaricati dalla VRAM della GPU"
    )
    return {"success": True, "freed_external": freed_external, "message": msg}


@router.get("/api/models")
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

class DownloadGgufRequest(BaseModel):
    model_id: str
    repo_id: Optional[str] = None
    filename: Optional[str] = None
    size_gb: Optional[float] = None
    revision: Optional[str] = "main"
    extra_files: Optional[List[str]] = None
    dest_dir: Optional[str] = None


class DownloadDirRequest(BaseModel):
    dest_dir: str

@router.get("/api/models/discover")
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

@router.get("/api/models/hub/files")
async def api_hub_repo_files(repo_id: str, revision: str = "main"):
    """Elenca tutte le quantizzazioni e i file vision/LoRA di un repo HF (anche su branch custom)."""
    gpu = get_gpu_status()
    cap_gb = max(4.0, (gpu.get("memory_total_mb") or 8192) / 1024.0)
    try:
        return await asyncio.to_thread(list_hf_repo_files, repo_id, revision, cap_gb)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Errore ispezione repository HF: {e}")

@router.get("/api/models/hub/detail")
async def api_hub_repo_detail(repo_id: str, revision: str = "main"):
    """Restituisce README, metadati, branch e tabella completa delle quantizzazioni di un modello HF."""
    gpu = get_gpu_status()
    cap_gb = max(4.0, (gpu.get("memory_total_mb") or 8192) / 1024.0)
    try:
        return await asyncio.to_thread(get_hf_repo_detail, repo_id, revision, cap_gb)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Errore caricamento scheda modello HF: {e}")

@router.get("/api/models/catalog")
def api_gguf_catalog():
    """Catalogo LLM GGUF starter scaricabili con stato locale e cartelle destinazione."""
    targets = get_llm_download_targets()
    return {
        "catalog": get_gguf_catalog_with_status(),
        "download": get_gguf_download_status(),
        "download_dir": targets["default_dir"],
        "download_targets": targets["candidates"],
    }

class SmartRouteRequest(BaseModel):
    message: str
    has_images: Optional[bool] = False

@router.post("/api/smart-route")
def api_smart_route(req: SmartRouteRequest):
    """Fase 5.1: anteprima del routing intelligente richiesta -> modello.
    Classifica la richiesta (vision/codice/contesto lungo/veloce) e propone
    il modello piu' adatto dall'elenco locale scoperto."""
    if not (req.message or "").strip():
        raise HTTPException(status_code=400, detail="Il messaggio non può essere vuoto.")
    models = []
    try:
        scanned = scan_discovered_models()
        healthy = llama_manager.check_health()
        active_path = None
        if healthy and llama_manager.current_model_info:
            active_path = llama_manager.current_model_info.get("path")
        for lm in scanned.get("llm_models", []):
            name = str(lm.get("name", ""))
            if any(k in name.lower() for k in ("mmproj", "dflash", "dspark", "flux", "wan2.", "wan2_", "umt5", "t5xxl")):
                continue
            models.append({
                "id": lm.get("path", ""),
                "name": name.replace(".gguf", ""),
                "active": bool(active_path and active_path == lm.get("path")),
                "vram_mb": int(float(lm.get("size_gb", 4) or 4) * 1024),
                "context_tokens": int(get_settings().get("context_window", 51200) or 51200),
            })
    except Exception as e:
        logger.warning(f"Smart route: scansione modelli fallita: {e}")
    current = ""
    try:
        if llama_manager.current_model_info:
            current = str(llama_manager.current_model_info.get("path") or "")
    except Exception:
        pass
    result = smart_router.route_query(
        req.message,
        models=models,
        has_images=bool(req.has_images),
        strata_instances=detect_strata_instances(),
        current_model_id=current,
    )
    result["available_models"] = [m["name"] for m in models]
    return result

@router.get("/api/models/download/status")
def api_gguf_download_status():
    return get_gguf_download_status()


@router.post("/api/models/download/cancel")
def api_cancel_gguf_download():
    return {"success": True, "status": cancel_gguf_download()}


@router.get("/api/models/download/dirs")
def api_get_download_dirs():
    return get_llm_download_targets()


@router.post("/api/models/download/dirs")
def api_set_download_dir(req: DownloadDirRequest):
    try:
        resolved = validate_download_dir(req.dest_dir)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    resolved.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    cfg["llm_download_dir"] = str(resolved)
    save_config(cfg)
    register_model_dir(resolved)
    return {"success": True, **get_llm_download_targets()}


@router.post("/api/models/download")
async def api_download_gguf(req: DownloadGgufRequest):
    if req.dest_dir:
        try:
            validate_download_dir(req.dest_dir)
        except ValueError as ve:
            raise HTTPException(status_code=400, detail=str(ve))
    cur = get_gguf_download_status()
    if cur.get("status") == "downloading":
        return {"started": False, "status": cur}
    asyncio.create_task(
        asyncio.to_thread(
            download_gguf_model,
            req.model_id,
            req.repo_id,
            req.filename,
            req.size_gb,
            req.revision,
            req.extra_files,
            req.dest_dir,
        )
    )
    return {"started": True, "status": get_gguf_download_status()}

@router.get("/api/engines/llama/status")
def api_llama_engine_status():
    """Restituisce lo stato dell'eseguibile llama-server e dell'eventuale installazione automatica."""
    return get_llama_engine_status()

@router.post("/api/engines/llama/install")
async def api_install_llama_engine(force: bool = False):
    """Scarica e installa automaticamente i binari ufficiali di llama.cpp in ./bin/."""
    status = get_llama_engine_status()
    if status.get("status") in ("checking", "downloading", "extracting"):
        return {"started": False, "status": status}
    asyncio.create_task(asyncio.to_thread(install_llama_server, force))
    return {"started": True, "status": get_llama_engine_status()}

@router.get("/api/engines/media/status")
def api_media_engine_status():
    """Restituisce lo stato del Media Engine standalone PyTorch CUDA + Diffusers."""
    return get_media_engine_status()

@router.post("/api/engines/media/install")
async def api_install_media_engine(force: bool = False):
    """Installa automaticamente PyTorch CUDA + Diffusers in ./engines/media_venv."""
    status = get_media_engine_status()
    if status.get("status") in ("checking", "creating_env", "installing_torch", "installing_diffusers", "verifying"):
        return {"started": False, "status": status}
    asyncio.create_task(asyncio.to_thread(install_media_engine, force))
    return {"started": True, "status": get_media_engine_status()}

