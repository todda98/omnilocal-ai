"""Motore di generazione immagini locale (Diffusers standalone).

Nota multi-processo server:
Lo stato del job GPU attivo e il registro di consultazione per ``job_id``
vivono nella memoria del processo (un solo job GPU attivo per host).
Con piu' processi server (es. ``uvicorn --workers > 1``), ogni worker
avrebbe un registro separato e ``GET /api/media/jobs/{job_id}`` o
``POST /api/media/cancel`` potrebbero non trovare il job avviato su un
altro processo: eseguire il backend con un singolo worker (``--workers 1``)
oppure usare instradamento sticky verso lo stesso processo.
"""
import asyncio
from collections import OrderedDict
import os
import re
import sys
import time
import uuid
import json
import logging
import subprocess
from pathlib import Path
from typing import Awaitable, Callable, Dict, Any, List, Optional

from database import save_media_image, list_media_gallery, delete_media_image

logger = logging.getLogger("media_engine")

MEDIA_DIR = Path(__file__).parent / "media"
MEDIA_DIR.mkdir(parents=True, exist_ok=True)
INPUTS_DIR = MEDIA_DIR / "inputs"
INPUTS_DIR.mkdir(parents=True, exist_ok=True)

import base64

def resolve_or_save_input_image(input_img: Optional[str]) -> Optional[str]:
    """Risolve un'immagine di partenza (base64 data URL, path assoluto o file relativo in media)."""
    if not input_img or not str(input_img).strip():
        return None
    input_str = str(input_img).strip()

    # 1. Se è un percorso assoluto già interno a MEDIA_DIR / INPUTS_DIR
    if os.path.isabs(input_str) and os.path.isfile(input_str):
        try:
            resolved = Path(input_str).resolve()
            resolved.relative_to(MEDIA_DIR.resolve())
            return str(resolved)
        except ValueError:
            return None

    # 2. Se è un nome file o URL relativo /api/media/file/xxx.png
    clean_name = input_str.split("/")[-1]
    candidate = MEDIA_DIR / clean_name
    if candidate.is_file():
        return str(candidate)

    candidate_input = INPUTS_DIR / clean_name
    if candidate_input.is_file():
        return str(candidate_input)

    # 3. Se è un data URL in base64: data:image/png;base64,....
    if input_str.startswith("data:image"):
        try:
            parts = input_str.split(",", 1)
            if len(parts) == 2:
                header, b64data = parts
                ext = "png"
                if "jpeg" in header or "jpg" in header:
                    ext = "jpg"
                elif "webp" in header:
                    ext = "webp"
                fname = f"input_{int(time.time())}_{uuid.uuid4().hex[:6]}.{ext}"
                target_path = INPUTS_DIR / fname
                with open(target_path, "wb") as f:
                    f.write(base64.b64decode(b64data))
                return str(target_path)
        except Exception as e:
            logger.error(f"Errore decodifica base64 immagine input: {e}")
            return None

    return None

try:
    from config import load_config, get_all_models_dirs, get_python_executable, scan_discovered_models
    from media_bootstrap import (
        is_media_engine_installed,
        install_media_engine,
        get_media_venv_python,
        is_hf_snapshot_healthy,
        find_local_checkpoint,
        detect_checkpoint_architecture,
    )
    app_config = load_config()
except Exception:
    app_config = {}

DIRECT_ENGINE_SCRIPT = Path(__file__).parent / "direct_engine.py"

_MODEL_HF_REPOS = {
    "qwen-image-2.1-turbo": ("unsloth/Qwen-Image-2.1", 16.7, ["qwen_image_2.1_turbo_int8_convrot.safetensors"], ["qwen3vl_8b_int8_convrot.safetensors"], []),
    "qwen-image-2.1": ("unsloth/Qwen-Image-2.1", 16.7, ["qwen_image_2.1_int8_convrot.safetensors"], ["qwen3vl_8b_int8_convrot.safetensors"], []),
    "z-image": ("Tongyi-MAI/Z-Image-Turbo", 19.2, ["z_image_turbo_bf16.safetensors"], ["qwen_3_4b.safetensors"], ["ae.safetensors"]),
    "sdxl-turbo": ("stabilityai/sdxl-turbo", 6.9, [], [], []),
    "sdxl": ("stabilityai/stable-diffusion-xl-base-1.0", 6.9, [], [], []),
    "flux": ("unsloth/FLUX.2-klein-9B", 32.3, ["flux-2-klein-9b.safetensors"], [], []),
}

_SINGLE_FILE_CHECKPOINTS = {
    "realistic": (["Realistic_Vision_V5.1_fp16.safetensors", "Realistic_Vision_V5.1.safetensors"], 2.0),
}


