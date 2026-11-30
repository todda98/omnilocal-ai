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
    from config import load_config, get_all_models_dirs
    app_config = load_config()
except Exception:
    app_config = {}

DIRECT_ENGINE_SCRIPT = Path(__file__).parent / "direct_engine.py"

def find_file_in_model_dirs(candidates: List[str], subdirs: List[str]) -> Optional[Path]:
    try:
        search_dirs = get_all_models_dirs()
    except Exception:
        search_dirs = []
    home = Path.home()
    search_dirs.extend([
        home / "AppData" / "Local" / "Comfy-Desktop" / "ComfyUI-Shared" / "models",
        home / "ComfyUI" / "models",
        home / ".cache" / "huggingface" / "hub"
    ])
    for base in search_dirs:
        for sub in subdirs:
            for cand in candidates:
                p = base / sub / cand if sub else base / cand
                if p.is_file():
                    return p
    return None

def get_model_cache_info(repo_id: str) -> Dict[str, Any]:
    """Calcola con precisione se il modello è presente nelle cartelle locali."""
    clean_id = repo_id.lower().replace("unsloth/", "").replace("models--", "")

    if "qwen-image" in clean_id or "qwen_image" in clean_id:
        unet_f = find_file_in_model_dirs(["qwen_image_2.1_int8_convrot.safetensors", "qwen_image_2.1_convrot_fp8.safetensors"], ["diffusion_models", "unet", ""])
        clip_f = find_file_in_model_dirs(["qwen3vl_8b_int8_convrot.safetensors", "qwen3vl_8b_bf16.safetensors"], ["text_encoders", "clip", ""])
        vae_f = find_file_in_model_dirs(["qwen_image_2.1_vae_bf16.safetensors", "qwen_image_vae.safetensors"], ["vae", ""])
        if unet_f and clip_f and vae_f:
            tot_gb = round((unet_f.stat().st_size + clip_f.stat().st_size + vae_f.stat().st_size) / (1024**3), 1)
            return {"is_cached": True, "cached_gb": tot_gb, "total_gb": tot_gb, "pct": 100}

    if "krea" in clean_id:
        unet_f = find_file_in_model_dirs(["krea2_turbo_fp8_scaled.safetensors", "Krea2-Turbo-bf16.safetensors"], ["diffusion_models", "unet", ""])
        clip_f = find_file_in_model_dirs(["qwen3vl_4b_fp8_scaled.safetensors", "qwen3vl_4b_bf16.safetensors"], ["text_encoders", "clip", ""])
        vae_f = find_file_in_model_dirs(["qwen_image_vae.safetensors", "ae.safetensors"], ["vae", ""])
        if unet_f and clip_f and vae_f:
            tot_gb = round((unet_f.stat().st_size + clip_f.stat().st_size + vae_f.stat().st_size) / (1024**3), 1)
            return {"is_cached": True, "cached_gb": tot_gb, "total_gb": tot_gb, "pct": 100}

    if "flux" in clean_id:
        flux_file = find_file_in_model_dirs(["flux-2-klein-9b.safetensors", "flux-2-klein-9b-Q4_K_M.gguf", "flux1-schnell-fp8.safetensors"], ["diffusion_models", "unet", "snapshots", ""])
        if flux_file:
            tot_gb = round(flux_file.stat().st_size / (1024**3), 1)
            return {"is_cached": True, "cached_gb": tot_gb, "total_gb": tot_gb, "pct": 100}

    return {"is_cached": False, "cached_gb": 0, "total_gb": 12.0, "pct": 0}

def check_model_cached(repo_id: str) -> bool:
    return get_model_cache_info(repo_id)["is_cached"]

