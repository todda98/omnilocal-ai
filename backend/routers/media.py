"""Router: generazione immagini diffusion, galleria, LoRA e prompt enhancement."""
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from media_engine import (
    AVAILABLE_IMAGE_MODELS,
    MEDIA_DIR,
    cancel_media_job,
    get_gallery_list,
    get_job_by_id,
    get_job_status,
    get_models_with_cache_status,
    list_available_loras,
    register_custom_image_model,
    remove_gallery_item,
    start_image_generation,
)
from prompt_enhancer import ENHANCER_SYSTEM_PROMPT, strip_reasoning
from media_tickets import create_media_ticket, verify_media_ticket
from server_core import get_active_llama_url

logger = logging.getLogger("omnilocal")
router = APIRouter()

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
    mask_image: Optional[str] = None

@router.get("/api/media/models")
def api_get_media_models():
    """Elenco modelli di generazione immagini disponibili con stato cache locale."""
    return {"models": get_models_with_cache_status()}

class CustomImageModelRequest(BaseModel):
    repo_id: str
    est_gb: Optional[float] = 7.0
    arch: Optional[str] = "Diffusers"
    is_turbo: Optional[bool] = False

@router.post("/api/media/custom-models")
def api_register_custom_image_model(req: CustomImageModelRequest):
    repo_id = (req.repo_id or "").strip()
    if not re.match(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$", repo_id):
        raise HTTPException(status_code=400, detail="Specifica un repository HF valido (es. org/modello).")
    est_gb = 7.0 if req.est_gb is None else float(req.est_gb)
    if est_gb <= 0 or est_gb > 500:
        raise HTTPException(status_code=400, detail="La dimensione stimata (est_gb) deve essere positiva.")
    return register_custom_image_model(
        repo_id=repo_id,
        est_gb=est_gb,
        arch=(req.arch or "Diffusers").strip() or "Diffusers",
        is_turbo=bool(req.is_turbo),
    )

@router.get("/api/media/loras")
def api_get_media_loras():
    """Elenco file LoRA (.safetensors) scoperti localmente."""
    return {"loras": list_available_loras()}

@router.get("/api/media/status")
def api_get_media_status():
    """Stato in tempo reale della generazione o swap VRAM."""
    return get_job_status()


@router.get("/api/media/jobs/{job_id}")
def api_get_media_job(job_id: str):
    """Consulta lo stato isolato di una specifica generazione per job_id (con retention limitata)."""
    job = get_job_by_id(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job media '{job_id}' non trovato o scaduto.")
    return job

class EnhancePromptRequest(BaseModel):
    prompt: str
    target_model: Optional[str] = "generic"

@router.post("/api/media/enhance-prompt")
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

@router.post("/api/media/cancel")
def api_cancel_media(job_id: Optional[str] = None):
    """Annulla la generazione o il download in corso (opzionalmente filtrato per job_id)."""
    return cancel_media_job(job_id=job_id)

@router.post("/api/media/generate")
async def api_generate_image(req: ImageGenerateRequest):
    """Avvia la generazione o modifica di un'immagine con il modello selezionato."""
    if not req.prompt or not req.prompt.strip():
        raise HTTPException(status_code=400, detail="Il prompt non può essere vuoto.")
    if (req.mask_image or "").strip() and not (req.input_image or "").strip():
        raise HTTPException(status_code=400, detail="Per l'inpainting serve prima caricare l'immagine originale.")
    res = await start_image_generation(
        prompt=req.prompt.strip(),
        model_id=req.model_id,
        aspect_ratio=req.aspect_ratio or "1:1",
        steps=req.steps,
        guidance=req.guidance,
        seed=req.seed,
        input_image=req.input_image,
        denoise=req.denoise,
        lora=req.lora,
        lora_scale=req.lora_scale,
        mask_image=req.mask_image,
    )
    if not res.get("success") and res.get("error_code") == "unknown_model":
        raise HTTPException(status_code=400, detail=res.get("error") or "Modello immagine non valido.")
    return res

class MediaTicketRequest(BaseModel):
    filename: str
    ttl: Optional[int] = None

@router.post("/api/media/ticket")
def api_create_media_ticket(req: MediaTicketRequest):
    """Spec Fase 1.4: emette un ticket HMAC breve per un file multimediale.
    La rotta e' protetta dal token API standard (middleware)."""
    try:
        return create_media_ticket(req.filename, req.ttl or 300)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/api/media/gallery")
def api_get_media_gallery():
    """Recupera la galleria delle immagini generate localmente.
    Ogni item include un ticket HMAC breve (file_ticket) per l'apertura diretta."""
    images = get_gallery_list()
    for img in images:
        try:
            tk = create_media_ticket(img.get("filename") or "")
            img["file_ticket"] = tk["ticket"]
            img["file_ticket_expires_at"] = tk["expires_at"]
        except ValueError:
            img["file_ticket"] = ""
            img["file_ticket_expires_at"] = 0
    return {"images": images}

@router.delete("/api/media/gallery/{img_id}")
def api_delete_media_image(img_id: str):
    """Cancella un'immagine dalla galleria locale."""
    success = remove_gallery_item(img_id)
    if not success:
        raise HTTPException(status_code=404, detail="Immagine non trovata.")
    return {"success": True}

@router.get("/api/media/file/{filename}")
def api_serve_media_file(filename: str, ticket: str = ""):
    """Serve il file immagine generato o di input in modo sicuro contro path traversal.
    Autenticazione: ticket HMAC breve (spec Fase 1.4) oppure token API via middleware."""
    safe_name = os.path.basename(filename)
    if not safe_name or safe_name != filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Nome file non valido.")

    if ticket:
        if not verify_media_ticket(ticket, safe_name):
            raise HTTPException(status_code=403, detail="Ticket multimediale non valido o scaduto.")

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