def _find_hf_snapshot_stats(
    hf_repo: str,
    local_tr_files: Optional[List[str]] = None,
    local_te_files: Optional[List[str]] = None,
    local_vae_files: Optional[List[str]] = None,
) -> Optional[float]:
    """Restituisce i GB occupati dallo snapshot Diffusers integro (o ibrido locale su disco), oppure None."""
    hub_folder = f"models--{hf_repo.replace('/', '--')}"
    try:
        search_dirs = list(get_all_models_dirs())
    except Exception:
        search_dirs = []

    hf_home = os.environ.get("HF_HOME")
    if hf_home:
        search_dirs.append(Path(hf_home) / "hub")
    home = Path.home()
    search_dirs.append(home / ".cache" / "huggingface" / "hub")

    local_tr = find_local_checkpoint(local_tr_files, search_dirs) if local_tr_files else None
    local_te = find_local_checkpoint(local_te_files, search_dirs) if local_te_files else None
    local_vae = find_local_checkpoint(local_vae_files, search_dirs, min_size_mb=50) if local_vae_files else None

    if local_tr is not None and local_te is not None and local_vae is not None:
        return round((local_tr.stat().st_size + local_te.stat().st_size + local_vae.stat().st_size) / (1024 ** 3), 1)

    seen = set()
    for base in search_dirs:
        bstr = str(base)
        if bstr in seen or not base.is_dir():
            continue
        seen.add(bstr)
        snaps = base / hub_folder / "snapshots"
        if not snaps.is_dir():
            continue
        for snap in sorted(snaps.iterdir(), reverse=True):
            full_ok = is_hf_snapshot_healthy(snap, require_transformer=True, require_text_encoder=True, require_vae=True)
            hybrid_ok = is_hf_snapshot_healthy(
                snap,
                require_transformer=(local_tr is None),
                require_text_encoder=(local_te is None),
                require_vae=(local_vae is None),
            )
            if not (full_ok or hybrid_ok):
                continue
            if full_ok:
                weight_bytes = sum(f.stat().st_size for pat in ("*.safetensors", "*.bin") for f in snap.rglob(pat))
            else:
                weight_bytes = 0
                if local_vae is not None:
                    weight_bytes += local_vae.stat().st_size
                elif (snap / "vae").is_dir():
                    weight_bytes += sum(f.stat().st_size for pat in ("*.safetensors", "*.bin") for f in (snap / "vae").rglob(pat))
                if local_tr is not None:
                    weight_bytes += local_tr.stat().st_size
                else:
                    bb = "unet" if ((snap / "unet").is_dir() and not (snap / "transformer").is_dir()) else "transformer"
                    if (snap / bb).is_dir():
                        weight_bytes += sum(f.stat().st_size for pat in ("*.safetensors", "*.bin") for f in (snap / bb).rglob(pat))
                if local_te is not None:
                    weight_bytes += local_te.stat().st_size
                elif (snap / "text_encoder").is_dir():
                    weight_bytes += sum(f.stat().st_size for pat in ("*.safetensors", "*.bin") for f in (snap / "text_encoder").rglob(pat))
            if weight_bytes > 50 * 1024 * 1024:
                return round(weight_bytes / (1024 ** 3), 1)
    return None


def get_model_cache_info(repo_id: str) -> Dict[str, Any]:
    """Calcola con precisione se lo snapshot Diffusers integro o checkpoint locale e' presente."""
    clean_id = repo_id.lower().replace("unsloth/", "").replace("models--", "")

    for key, (fnames, est_gb) in _SINGLE_FILE_CHECKPOINTS.items():
        if key in clean_id:
            try:
                search_dirs = list(get_all_models_dirs())
            except Exception:
                search_dirs = []
            ckpt = find_local_checkpoint(fnames, search_dirs)
            if ckpt is not None:
                gb = round(ckpt.stat().st_size / (1024 ** 3), 1)
                return {"is_cached": True, "cached_gb": gb, "total_gb": gb, "pct": 100}
            return {"is_cached": False, "cached_gb": 0, "total_gb": est_gb, "pct": 0}

    for key, (hf_repo, est_gb, local_tr_files, local_te_files, local_vae_files) in _MODEL_HF_REPOS.items():
        if key in clean_id:
            cached_gb = _find_hf_snapshot_stats(
                hf_repo,
                local_tr_files=local_tr_files,
                local_te_files=local_te_files,
                local_vae_files=local_vae_files,
            )
            if cached_gb is not None:
                return {"is_cached": True, "cached_gb": cached_gb, "total_gb": cached_gb, "pct": 100}
            return {"is_cached": False, "cached_gb": 0, "total_gb": est_gb, "pct": 0}

    if "/" in repo_id:
        cached_gb = _find_hf_snapshot_stats(repo_id)
        if cached_gb is not None:
            return {"is_cached": True, "cached_gb": cached_gb, "total_gb": cached_gb, "pct": 100}

    return {"is_cached": False, "cached_gb": 0, "total_gb": 16.0, "pct": 0}

def check_model_cached(repo_id: str) -> bool:
    return get_model_cache_info(repo_id)["is_cached"]

# Catalogo modelli immagini (100% Diffusers standalone)
AVAILABLE_IMAGE_MODELS = [
    {
        "id": "FLUX.2-klein-9B",
        "aliases": ["unsloth/FLUX.2-klein-9B", "flux.2-klein"],
        "name": "FLUX.2 Klein 9B (Flagship 4-Step)",
        "badge": "Fotorealismo 1024px (4 Step)",
        "family": "flux.2-klein",
        "description": "Distillazione Black Forest Labs FLUX.2 Klein 9B (BF16) eseguita nativamente con Flux2KleinPipeline + Qwen3 8B in Diffusers CUDA. Qualità da studio fotografico e editing in 4 passi.",
        "vram_mb": 19000,
        "default_steps": 4,
        "default_guidance": 1.0,
        "recommended": True,
        "tags": ["FLUX.2 9B", "4-Step", "BF16", "Pronto in locale"]
    },
    {
        "id": "Z-Image-Turbo",
        "aliases": ["Tongyi-MAI/Z-Image-Turbo", "z-image-turbo", "z_image_turbo"],
        "name": "Z-Image Turbo (Alibaba 8-Step)",
        "badge": "Fotorealismo Veloce 1024px (8 Step)",
        "family": "z-image",
        "description": "Modello Alibaba Tongyi-MAI Z-Image Turbo eseguito nativamente con ZImagePipeline + Qwen3 4B in Diffusers CUDA (supporta sia i pesi locali su disco sia il download pubblico da Hugging Face).",
        "vram_mb": 12000,
        "default_steps": 8,
        "default_guidance": 0.0,
        "recommended": False,
        "tags": ["Z-Image", "8-Step", "BF16", "Qwen3 4B"]
    },
    {
        "id": "SDXL-Turbo",
        "aliases": ["stabilityai/sdxl-turbo", "sdxl-turbo"],
        "name": "SDXL Turbo (Ultra-Leggero 4-Step)",
        "badge": "Universale Low-VRAM (6-8 GB)",
        "family": "sdxl-turbo",
        "description": "StabilityAI SDXL Turbo nativo in Hugging Face Diffusers FP16 (~6.9 GB). Ideale per qualsiasi PC con 6-8 GB di VRAM o CPU offload in 4 passi.",
        "vram_mb": 6900,
        "default_steps": 4,
        "default_guidance": 0.0,
        "recommended": False,
        "tags": ["SDXL Turbo", "Low VRAM", "4-Step", "Universale"]
    },
    {
        "id": "Realistic-Vision-V5.1",
        "aliases": ["SG161222/Realistic_Vision_V5.1_noVAE", "realistic-vision-v5.1", "sd15"],
        "name": "Realistic Vision V5.1 (Anteprima 2s)",
        "badge": "Anteprima Rapida 512px (FP16)",
        "family": "sd15",
        "description": "Checkpoint leggero SD 1.5 FP16 (~2.0 GB) con DPM++ 2M Karras e VAE FP32. Utile per bozze velocissime in 2 secondi su qualsiasi GPU.",
        "vram_mb": 3500,
        "default_steps": 24,
        "default_guidance": 6.5,
        "recommended": False,
        "tags": ["Anteprima 2s", "Diffusers CUDA", "FP16", "512px"]
    },
    {
        "id": "Qwen-Image-2.1-Turbo",
        "aliases": ["qwen-image-2.1-turbo", "qwen_image_2.1_turbo"],
        "name": "Qwen-Image 2.1 Turbo (8-Step)",
        "badge": "ConvRot Locale 1024px (8 Step)",
        "family": "qwen-image-2.1",
        "description": "Qwen-Image 2.1 Turbo caricato direttamente dai pesi locali INT8 ConvRot + Qwen3-VL 8B senza ComfyUI (zero download). Fotorealismo e editing in 8 passi.",
        "vram_mb": 16000,
        "default_steps": 8,
        "default_guidance": 1.0,
        "recommended": False,
        "tags": ["Qwen 2.1 Turbo", "INT8 ConvRot", "8-Step", "Pronto in locale"]
    },
    {
        "id": "Qwen-Image-2.1",
        "aliases": ["unsloth/Qwen-Image-2.1", "qwen-image-2.1"],
        "name": "Qwen-Image 2.1",
        "badge": "ConvRot Locale 1024px (28 Step)",
        "family": "qwen-image-2.1",
        "description": "Modello Alibaba Qwen 2.1 caricato direttamente dai tuoi pesi locali INT8 ConvRot + Qwen3-VL 8B in Diffusers CUDA (zero ComfyUI, zero download). Fotorealismo, testo e editing multimodale.",
        "vram_mb": 16000,
        "default_steps": 28,
        "default_guidance": 4.0,
        "recommended": False,
        "tags": ["Qwen 2.1", "INT8 ConvRot", "Fotorealismo", "Pronto in locale"]
    }
]