# Catalogo modelli immagini
AVAILABLE_IMAGE_MODELS = [
    {
        "id": "Qwen-Image-2.1",
        "aliases": ["unsloth/Qwen-Image-2.1", "qwen-image-2.1"],
        "name": "Qwen-Image 2.1 (INT8)",
        "badge": "100% Locale & V100 Ottimizzato",
        "family": "qwen-image-2.1",
        "description": "Modello Alibaba Qwen 2.1 in quantizzazione INT8 Convrot. Esecuzione nativa diretta su GPU senza crash di RAM. Massima qualità fotorealistica, rendering del testo e editing multimodale.",
        "vram_mb": 17000,
        "default_steps": 20,
        "default_guidance": 4.0,
        "recommended": True,
        "tags": ["Qwen 2.1", "INT8 Locale", "Fotorealismo", "Image Editing"]
    },
    {
        "id": "Krea-2-Turbo",
        "aliases": ["unsloth/Krea-2-Turbo", "krea-2-turbo", "krea-2"],
        "name": "Krea 2 Turbo (FP8)",
        "badge": "100% Locale & Ritratti (8 Step)",
        "family": "krea-2",
        "description": "Modello Krea 2 Turbo in quantizzazione FP8 Scaled, 100% pronto su disco. Eccezionale resa della pelle, illuminazione fotografica naturale e ritratti iperrealistici in soli 8 passi.",
        "vram_mb": 14000,
        "default_steps": 8,
        "default_guidance": 1.0,
        "recommended": False,
        "tags": ["Krea 2", "FP8 Locale", "8-Step", "Pelle & Ritratti"]
    },
    {
        "id": "FLUX.2-klein-9B",
        "aliases": ["unsloth/FLUX.2-klein-9B", "flux.2-klein"],
        "name": "FLUX.2 Klein 9B",
        "badge": "Ultra Rapido (4 Step)",
        "family": "flux.2-klein",
        "description": "Distillazione FLUX.2 Klein a 4 passi. Già presente al 100% in locale su disco, genera bozze in pochi secondi su GPU.",
        "vram_mb": 14000,
        "default_steps": 4,
        "default_guidance": 1.0,
        "recommended": False,
        "tags": ["FLUX.2", "4-Step", "Istantaneo", "Pronto in locale"]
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
    return result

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

    try:
        from studio.backend.core.inference.diffusion import get_diffusion_backend
        backend = get_diffusion_backend()
        backend.cancel_generate()
    except Exception:
        pass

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
    denoise: Optional[float] = None
) -> Dict[str, Any]:
    global current_job, _active_async_task

    if current_job["status"] in ["swapping_vram", "downloading", "loading_model", "generating"]:
        return {
            "success": False,
            "error": "Un'altra generazione o download è già in corso. Attendi o clicca Annulla.",
            "job": current_job
        }

    dimensions_map = {
        "1:1": (1024, 1024),
        "16:9": (1280, 720),
        "9:16": (720, 1280),
        "4:3": (1152, 864),
        "3:4": (864, 1152)
    }
    width, height = dimensions_map.get(aspect_ratio, (1024, 1024))

    model_cfg = next((m for m in AVAILABLE_IMAGE_MODELS if m["id"] == model_id), AVAILABLE_IMAGE_MODELS[0])
    eff_steps = steps or model_cfg["default_steps"]
    eff_guidance = guidance if guidance is not None else model_cfg["default_guidance"]
    eff_seed = seed if seed is not None else int(time.time() * 1000) % 2147483647

    resolved_input_image = resolve_or_save_input_image(input_image)
    eff_denoise = denoise if denoise is not None else 1.0

    current_job = {
        "status": "swapping_vram",
        "progress_pct": 5,
        "message": f"Preparazione VRAM Tesla V100 per {model_cfg['name']}...",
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
        denoise=eff_denoise
    ))

    return {
        "success": True,
        "message": "Generazione avviata",
        "job": current_job
    }

