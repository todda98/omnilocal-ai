import asyncio
import os
import sys
import time
import uuid
import json
import logging
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Optional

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

# Stato in memoria del processo di generazione attuale
current_job: Dict[str, Any] = {
    "status": "idle",
    "progress_pct": 0,
    "message": "",
    "model_id": None,
    "model_name": None,
    "prompt": "",
    "result": None,
    "error": None,
    "started_at": None,
    "logs": [],
    "download_info": None,
    "step_info": None
}

def log_job_event(text: str):
    ts = time.strftime("%H:%M:%S")
    entry = f"[{ts}] {text}"
    logger.info(entry)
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


def get_job_status() -> Dict[str, Any]:
    return current_job

def cancel_media_job() -> Dict[str, Any]:
    global current_job, _active_async_task, _active_subprocess
    if _active_subprocess and _active_subprocess.returncode is None:
        try:
            _active_subprocess.kill()
        except Exception:
            pass
        _active_subprocess = None

    if _active_async_task and not _active_async_task.done():
        _active_async_task.cancel()
        _active_async_task = None

    log_job_event("Operazione annullata su richiesta utente.")
    current_job["status"] = "idle"
    current_job["progress_pct"] = 0
    current_job["message"] = "Operazione annullata con successo."
    current_job["model_id"] = None
    current_job["prompt"] = ""
    current_job["result"] = None
    current_job["error"] = None
    current_job["started_at"] = None
    current_job["download_info"] = None
    current_job["step_info"] = None
    return {"success": True, "job": current_job}