# Task asincrono attivo e processo figlio
_active_async_task: Optional[asyncio.Task] = None
_active_subprocess: Optional[asyncio.subprocess.Process] = None
_active_job_id: Optional[str] = None

# Retention limitata per i job completati/annullati/scaduti (evita crescita infinita in memoria)
JOB_HISTORY_MAX_ITEMS = 64
JOB_HISTORY_TTL_SECONDS = 1800.0
ACTIVE_JOB_STATUSES = ("swapping_vram", "downloading", "loading_model", "generating")
TERMINAL_JOB_STATUSES = ("done", "error", "cancelled", "timed_out")


def _make_idle_job_dict(message: str = "") -> Dict[str, Any]:
    return {
        "job_id": None,
        "status": "idle",
        "progress_pct": 0,
        "message": message,
        "model_id": None,
        "model_name": None,
        "prompt": "",
        "result": None,
        "error": None,
        "started_at": None,
        "finished_at": None,
        "logs": [],
        "download_info": None,
        "step_info": None,
    }


class _MediaJobRecord:
    """Oggetto di stato e completamento isolato per una singola richiesta di generazione."""

    def __init__(self, job_id: str, state: Dict[str, Any]):
        self.job_id = job_id
        self.state: Dict[str, Any] = state
        self.done_event = asyncio.Event()
        self.created_at: float = time.monotonic()
        self.finished_at: Optional[float] = None
        self.task: Optional[asyncio.Task] = None
        self.subprocess: Optional[asyncio.subprocess.Process] = None

    def is_terminal(self) -> bool:
        return self.state.get("status") in TERMINAL_JOB_STATUSES

    def finish(
        self,
        status: str,
        *,
        message: Optional[str] = None,
        result: Any = None,
        error: Optional[str] = None,
        progress_pct: Optional[int] = None,
        extra: Optional[Dict[str, Any]] = None,
    ) -> bool:
        if self.is_terminal():
            return False
        self.state["status"] = status
        if progress_pct is not None:
            self.state["progress_pct"] = progress_pct
        if message is not None:
            self.state["message"] = message
        if result is not None:
            self.state["result"] = result
        if error is not None:
            self.state["error"] = error
        if extra:
            self.state.update(extra)
        self.finished_at = time.monotonic()
        self.state["finished_at"] = time.time()
        # Rilascia riferimenti a task/processo al completamento.
        self.task = None
        self.subprocess = None
        self.done_event.set()
        return True

    def snapshot(self) -> Dict[str, Any]:
        snap = dict(self.state)
        if isinstance(snap.get("logs"), list):
            snap["logs"] = list(snap["logs"])
        if isinstance(snap.get("result"), dict):
            snap["result"] = dict(snap["result"])
        return snap


_job_registry: "OrderedDict[str, _MediaJobRecord]" = OrderedDict()

# Stato in memoria del processo di generazione attuale (mantenuto per retrocompatibilita' UI/API)
current_job: Dict[str, Any] = _make_idle_job_dict()


def _prune_job_registry(now: Optional[float] = None) -> None:
    """Applica retention limitata (TTL + cap massimo) ai soli job terminali."""
    t_now = time.monotonic() if now is None else now
    expired = [
        jid
        for jid, rec in _job_registry.items()
        if rec.is_terminal()
        and rec.finished_at is not None
        and (t_now - rec.finished_at) > JOB_HISTORY_TTL_SECONDS
    ]
    for jid in expired:
        _job_registry.pop(jid, None)

    max_items = max(1, int(JOB_HISTORY_MAX_ITEMS))
    if len(_job_registry) > max_items:
        for jid in list(_job_registry.keys()):
            if len(_job_registry) <= max_items:
                break
            rec = _job_registry.get(jid)
            if rec is not None and rec.is_terminal():
                _job_registry.pop(jid, None)


def _is_active_job(job_id: Optional[str]) -> bool:
    if not job_id or _active_job_id != job_id:
        return False
    rec = _job_registry.get(job_id)
    return rec is not None and not rec.is_terminal()


def _sync_current_job_from_record(rec: _MediaJobRecord) -> None:
    global current_job
    current_job = rec.snapshot()