def _free_comfyui_vram():
    """Libera eventuale VRAM mantenuta da istanze ComfyUI Desktop attive (porte 8188/8189)."""
    import urllib.request
    for port in (8188, 8189):
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/free",
                data=json.dumps({"unload_models": True, "free_memory": True}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                if resp.status == 200:
                    logger.info(f"GPU Arbiter: rilasciata VRAM ComfyUI su porta {port}.")
        except Exception:
            pass

def evict_chat_for_media():
    """Libera la VRAM occupata da llama-server (e da eventuale ComfyUI Desktop) per la generazione immagini."""
    try:
        log_job_event("🔄 GPU Arbiter: Disallocazione LLM per liberare la VRAM...")
        subprocess.run(["taskkill", "/F", "/IM", "llama-server.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        _free_comfyui_vram()
        time.sleep(1.5)
        log_job_event("✅ GPU Arbiter: VRAM rilasciata! Tutta la memoria GPU (32 GB) è ora riservata al modello immagini.")
    except Exception as e:
        logger.warning(f"Errore evict chat: {e}")

def evict_media_for_chat():
    """Se un processo di generazione immagini, ComfyUI Desktop o diffusers è attivo, libera la VRAM per l'LLM."""
    global _active_subprocess
    if _active_subprocess and _active_subprocess.returncode is None:
        try:
            _active_subprocess.kill()
        except Exception:
            pass
        _active_subprocess = None

    _free_comfyui_vram()

    try:
        from studio.backend.core.inference.diffusion import get_diffusion_backend
        backend = get_diffusion_backend()
        st = backend.status()
        if st.get("loaded", False):
            logger.info("GPU Arbiter: Disallocazione modello immagini per fare spazio all'LLM...")
            backend.unload()
            time.sleep(1.0)
    except ImportError:
        pass
    except Exception as e:
        logger.warning(f"Errore evict media for chat: {e}")

async def _run_generation_task(
    prompt: str,
    model_cfg: Dict[str, Any],
    width: int,
    height: int,
    steps: int,
    guidance: float,
    seed: int,
    input_image_path: Optional[str] = None,
    denoise: float = 1.0
):
    global current_job, _active_subprocess
    model_id = model_cfg["id"]

    try:
        log_job_event(f"Richiesta generazione per modello: {model_cfg['name']}")
        mode_str = f"Image-to-Image / Edit (Denoise: {denoise})" if input_image_path else "Text-to-Image"
        log_job_event(f"Modalità: {mode_str} | Dimensioni: {width}x{height} | Passi: {steps} | Guidance: {guidance} | Seed: {seed}")
        if input_image_path:
            log_job_event(f"Riferimento di partenza: {os.path.basename(input_image_path)}")

        # 0. GPU ARBITER: Disalloca Qwen 3.8 LLM dalla VRAM se attivo
        current_job["status"] = "swapping_vram"
        current_job["message"] = f"Switch GPU: liberazione VRAM per {model_cfg['name']}..."
        current_job["progress_pct"] = 8
        await asyncio.to_thread(evict_chat_for_media)

        # SE IL MODELLO È QWEN-IMAGE 2.1 O KREA 2 -> ESECUZIONE DIRETTA REVERSE-ENGINEERED
        if any(k in model_id.lower() for k in ("qwen", "qwen-image", "krea")):
            image_id = str(uuid.uuid4())
            filename = f"gen_{int(time.time())}_{image_id[:8]}.png"
            local_file_path = MEDIA_DIR / filename

            current_job["status"] = "loading_model"
            current_job["message"] = f"Inizializzazione engine INT8 nativo per {model_cfg['name']}..."
            current_job["progress_pct"] = 15

            # Prepariamo l'ambiente Python e PYTHONPATH dinamicamente
            home = Path.home()
            comfy_installs = [
                os.environ.get("COMFYUI_DIR", ""),
                str(home / "AppData" / "Local" / "Comfy-Desktop" / "ComfyUI-Installs" / "ComfyUI" / "ComfyUI"),
                str(home / "ComfyUI"),
                str(Path(__file__).parent.parent / "ComfyUI")
            ]
            comfy_root = next((p for p in comfy_installs if p and os.path.isdir(p)), "")
            python_bin = app_config.get("python_executable") or sys.executable

            clean_path = os.pathsep.join([p for p in os.environ.get("PATH", "").split(os.pathsep) if "unsloth" not in p.lower()])
            env = dict(os.environ)
            env["PATH"] = clean_path
            if comfy_root:
                env["PYTHONPATH"] = comfy_root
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
                "--output", str(local_file_path)
            ]

            if input_image_path and os.path.isfile(input_image_path):
                cmd.extend(["--input-image", str(input_image_path), "--denoise", str(denoise)])

            log_job_event("🚀 Avvio motore INT8 Convrot su Tesla V100...")
            _active_subprocess = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                env=env
            )

            done_event = None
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
                            if phase in ("loading_vae", "loading_encoder", "loading_model"):
                                current_job["status"] = "loading_model"
                                current_job["progress_pct"] = min(75, current_job["progress_pct"] + 15)
                            elif phase == "sampling_started":
                                current_job["status"] = "generating"
                                current_job["progress_pct"] = 80

                        elif etype == "progress":
                            cur_step = evt.get("step", 0)
                            tot_steps = evt.get("total_steps", steps)
                            frac = cur_step / tot_steps if tot_steps else 0
                            pct = 15 + int(frac * 80)
                            current_job["status"] = "generating"
                            current_job["progress_pct"] = max(current_job["progress_pct"], pct)
                            eta = evt.get("eta_seconds")
                            eta_str = f" - ETA: {eta}s" if eta is not None else ""
                            current_job["message"] = f"Generazione su Tesla V100: Passo {cur_step}/{tot_steps} ({pct}%){eta_str}"
                            current_job["step_info"] = {
                                "current_step": cur_step,
                                "total_steps": tot_steps,
                                "eta_seconds": eta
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
                    if "WARNING" not in line and "Import" not in line:
                        logger.info(f"[direct_engine] {line}")

            proc = _active_subprocess
            ret_code = 0
            if proc:
                await proc.wait()
                ret_code = proc.returncode
            _active_subprocess = None

            if ret_code != 0 and not done_event:
                raise RuntimeError(f"L'engine di generazione si è interrotto con codice {ret_code}.")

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
                seed=seed
            )

            current_job["status"] = "done"
            current_job["progress_pct"] = 100
            current_job["message"] = "Generazione completata con successo!"
            current_job["result"] = saved_item
            log_job_event(f"✅ Immagine salvata in galleria: {filename}")
            return

        # FALLBACK PER GLI ALTRI MODELLI (DIFFUSERS)
        from studio.backend.core.inference.diffusion import get_diffusion_backend
        backend = get_diffusion_backend()
        st = backend.status()

        target_repo = "unsloth/FLUX.2-klein-9B-GGUF" if ("FLUX" in model_id or "flux" in model_id.lower()) else model_id
        gguf_fn = "flux-2-klein-9b-Q4_K_M.gguf" if ("FLUX" in model_id or "flux" in model_id.lower()) else None

        is_already_loaded = st.get("loaded", False)
        loaded_repo = st.get("repo_id")

        if is_already_loaded and loaded_repo != target_repo:
            log_job_event(f"🔄 Switch modello rilevato: disallocazione {loaded_repo} -> switch a {model_cfg['name']}...")
            current_job["status"] = "swapping_vram"
            current_job["message"] = f"Switch modello: disallocazione {loaded_repo} e passaggio a {model_cfg['name']}..."
            current_job["progress_pct"] = 10
            await asyncio.to_thread(backend.unload)
            is_already_loaded = False
            log_job_event("VRAM liberata. Avvio allocazione nuovo modello.")

        if not is_already_loaded:
            current_job["status"] = "loading_model"
            current_job["message"] = f"Inizializzazione caricamento {model_cfg['name']}..."
            current_job["progress_pct"] = 15
            await asyncio.to_thread(backend.begin_load, target_repo, gguf_filename=gguf_fn)

            for _ in range(900):
                await asyncio.sleep(1.0)
                cur_status = backend.status()
                if cur_status.get("loaded"):
                    log_job_event(f"✅ Modello {model_cfg['name']} caricato con successo in VRAM Tesla V100!")
                    break

                prog = backend.load_progress()
                phase = prog.get("phase")
                frac = prog.get("fraction") or 0.0
                dl_bytes = prog.get("bytes_downloaded") or 0
                tot_bytes = prog.get("bytes_total") or 0

                if phase == "failed":
                    err_msg = prog.get("error") or "Errore sconosciuto nel caricamento."
                    log_job_event(f"❌ Errore caricamento modello: {err_msg}")
                    raise RuntimeError(f"Caricamento modello fallito: {err_msg}")

                if phase == "downloading":
                    current_job["status"] = "downloading"
                    dl_gb = dl_bytes / (1024**3)
                    tot_gb = tot_bytes / (1024**3)
                    pct = int(frac * 100) if frac > 0 else 1
                    current_job["download_info"] = {
                        "downloaded_gb": round(dl_gb, 2),
                        "total_gb": round(tot_gb, 2),
                        "pct": pct
                    }
                    current_job["message"] = f"Download componenti {model_cfg['name']} ({pct}%)..."
                    current_job["progress_pct"] = max(5, min(75, pct))

                elif phase in ("loading", "finalizing"):
                    current_job["status"] = "loading_model"
                    current_job["message"] = f"Allocazione pesi {model_cfg['name']} su GPU Tesla V100..."
                    current_job["progress_pct"] = 80
            else:
                if not backend.status().get("loaded"):
                    raise TimeoutError(f"Timeout durante il caricamento o download di {model_cfg['name']}.")

        current_job["status"] = "generating"
        current_job["progress_pct"] = 82
        current_job["message"] = f"Generazione immagine in corso su Tesla V100 (0/{steps} passi)..."

        stop_monitor = False
        async def monitor_steps():
            last_step = 0
            while not stop_monitor:
                await asyncio.sleep(0.5)
                try:
                    gp = backend.generate_progress()
                    if gp.get("active"):
                        cur_step = gp.get("step") or 0
                        tot_steps = gp.get("total_steps") or steps
                        frac = gp.get("fraction") or (cur_step / tot_steps if tot_steps else 0)
                        eta = gp.get("eta_seconds")
                        eta_str = f" - ETA: {eta:.1f}s" if eta is not None else ""
                        current_job["progress_pct"] = 82 + int(frac * 17)
                        current_job["message"] = f"Generazione su Tesla V100: Passo {cur_step}/{tot_steps} ({int(frac*100)}%){eta_str}"
                        current_job["step_info"] = {
                            "current_step": cur_step,
                            "total_steps": tot_steps,
                            "eta_seconds": eta
                        }
                        if cur_step > last_step:
                            log_job_event(f"Passo {cur_step}/{tot_steps} completato{eta_str}")
                            last_step = cur_step
                except Exception:
                    pass

        monitor_task = asyncio.create_task(monitor_steps())
        try:
            gen_result = await asyncio.to_thread(
                backend.generate,
                prompt=prompt,
                width=width,
                height=height,
                steps=steps,
                guidance=guidance,
                seed=seed
            )
        finally:
            stop_monitor = True
            await monitor_task

        images = gen_result.get("images", [])
        if not images:
            raise RuntimeError("Nessuna immagine restituita dal motore di generazione.")

        image_id = str(uuid.uuid4())
        filename = f"gen_{int(time.time())}_{image_id[:8]}.png"
        local_file_path = MEDIA_DIR / filename
        images[0].save(local_file_path)
        log_job_event(f"🎉 Immagine completata e salvata: {filename}")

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
            seed=seed
        )

        current_job["status"] = "done"
        current_job["progress_pct"] = 100
        current_job["message"] = "Generazione completata con successo!"
        current_job["result"] = saved_item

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