async def start_image_generation(
    prompt: str,
    model_id: str,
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
    global current_job, _active_async_task

    if current_job["status"] in ["swapping_vram", "downloading", "loading_model", "generating"]:
        return {
            "success": False,
            "error": "Un'altra generazione o download è già in corso. Attendi o clicca Annulla.",
            "job": current_job
        }

    all_models = get_models_with_cache_status()
    model_cfg = next(
        (m for m in all_models if m["id"] == model_id or model_id in m.get("aliases", [])),
        None,
    )
    if model_cfg is None:
        if "/" in model_id:
            is_t = any(k in model_id.lower() for k in ("turbo", "schnell", "lightning", "lcm"))
            model_cfg = {
                "id": model_id,
                "name": model_id.split("/")[-1],
                "family": "sdxl-turbo" if (is_t and "xl" in model_id.lower()) else "hf-custom",
                "default_steps": 4 if is_t else 24,
                "default_guidance": 0.0 if is_t else 5.5,
            }
        else:
            model_cfg = AVAILABLE_IMAGE_MODELS[0]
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

    current_job = {
        "status": "swapping_vram",
        "progress_pct": 5,
        "message": f"Preparazione VRAM GPU per {model_cfg['name']}...",
        "model_id": model_id,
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
        "logs": [],
        "download_info": None,
        "step_info": None
    }

    _active_async_task = asyncio.create_task(_run_generation_task(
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

    return {
        "success": True,
        "message": "Generazione avviata",
        "job": current_job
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
):
    global current_job, _active_subprocess
    model_id = model_cfg["id"]

    try:
        log_job_event(f"Richiesta generazione per modello: {model_cfg['name']}")
        mode_str = "Inpainting (maschera)" if mask_path else ("Image-to-Image / Edit (Denoise: {denoise})" if input_image_path else "Text-to-Image")
        log_job_event(f"Modalità: {mode_str} | Dimensioni: {width}x{height} | Passi: {steps} | Guidance: {guidance} | Seed: {seed}")
        if input_image_path:
            log_job_event(f"Riferimento di partenza: {os.path.basename(input_image_path)}")

        # 0. GPU ARBITER: Disalloca Qwen 3.8 LLM dalla VRAM se attivo
        current_job["status"] = "swapping_vram"
        current_job["message"] = f"Switch GPU: liberazione VRAM per {model_cfg['name']}..."
        current_job["progress_pct"] = 8
        await asyncio.to_thread(evict_chat_for_media)

        # 1. Bootstrap automatico PyTorch CUDA + Diffusers se non ancora installato
        if not is_media_engine_installed():
            current_job["status"] = "downloading"
            current_job["message"] = "Primo avvio: installazione automatica PyTorch CUDA + Diffusers..."
            current_job["progress_pct"] = 10
            log_job_event("📦 Media Engine non ancora installato: avvio setup automatico PyTorch CUDA + Diffusers...")

            def _boot_cb(msg: str, pct: int):
                current_job["status"] = "downloading"
                current_job["message"] = msg
                current_job["progress_pct"] = max(10, min(75, pct))
                log_job_event(msg)

            boot_res = await asyncio.to_thread(install_media_engine, False, _boot_cb)
            if not boot_res.get("success"):
                raise RuntimeError(boot_res.get("error") or "Installazione Media Engine PyTorch CUDA fallita.")

        image_id = str(uuid.uuid4())
        filename = f"gen_{int(time.time())}_{image_id[:8]}.png"
        local_file_path = MEDIA_DIR / filename

        current_job["status"] = "loading_model"
        current_job["message"] = f"Avvio engine Diffusers standalone per {model_cfg['name']}..."
        current_job["progress_pct"] = 15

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

        log_job_event(f"🚀 Avvio engine PyTorch CUDA + Diffusers per {model_cfg['name']}...")
        _active_subprocess = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            env=env,
        )

        done_event = None
        last_err_lines: List[str] = []
        while True:
            line_bytes = await _active_subprocess.stdout.readline()
            if not line_bytes:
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
                        log_job_event(msg)
                        current_job["message"] = msg
                        if phase == "downloading":
                            current_job["status"] = "downloading"
                            current_job["progress_pct"] = max(current_job["progress_pct"], 25)
                        elif phase in ("loading_vae", "loading_encoder", "loading_model"):
                            current_job["status"] = "loading_model"
                            current_job["progress_pct"] = min(75, current_job["progress_pct"] + 15)
                        elif phase == "sampling_started":
                            current_job["status"] = "generating"
                            current_job["progress_pct"] = 80

                    elif etype == "progress":
                        tot_steps = max(1, int(evt.get("total_steps", steps)))
                        cur_step = min(tot_steps, int(evt.get("step", 0)))
                        frac = min(1.0, cur_step / tot_steps)
                        pct = min(98, 15 + int(frac * 80))
                        current_job["status"] = "generating"
                        current_job["progress_pct"] = max(current_job["progress_pct"], pct)
                        eta = evt.get("eta_seconds")
                        eta_str = f" - ETA: {eta}s" if eta is not None else ""
                        current_job["message"] = f"Generazione su GPU: Passo {cur_step}/{tot_steps} ({pct}%){eta_str}"
                        current_job["step_info"] = {
                            "current_step": cur_step,
                            "total_steps": tot_steps,
                            "eta_seconds": eta,
                        }
                        log_job_event(f"Passo {cur_step}/{tot_steps} completato ({evt.get('step_time')}s){eta_str}")

                    elif etype == "done":
                        done_event = evt
                        log_job_event(f"🎉 Generazione ultimata in {evt.get('total_seconds')}s!")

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

        proc = _active_subprocess
        ret_code = 0
        if proc:
            await proc.wait()
            ret_code = proc.returncode
        _active_subprocess = None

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

        current_job["status"] = "done"
        current_job["progress_pct"] = 100
        current_job["message"] = "Generazione completata con successo!"
        current_job["result"] = saved_item
        log_job_event(f"✅ Immagine salvata in galleria: {filename}")

        # Pre-carica silenziosamente llama-server in background dopo aver liberato la GPU
        async def _prewarm_llm_later():
            await asyncio.sleep(2.5)
            if current_job.get("status") in ("done", "idle", "error") and _active_subprocess is None:
                try:
                    from llama_manager import llama_manager
                    if not llama_manager.check_health() and llama_manager.status != "loading":
                        await asyncio.to_thread(llama_manager.start_model)
                except Exception:
                    pass

        asyncio.create_task(_prewarm_llm_later())

    except asyncio.CancelledError:
        log_job_event("⚠️ Operazione annullata.")
        current_job["status"] = "idle"
        current_job["progress_pct"] = 0
        current_job["message"] = "Operazione annullata."
    except Exception as e:
        err_msg = str(e)
        logger.exception("Errore generazione immagine")
        log_job_event(f"❌ Errore generazione: {err_msg}")
        current_job["status"] = "error"
        current_job["error"] = err_msg
        current_job["message"] = f"Errore: {err_msg}"

def get_gallery_list() -> List[Dict[str, Any]]:
    return list_media_gallery()

def remove_gallery_item(item_id: int) -> bool:
    return delete_media_image(item_id)