def _update_job_fields(job_id: Optional[str], **fields: Any) -> bool:
    """Aggiorna i campi del job solo se corrisponde al job attivo e non e' terminale."""
    if not job_id:
        return False
    rec = _job_registry.get(job_id)
    if rec is None or rec.is_terminal() or _active_job_id != job_id:
        return False
    rec.state.update(fields)
    _sync_current_job_from_record(rec)
    return True


def _finish_job(
    job_id: Optional[str],
    status: str,
    *,
    message: Optional[str] = None,
    result: Any = None,
    error: Optional[str] = None,
    progress_pct: Optional[int] = None,
    extra: Optional[Dict[str, Any]] = None,
    reset_current_to_idle: bool = False,
) -> bool:
    global _active_job_id, _active_async_task, _active_subprocess, current_job
    if not job_id:
        return False
    rec = _job_registry.get(job_id)
    if rec is None:
        return False
    proc = rec.subprocess
    task = rec.task
    changed = rec.finish(
        status,
        message=message,
        result=result,
        error=error,
        progress_pct=progress_pct,
        extra=extra,
    )
    if not changed:
        return False
    if _active_job_id == job_id:
        _active_job_id = None
        if proc is not None and _active_subprocess is proc:
            _active_subprocess = None
        if task is not None and _active_async_task is task:
            _active_async_task = None
        if reset_current_to_idle:
            current_job = _make_idle_job_dict(message=message or "")
        else:
            _sync_current_job_from_record(rec)
    _prune_job_registry()
    return True


def _complete_job_for_test(job_id: str, result: Dict[str, Any]) -> bool:
    return _finish_job(
        job_id,
        "done",
        message="Generazione completata con successo!",
        result=result,
        progress_pct=100,
    )


def _fail_job_for_test(job_id: str, error: str) -> bool:
    return _finish_job(
        job_id,
        "error",
        message=f"Errore: {error}",
        error=error,
    )


def log_job_event(text: str, job_id: Optional[str] = None):
    ts = time.strftime("%H:%M:%S")
    entry = f"[{ts}] {text}"
    logger.info(entry)
    if job_id is not None:
        rec = _job_registry.get(job_id)
        if rec is None or rec.is_terminal():
            return
        rec_logs = rec.state.setdefault("logs", [])
        rec_logs.append(entry)
        if len(rec_logs) > 60:
            rec.state["logs"] = rec_logs[-60:]
        if _active_job_id == job_id:
            current_job["logs"] = list(rec.state["logs"])
        return
    logs = current_job.setdefault("logs", [])
    logs.append(entry)
    if len(logs) > 60:
        current_job["logs"] = logs[-60:]

_KNOWN_BUILT_IN_FILENAMES = {
    "realistic_vision_v5.1_fp16.safetensors",
    "realistic_vision_v5.1.safetensors",
    "flux-2-klein-9b.safetensors",
    "qwen_image_2.1_int8_convrot.safetensors",
    "qwen_image_2.1_turbo_int8_convrot.safetensors",
    "z_image_turbo_bf16.safetensors",
}

_ARCH_META = {
    "sdxl": ("sdxl", "SDXL 1024px", 24, 6.5),
    "sd15": ("sd15", "SD 1.5 512px", 24, 6.5),
    "zimage": ("z-image", "Z-Image", 8, 0.0),
    "flux2": ("flux.2-klein", "FLUX.2", 4, 1.0),
    "qwen21_convrot": ("qwen-image-2.1", "Qwen 2.1 ConvRot", 28, 4.0),
}


def get_models_with_cache_status() -> List[Dict[str, Any]]:
    result = []
    for m in AVAILABLE_IMAGE_MODELS:
        m_copy = dict(m)
        c_info = get_model_cache_info(m["id"])
        m_copy["is_cached"] = c_info["is_cached"]
        m_copy["cached_gb"] = c_info.get("cached_gb", 0)
        m_copy["total_gb"] = c_info.get("total_gb", 0)
        m_copy["cache_pct"] = c_info.get("pct", 0)
        result.append(m_copy)

    # Espone dinamicamente eventuali checkpoint .safetensors custom trovati nelle cartelle locali
    try:
        discovered = scan_discovered_models()
        for d in discovered.get("diffusion_models", []):
            fname = d.get("name", "")
            fpath = d.get("path", "")
            if not fpath or fname.lower() in _KNOWN_BUILT_IN_FILENAMES:
                continue
            p = Path(fpath)
            if any(part in p.parts for part in ("loras", "motion_capture", "snapshots")):
                continue
            arch = detect_checkpoint_architecture(p)
            if arch not in _ARCH_META:
                continue
            fam, label, def_steps, def_cfg = _ARCH_META[arch]
            gb = round(d.get("size_gb", 0), 1)
            result.append({
                "id": fpath,
                "aliases": [fname],
                "name": f"{p.stem} ({label})",
                "badge": f"Locale Auto ({label})",
                "family": fam,
                "description": f"Checkpoint locale rilevato automaticamente ({fname}, {gb} GB) eseguito nativamente con Diffusers.",
                "vram_mb": 8000,
                "default_steps": def_steps,
                "default_guidance": def_cfg,
                "recommended": False,
                "tags": [label, "Locale", "Auto-rilevato"],
                "is_cached": True,
                "cached_gb": gb,
                "total_gb": gb,
                "cache_pct": 100,
            })
    except Exception as e:
        logger.debug(f"Errore scansione modelli custom: {e}")

    # Espone eventuali repo HF custom aggiunti dalla barra di ricerca
    try:
        known_ids = {m["id"].lower() for m in result}
        for cm in load_config().get("custom_image_models", []) or []:
            cid = str(cm.get("id") or "").strip()
            if not cid or cid.lower() in known_ids:
                continue
            known_ids.add(cid.lower())
            c_info = get_model_cache_info(cid)
            est_gb = float(cm.get("est_gb") or 7.0)
            is_turbo = bool(cm.get("is_turbo"))
            result.append({
                "id": cid,
                "aliases": [cid.lower()],
                "name": cm.get("name") or cid.split("/")[-1],
                "badge": cm.get("badge") or f"HF Hub ({cm.get('arch') or 'Diffusers'})",
                "family": "sdxl-turbo" if (is_turbo and "xl" in cid.lower()) else "hf-custom",
                "description": f"Modello Diffusers da Hugging Face Hub ({cid}). Scaricato on-demand al primo avvio.",
                "vram_mb": int(est_gb * 1024),
                "default_steps": 4 if is_turbo else 24,
                "default_guidance": 0.0 if is_turbo else 5.5,
                "recommended": False,
                "tags": ["HF Hub", cm.get("arch") or "Diffusers"],
                "is_cached": c_info["is_cached"],
                "cached_gb": c_info.get("cached_gb", 0),
                "total_gb": c_info.get("total_gb") or est_gb,
                "cache_pct": c_info.get("pct", 0),
            })
    except Exception as e:
        logger.debug(f"Errore caricamento modelli HF custom: {e}")

    return result


def register_custom_image_model(
    repo_id: str,
    est_gb: float = 7.0,
    arch: str = "Diffusers",
    is_turbo: bool = False,
) -> Dict[str, Any]:
    """Salva un repository HF Hub nei modelli immagine disponibili."""
    from config import save_config
    rid = repo_id.strip()
    cfg = load_config()
    customs = list(cfg.get("custom_image_models", []) or [])
    if not any(str(c.get("id", "")).lower() == rid.lower() for c in customs):
        customs.append({
            "id": rid,
            "name": rid.split("/")[-1],
            "arch": arch,
            "est_gb": round(float(est_gb or 7.0), 1),
            "is_turbo": bool(is_turbo),
        })
        cfg["custom_image_models"] = customs
        save_config(cfg)
    return {"success": True, "id": rid}


def list_available_loras() -> List[Dict[str, Any]]:
    """Scansiona le cartelle loras/ nei percorsi modelli configurati."""
    loras: List[Dict[str, Any]] = []
    seen = set()
    try:
        roots = list(get_all_models_dirs())
    except Exception:
        roots = []
    roots.append(Path(__file__).resolve().parent.parent / "models")

    cand_dirs: List[Path] = []
    for r in roots:
        if r.is_dir():
            if r.name.lower() == "loras":
                cand_dirs.append(r)
            for sub in (r / "loras", r / "models" / "loras"):
                if sub.is_dir():
                    cand_dirs.append(sub)

    for ldir in cand_dirs:
        try:
            for f in sorted(ldir.rglob("*.safetensors")):
                resolved = str(f.resolve())
                if resolved in seen or not f.is_file():
                    continue
                seen.add(resolved)
                loras.append({
                    "id": resolved,
                    "name": f.stem,
                    "filename": f.name,
                    "size_mb": round(f.stat().st_size / (1024 * 1024), 1),
                })
        except Exception:
            continue
    return loras


def get_job_status(job_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    if job_id is not None:
        return get_job_by_id(job_id)
    return current_job


def get_job_by_id(job_id: str) -> Optional[Dict[str, Any]]:
    """Restituisce lo snapshot di stato di uno specifico job_id (con retention limitata)."""
    _prune_job_registry()
    rec = _job_registry.get(job_id)
    if rec is None:
        return None
    return rec.snapshot()


def _terminate_record_resources(rec: _MediaJobRecord) -> None:
    global _active_subprocess, _active_async_task
    proc = rec.subprocess
    if proc is not None and proc.returncode is None:
        try:
            proc.kill()
        except Exception:
            pass
    if proc is not None and _active_subprocess is proc:
        _active_subprocess = None

    task = rec.task
    try:
        cur_task = asyncio.current_task()
    except RuntimeError:
        cur_task = None
    if task is not None and not task.done() and task is not cur_task:
        task.cancel()
    if task is not None and _active_async_task is task:
        _active_async_task = None


def cancel_media_job(
    job_id: Optional[str] = None,
    *,
    reason: Optional[str] = None,
    disconnected: bool = False,
) -> Dict[str, Any]:
    global current_job, _active_async_task, _active_subprocess, _active_job_id

    target_id = job_id or _active_job_id
    if job_id is not None:
        rec = _job_registry.get(job_id)
        if rec is None:
            return {"success": False, "error": f"Job '{job_id}' non trovato."}
        if rec.is_terminal():
            return {"success": False, "error": "Job gia' terminato.", "job": rec.snapshot()}
        if _active_job_id != job_id:
            return {"success": False, "error": "Il job specificato non e' piu' attivo.", "job": rec.snapshot()}
    else:
        rec = _job_registry.get(target_id) if target_id else None

    msg = reason or "Operazione annullata su richiesta utente."
    if rec is not None:
        log_job_event(msg, job_id=rec.job_id)
        _terminate_record_resources(rec)
        extra = {"disconnected": True} if disconnected else None
        _finish_job(
            rec.job_id,
            "cancelled",
            message=msg,
            progress_pct=0,
            extra=extra,
            reset_current_to_idle=True,
        )
        return {"success": True, "job_id": rec.job_id, "job": current_job, "cancelled_job": rec.snapshot()}

    # Fallback legacy se non esiste un record tracciato (es. processo/task orfano).
    if _active_subprocess and _active_subprocess.returncode is None:
        try:
            _active_subprocess.kill()
        except Exception:
            pass
        _active_subprocess = None

    if _active_async_task and not _active_async_task.done():
        _active_async_task.cancel()
        _active_async_task = None

    _active_job_id = None
    log_job_event(msg)
    current_job = _make_idle_job_dict(message="Operazione annullata con successo.")
    return {"success": True, "job": current_job}


def _timeout_media_job(job_id: str, timeout_sec: float) -> Dict[str, Any]:
    rec = _job_registry.get(job_id)
    if rec is None:
        return {"job_id": job_id, "status": "timed_out", "error": f"Timeout generazione immagine ({timeout_sec}s)."}
    if not rec.is_terminal():
        msg = f"Timeout generazione immagine ({int(timeout_sec)}s)."
        log_job_event(msg, job_id=job_id)
        _terminate_record_resources(rec)
        _finish_job(
            job_id,
            "timed_out",
            message=msg,
            error=msg,
            progress_pct=0,
            reset_current_to_idle=True,
        )
    return rec.snapshot()


async def wait_for_image_job(
    job_id: str,
    timeout: float,
    *,
    on_disconnect: Optional[Callable[[], Awaitable[bool]]] = None,
    poll_disconnect_sec: float = 0.25,
) -> Dict[str, Any]:
    """Attende il completamento isolato dello specifico job_id (zero polling su current_job)."""
    rec = _job_registry.get(job_id)
    if rec is None:
        raise KeyError(f"Job '{job_id}' non trovato nel registro")

    deadline = time.monotonic() + max(0.01, float(timeout))
    step_sec = max(0.01, float(poll_disconnect_sec))

    while not rec.done_event.is_set():
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return _timeout_media_job(job_id, timeout)

        wait_slice = min(remaining, step_sec) if on_disconnect is not None else remaining
        try:
            await asyncio.wait_for(rec.done_event.wait(), timeout=wait_slice)
            break
        except asyncio.TimeoutError:
            if on_disconnect is not None:
                try:
                    if await on_disconnect():
                        cancel_media_job(
                            job_id=job_id,
                            reason="Richiesta annullata: client disconnesso.",
                            disconnected=True,
                        )
                        return rec.snapshot()
                except Exception:
                    pass

    return rec.snapshot()


class UnknownImageModelError(ValueError):
    """Sollevata quando viene richiesto un model_id esplicito non risolvibile."""


_HF_REPO_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*$")


def resolve_image_model(
    raw_model_id: Optional[str],
    *,
    allow_default: bool = True,
) -> Dict[str, Any]:
    """Risolve esplicitamente un modello immagine senza sostituzioni silenziose.

    Separa:
    1. modello omesso/vuoto -> default solo se allow_default=True
    2. ID canonico o alias noto (catalogo built-in, modelli custom salvati, pesi rilevati)
    3. modello personalizzato valido (repo HF 'org/modello' o file locale .safetensors/.ckpt)
    4. ID esplicito sconosciuto / refuso -> UnknownImageModelError
    """
    cleaned = (raw_model_id or "").strip()
    if not cleaned:
        if allow_default:
            return dict(AVAILABLE_IMAGE_MODELS[0])
        raise UnknownImageModelError("Specifica un modello immagine valido.")

    all_models = get_models_with_cache_status()
    model_cfg = next(
        (m for m in all_models if m["id"] == cleaned or cleaned in m.get("aliases", [])),
        None,
    )
    if model_cfg is not None:
        return dict(model_cfg)

    # Percorso locale esistente a file .safetensors / .ckpt (es. da auto-scan).
    if cleaned.lower().endswith((".safetensors", ".ckpt")) and os.path.isfile(cleaned):
        fname = os.path.basename(cleaned)
        return {
            "id": cleaned,
            "name": os.path.splitext(fname)[0],
            "family": "local-custom",
            "default_steps": 20,
            "default_guidance": 4.0,
        }

    # Repository Hugging Face esplicito nel formato valido "org/modello".
    if _HF_REPO_ID_RE.match(cleaned) and ".." not in cleaned:
        is_t = any(k in cleaned.lower() for k in ("turbo", "schnell", "lightning", "lcm"))
        return {
            "id": cleaned,
            "name": cleaned.split("/")[-1],
            "family": "sdxl-turbo" if (is_t and "xl" in cleaned.lower()) else "hf-custom",
            "default_steps": 4 if is_t else 24,
            "default_guidance": 0.0 if is_t else 5.5,
        }

    raise UnknownImageModelError(
        f"Modello immagine sconosciuto o non valido: '{cleaned}'. "
        "Usa un ID/alias del catalogo oppure un repository Hugging Face valido (es. org/modello)."
    )


async def start_image_generation(
    prompt: str,
    model_id: Optional[str] = None,
    aspect_ratio: str = "1:1",
    steps: Optional[int] = None,
    guidance: Optional[float] = None,
    seed: Optional[int] = None,
    input_image: Optional[str] = None,
    denoise: Optional[float] = None,
    lora: Optional[str] = None,
    lora_scale: Optional[float] = None,
    mask_image: Optional[str] = None,
) -> Dict[str, Any]:
    global current_job, _active_async_task, _active_job_id

    # 1) Risolvi e valida il modello PRIMA di toccare lo stato del job attivo o impegnare la GPU.
    try:
        model_cfg = resolve_image_model(model_id, allow_default=True)
    except UnknownImageModelError as exc:
        return {
            "success": False,
            "error": str(exc),
            "error_code": "unknown_model",
        }

    effective_model_id = str(model_cfg["id"])

    _prune_job_registry()
    active_rec = _job_registry.get(_active_job_id) if _active_job_id else None
    if (active_rec is not None and not active_rec.is_terminal()) or (
        current_job.get("status") in ACTIVE_JOB_STATUSES
    ):
        return {
            "success": False,
            "error": "Un'altra generazione o download è già in corso. Attendi o clicca Annulla.",
            "job_id": _active_job_id,
            "job": current_job,
        }
    if model_cfg.get("family") in ("sd15", "sdxl-turbo"):
        dimensions_map = {
            "1:1": (512, 512),
            "16:9": (768, 432),
            "9:16": (432, 768),
            "4:3": (640, 480),
            "3:4": (480, 640),
        }
        width, height = dimensions_map.get(aspect_ratio, (512, 512))
    else:
        dimensions_map = {
            "1:1": (1024, 1024),
            "16:9": (1280, 720),
            "9:16": (720, 1280),
            "4:3": (1152, 864),
            "3:4": (864, 1152),
        }
        width, height = dimensions_map.get(aspect_ratio, (1024, 1024))
    eff_steps = steps or model_cfg["default_steps"]
    eff_guidance = guidance if guidance is not None else model_cfg["default_guidance"]
    eff_seed = seed if seed is not None else int(time.time() * 1000) % 2147483647

    resolved_input_image = resolve_or_save_input_image(input_image)
    resolved_mask_image = resolve_or_save_input_image(mask_image) if (mask_image and resolved_input_image) else None
    eff_denoise = denoise if denoise is not None else 1.0
    eff_lora = lora.strip() if (lora and os.path.isfile(lora.strip())) else None
    eff_lora_scale = float(lora_scale) if lora_scale is not None else 0.8

    job_id = f"img_{uuid.uuid4().hex[:12]}"
    job_state: Dict[str, Any] = {
        "job_id": job_id,
        "status": "swapping_vram",
        "progress_pct": 5,
        "message": f"Preparazione VRAM GPU per {model_cfg['name']}...",
        "model_id": effective_model_id,
        "requested_model_id": (model_id or "").strip() or None,
        "model_name": model_cfg["name"],
        "prompt": prompt,
        "width": width,
        "height": height,
        "steps": eff_steps,
        "guidance": eff_guidance,
        "seed": eff_seed,
        "input_image": resolved_input_image,
        "denoise": eff_denoise,
        "mask_image": resolved_mask_image,
        "lora": eff_lora,
        "lora_scale": eff_lora_scale if eff_lora else None,
        "result": None,
        "error": None,
        "started_at": time.time(),
        "finished_at": None,
        "logs": [],
        "download_info": None,
        "step_info": None,
    }

    rec = _MediaJobRecord(job_id, job_state)
    _job_registry[job_id] = rec
    _active_job_id = job_id
    _sync_current_job_from_record(rec)

    task = asyncio.create_task(_run_generation_task(
        job_id=job_id,
        prompt=prompt,
        model_cfg=model_cfg,
        width=width,
        height=height,
        steps=eff_steps,
        guidance=eff_guidance,
        seed=eff_seed,
        input_image_path=resolved_input_image,
        denoise=eff_denoise,
        lora_path=eff_lora,
        lora_scale=eff_lora_scale,
        mask_path=resolved_mask_image,
    ))
    rec.task = task
    _active_async_task = task

    return {
        "success": True,
        "message": "Generazione avviata",
        "job_id": job_id,
        "job": rec.snapshot(),
    }

def evict_chat_for_media():
    """Libera la VRAM occupata da llama-server per la generazione immagini."""
    try:
        log_job_event("🔄 GPU Arbiter: Disallocazione LLM per liberare la VRAM...")
        # Spec Fase 1.3: niente taskkill/pkill globali — stop gestito dal llama_manager
        try:
            from llama_manager import llama_manager
            llama_manager.stop_model()
        except Exception as e:
            logger.warning(f"Stop modello fallito: {e}")
        time.sleep(1.5)
        log_job_event("✅ GPU Arbiter: VRAM rilasciata per la generazione immagini.")
    except Exception as e:
        logger.warning(f"Errore evict chat: {e}")

def evict_media_for_chat():
    """Se un processo di generazione immagini è attivo, libera la VRAM per l'LLM."""
    global _active_subprocess
    if _active_subprocess and _active_subprocess.returncode is None:
        try:
            _active_subprocess.kill()
        except Exception:
            pass
        _active_subprocess = None

async def _run_generation_task(
    prompt: str,
    model_cfg: Dict[str, Any],
    width: int,
    height: int,
    steps: int,
    guidance: float,
    seed: int,
    input_image_path: Optional[str] = None,
    denoise: float = 1.0,
    lora_path: Optional[str] = None,
    lora_scale: float = 0.8,
    mask_path: Optional[str] = None,
    job_id: Optional[str] = None,
):
    global _active_subprocess, _active_async_task
    model_id = model_cfg["id"]
    rec = _job_registry.get(job_id) if job_id else None
    proc: Optional[asyncio.subprocess.Process] = None

    try:
        log_job_event(f"Richiesta generazione per modello: {model_cfg['name']}", job_id=job_id)
        mode_str = "Inpainting (maschera)" if mask_path else (f"Image-to-Image / Edit (Denoise: {denoise})" if input_image_path else "Text-to-Image")
        log_job_event(f"Modalità: {mode_str} | Dimensioni: {width}x{height} | Passi: {steps} | Guidance: {guidance} | Seed: {seed}", job_id=job_id)
        if input_image_path:
            log_job_event(f"Riferimento di partenza: {os.path.basename(input_image_path)}", job_id=job_id)

        # 0. GPU ARBITER: Disalloca LLM dalla VRAM se attivo
        if not _update_job_fields(
            job_id,
            status="swapping_vram",
            message=f"Switch GPU: liberazione VRAM per {model_cfg['name']}...",
            progress_pct=8,
        ):
            return
        await asyncio.to_thread(evict_chat_for_media)
        if not _is_active_job(job_id):
            return

        # 1. Bootstrap automatico PyTorch CUDA + Diffusers se non ancora installato
        if not is_media_engine_installed():
            if not _update_job_fields(
                job_id,
                status="downloading",
                message="Primo avvio: installazione automatica PyTorch CUDA + Diffusers...",
                progress_pct=10,
            ):
                return
            log_job_event("📦 Media Engine non ancora installato: avvio setup automatico PyTorch CUDA + Diffusers...", job_id=job_id)

            def _boot_cb(msg: str, pct: int):
                if not _is_active_job(job_id):
                    return
                _update_job_fields(
                    job_id,
                    status="downloading",
                    message=msg,
                    progress_pct=max(10, min(75, pct)),
                )
                log_job_event(msg, job_id=job_id)

            boot_res = await asyncio.to_thread(install_media_engine, False, _boot_cb)
            if not _is_active_job(job_id):
                return
            if not boot_res.get("success"):
                raise RuntimeError(boot_res.get("error") or "Installazione Media Engine PyTorch CUDA fallita.")

        image_id = str(uuid.uuid4())
        filename = f"gen_{int(time.time())}_{image_id[:8]}.png"
        local_file_path = MEDIA_DIR / filename

        if not _update_job_fields(
            job_id,
            status="loading_model",
            message=f"Avvio engine Diffusers standalone per {model_cfg['name']}...",
            progress_pct=15,
        ):
            return

        python_bin = str(get_media_venv_python()) if is_media_engine_installed() else get_python_executable()

        env = dict(os.environ)
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTORCH_CUDA_ALLOC_CONF"] = "backend:cudaMallocAsync"

        cmd = [
            str(python_bin),
            "-u",
            str(DIRECT_ENGINE_SCRIPT),
            "--model", model_id,
            "--prompt", prompt,
            "--negative-prompt", "",
            "--width", str(width),
            "--height", str(height),
            "--steps", str(steps),
            "--cfg", str(guidance),
            "--seed", str(seed),
            "--output", str(local_file_path),
        ]

        if input_image_path and os.path.isfile(input_image_path):
            cmd.extend(["--input-image", str(input_image_path), "--denoise", str(denoise)])
        if mask_path and os.path.isfile(mask_path):
            cmd.extend(["--mask", str(mask_path)])
        if lora_path and os.path.isfile(lora_path):
            cmd.extend(["--lora", str(lora_path), "--lora-scale", str(lora_scale)])

        log_job_event(f"🚀 Avvio engine PyTorch CUDA + Diffusers per {model_cfg['name']}...", job_id=job_id)
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            env=env,
        )
        if not _is_active_job(job_id):
            if proc.returncode is None:
                try:
                    proc.kill()
                except Exception:
                    pass
            return
        if rec is not None:
            rec.subprocess = proc
        _active_subprocess = proc

        done_event = None
        last_err_lines: List[str] = []
        while True:
            line_bytes = await proc.stdout.readline()
            if not line_bytes:
                break
            if not _is_active_job(job_id):
                break
            line = line_bytes.decode("utf-8", errors="replace").strip()
            if not line:
                continue

            if line.startswith("__EVENT__"):
                try:
                    evt = json.loads(line[9:])
                    etype = evt.get("type")

                    if etype == "status":
                        msg = evt.get("message", "")
                        phase = evt.get("phase", "")
                        log_job_event(msg, job_id=job_id)
                        cur_pct = int((rec.state.get("progress_pct") if rec else current_job.get("progress_pct")) or 0)
                        upd: Dict[str, Any] = {"message": msg}
                        if phase == "downloading":
                            upd["status"] = "downloading"
                            upd["progress_pct"] = max(cur_pct, 25)
                        elif phase in ("loading_vae", "loading_encoder", "loading_model"):
                            upd["status"] = "loading_model"
                            upd["progress_pct"] = min(75, cur_pct + 15)
                        elif phase == "sampling_started":
                            upd["status"] = "generating"
                            upd["progress_pct"] = 80
                        _update_job_fields(job_id, **upd)

                    elif etype == "progress":
                        tot_steps = max(1, int(evt.get("total_steps", steps)))
                        cur_step = min(tot_steps, int(evt.get("step", 0)))
                        frac = min(1.0, cur_step / tot_steps)
                        pct = min(98, 15 + int(frac * 80))
                        cur_pct = int((rec.state.get("progress_pct") if rec else current_job.get("progress_pct")) or 0)
                        eta = evt.get("eta_seconds")
                        eta_str = f" - ETA: {eta}s" if eta is not None else ""
                        _update_job_fields(
                            job_id,
                            status="generating",
                            progress_pct=max(cur_pct, pct),
                            message=f"Generazione su GPU: Passo {cur_step}/{tot_steps} ({pct}%){eta_str}",
                            step_info={
                                "current_step": cur_step,
                                "total_steps": tot_steps,
                                "eta_seconds": eta,
                            },
                        )
                        log_job_event(f"Passo {cur_step}/{tot_steps} completato ({evt.get('step_time')}s){eta_str}", job_id=job_id)

                    elif etype == "done":
                        done_event = evt
                        log_job_event(f"🎉 Generazione ultimata in {evt.get('total_seconds')}s!", job_id=job_id)

                    elif etype == "error":
                        raise RuntimeError(evt.get("error", "Errore engine"))

                except json.JSONDecodeError:
                    pass
            else:
                last_err_lines.append(line)
                if len(last_err_lines) > 25:
                    last_err_lines = last_err_lines[-25:]
                if "WARNING" not in line and "Import" not in line:
                    logger.info(f"[direct_engine] {line}")

        ret_code = 0
        if proc is not None:
            await proc.wait()
            ret_code = proc.returncode
        if proc is not None and _active_subprocess is proc:
            _active_subprocess = None
        if rec is not None and rec.subprocess is proc:
            rec.subprocess = None

        if not _is_active_job(job_id):
            return

        if ret_code != 0 and not done_event:
            tail = "\n".join(last_err_lines[-8:])
            raise RuntimeError(f"L'engine di generazione si è interrotto con codice {ret_code}.\n{tail}".strip())

        if not local_file_path.is_file():
            raise RuntimeError("Il file immagine generato non è stato trovato sul disco.")

        image_url = f"/api/media/file/{filename}"
        saved_item = save_media_image(
            prompt=prompt,
            model_id=model_id,
            model_name=model_cfg["name"],
            filename=filename,
            url=image_url,
            width=width,
            height=height,
            steps=steps,
            guidance=guidance,
            seed=seed,
        )

        log_job_event(f"✅ Immagine salvata in galleria: {filename}", job_id=job_id)
        _finish_job(
            job_id,
            "done",
            message="Generazione completata con successo!",
            result=saved_item,
            progress_pct=100,
        )

        # Pre-carica silenziosamente llama-server in background dopo aver liberato la GPU
        async def _prewarm_llm_later():
            await asyncio.sleep(2.5)
            if _active_job_id is None and _active_subprocess is None:
                try:
                    from llama_manager import llama_manager
                    if not llama_manager.check_health() and llama_manager.status != "loading":
                        await asyncio.to_thread(llama_manager.start_model)
                except Exception:
                    pass

        asyncio.create_task(_prewarm_llm_later())

    except asyncio.CancelledError:
        log_job_event("⚠️ Operazione annullata.", job_id=job_id)
        _finish_job(
            job_id,
            "cancelled",
            message="Operazione annullata.",
            progress_pct=0,
            reset_current_to_idle=True,
        )
    except Exception as e:
        err_msg = str(e)
        logger.exception("Errore generazione immagine")
        log_job_event(f"❌ Errore generazione: {err_msg}", job_id=job_id)
        _finish_job(
            job_id,
            "error",
            message=f"Errore: {err_msg}",
            error=err_msg,
        )
    finally:
        if proc is not None and proc.returncode is None and not _is_active_job(job_id):
            try:
                proc.kill()
            except Exception:
                pass
        if proc is not None and _active_subprocess is proc:
            _active_subprocess = None
        try:
            cur_task = asyncio.current_task()
        except RuntimeError:
            cur_task = None
        if cur_task is not None and _active_async_task is cur_task:
            _active_async_task = None

def get_gallery_list() -> List[Dict[str, Any]]:
    return list_media_gallery()

def remove_gallery_item(item_id: int) -> bool:
    return delete_media_image(item_id)
