"""Gateway OpenAI-compatibile: espone /v1/models e /v1/chat/completions.

Permette a qualsiasi client (OpenAI SDK, UI di terze parti, script) di usare
OmniLocal come drop-in replacement dell'API OpenAI: le richieste vengono
inoltrate al target LLM attivo (llama.cpp locale, Strata o provider API
esterno) nello stesso formato, in streaming SSE o non.

Auth: header `Authorization: Bearer <token API>` (oppure X-OmniLocal-Token).
Se nessun token e' configurato il gateway e' aperto, come le rotte /api/*.
"""
import asyncio
import base64
import hmac
import json
import math
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

import llm_providers
import pro_bridge
from database import get_settings
from llama_manager import llama_manager
from media_tickets import create_media_ticket
from server_core import get_configured_api_token
from services.request_auth import resolve_active_owner_id

media_engine = pro_bridge.optional_import("media_engine")
MEDIA_DIR = getattr(media_engine, "MEDIA_DIR", None)
start_image_generation = getattr(media_engine, "start_image_generation", None)

router = APIRouter()


class _GVMessage(BaseModel):
    role: str
    content: Any = ""


class _GVChatRequest(BaseModel):
    model: Optional[str] = None
    messages: List[_GVMessage] = []
    stream: bool = False
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None


class _GVImageRequest(BaseModel):
    prompt: str = ""
    model: Optional[str] = None
    size: Optional[str] = "1024x1024"
    n: int = 1
    response_format: Optional[str] = "b64_json"
    seed: Optional[int] = None
    style: Optional[str] = None  # accettato per compatibilita', ignorato dal motore locale
    quality: Optional[str] = None  # accettato per compatibilita', ignorato dal motore locale


DEFAULT_IMAGE_MODEL = "FLUX.2-klein-9B"
IMAGE_JOB_TIMEOUT_SEC = 600


def _size_to_aspect(size: Optional[str]) -> str:
    """Mappa una size OpenAI WxH al rapporto d'aspetto piu' vicino del motore media."""
    ratios = {"1:1": 1.0, "16:9": 16 / 9, "9:16": 9 / 16, "4:3": 4 / 3, "3:4": 3 / 4}
    try:
        w_str, h_str = (size or "1024x1024").lower().split("x", 1)
        ratio = int(w_str) / max(1, int(h_str))
    except Exception:
        return "1:1"
    return min(ratios, key=lambda k: abs(math.log(ratio / ratios[k])))


def _err(status: int, message: str, err_type: str, code: Optional[Any] = None) -> JSONResponse:
    """Errore nel formato OpenAI: {"error": {message, type, code?}}."""
    if status < 400 or status > 599:
        status = 502
    err: Dict[str, Any] = {"message": message, "type": err_type}
    if code is not None:
        err["code"] = code
    return JSONResponse(status_code=status, content={"error": err})


def _auth_error_or_none(request: Request) -> Optional[JSONResponse]:
    token = get_configured_api_token()
    if not token:
        return None  # API aperta: stesso comportamento del middleware /api/*
    auth_header = request.headers.get("Authorization", "")
    bearer = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
    provided = bearer or request.headers.get("X-OmniLocal-Token", "").strip()
    if not provided or not hmac.compare_digest(provided, token):
        return _err(401, "Invalid API key: token OmniLocal mancante o non valido.", "authentication_error")
    return None


def _is_gateway_local_only(request: Request, settings: Dict[str, Any]) -> bool:
    """Return True if local_only privacy lock is active via header, settings, or adaptive profile."""
    hdr = request.headers.get("X-Omniko-Local-Only", "").strip().lower()
    if hdr in ("1", "true", "yes", "on"):
        return True
    if str(settings.get("local_only") or "").strip().lower() in ("1", "true", "yes", "on"):
        return True
    try:
        owner_id = resolve_active_owner_id(request, None)
        from features.profile import service as profile_service
        prof = profile_service.get_adaptive_profile(owner_id).get("profile") or {}
        if bool(prof.get("local_only")):
            return True
    except Exception:
        pass
    return False


@router.get("/v1/models")
def api_v1_models(request: Request):
    err = _auth_error_or_none(request)
    if err:
        return err
    settings = get_settings()
    raw_target = llm_providers.resolve_active_llm_target(settings, llama_manager)
    privacy = llm_providers.enforce_local_only_target(
        raw_target,
        settings,
        llama_manager,
        require_local_only=_is_gateway_local_only(request, settings),
    )
    target = privacy["target"]
    model_id = (target.get("model_id") or "omnilocal-local").strip()
    if privacy.get("blocked"):
        model_id = "omnilocal-local"
    return {
        "object": "list",
        "data": [
            {
                "id": model_id,
                "object": "model",
                "created": int(time.time()),
                "owned_by": "omnilocal",
            },
            {
                "id": DEFAULT_IMAGE_MODEL,
                "object": "model",
                "created": int(time.time()),
                "owned_by": "omnilocal",
            },
        ],
    }


@router.post("/v1/chat/completions")
async def api_v1_chat_completions(request: Request):
    err = _auth_error_or_none(request)
    if err:
        return err
    try:
        body = await request.json()
    except Exception:
        return _err(400, "JSON body non valido", "invalid_request_error")
    try:
        req = _GVChatRequest.model_validate(body)
    except Exception as e:
        return _err(400, f"Parametri non validi: {e}", "invalid_request_error")
    if not req.messages:
        return _err(400, "Il campo 'messages' e' obbligatorio e non puo' essere vuoto", "invalid_request_error")

    settings = get_settings()
    raw_target = llm_providers.resolve_active_llm_target(settings, llama_manager, requested_model=req.model)
    privacy = llm_providers.enforce_local_only_target(
        raw_target,
        settings,
        llama_manager,
        require_local_only=_is_gateway_local_only(request, settings),
    )
    if privacy.get("blocked"):
        return _err(
            403,
            privacy.get("reason")
            or "Privacy Lock (local_only) active: external LLM providers are blocked on /v1/chat/completions.",
            "privacy_error",
            code="local_only_blocked",
        )
    target = privacy["target"]
    if target.get("is_local_llama") and not llama_manager.check_health():
        return _err(503, "Motore LLM locale non pronto (modello in caricamento?). Riprova tra poco.", "server_error")
    if not target.get("configured") or not str(target.get("v1_url") or "").strip():
        return _err(503, f"Provider '{target.get('provider', 'local')}' non configurato o modello mancante.", "server_error")

    temperature = req.temperature if req.temperature is not None else float(settings.get("temperature", 0.7))
    max_tokens = req.max_tokens if req.max_tokens is not None else int(settings.get("max_tokens", 4096))
    payload: Dict[str, Any] = {
        "model": target.get("model_id") or "omnilocal-local",
        "messages": [{"role": m.role, "content": m.content} for m in req.messages],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": req.stream,
    }
    if req.stream:
        payload["stream_options"] = {"include_usage": True}

    upstream_url = f"{str(target['v1_url']).rstrip('/')}/chat/completions"
    headers = target.get("headers") or {"Content-Type": "application/json"}

    if not req.stream:
        try:
            async with httpx.AsyncClient(timeout=300.0) as client:
                resp = await client.post(upstream_url, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            return _err(502, f"Upstream LLM non raggiungibile: {exc}", "upstream_error")
        if resp.status_code != 200:
            return _err(resp.status_code, f"Upstream error HTTP {resp.status_code}: {resp.text[:500]}", "upstream_error")
        try:
            return JSONResponse(content=resp.json())
        except Exception:
            return _err(502, "Risposta upstream non valida (non e' JSON)", "upstream_error")

    # Streaming SSE: pass-through fedele del formato OpenAI upstream.
    async def _stream():
        try:
            async with httpx.AsyncClient(timeout=300.0) as client:
                async with client.stream("POST", upstream_url, json=payload, headers=headers) as resp:
                    if resp.status_code != 200:
                        text = (await resp.aread()).decode(errors="replace")[:500]
                        yield f"data: {json.dumps({'error': {'message': f'Upstream error HTTP {resp.status_code}: {text}', 'type': 'upstream_error'}})}\n\n"
                        yield "data: [DONE]\n\n"
                        return
                    async for line in resp.aiter_lines():
                        line = line.strip()
                        if not line:
                            continue
                        yield f"{line}\n\n"
        except httpx.HTTPError as exc:
            yield f"data: {json.dumps({'error': {'message': f'Upstream LLM non raggiungibile: {exc}', 'type': 'upstream_error'}})}\n\n"
            yield "data: [DONE]\n\n"

    return StreamingResponse(_stream(), media_type="text/event-stream")


@router.post("/v1/images/generations")
async def api_v1_images_generations(request: Request):
    """Generazione immagini OpenAI-compatibile sul motore media locale.

    Formato: POST {"prompt": ..., "model"?: ..., "size"?: "1024x1024",
    "n"?: 1, "response_format"?: "b64_json"|"url", "seed"?: int}.
    La generazione e' sincrona dal punto di vista del client: il job locale
    viene avviato e atteso (polling interno) fino a completamento.
    """
    err = _auth_error_or_none(request)
    if err:
        return err
    try:
        body = await request.json()
    except Exception:
        return _err(400, "JSON body non valido", "invalid_request_error")
    try:
        req = _GVImageRequest.model_validate(body)
    except Exception as e:
        return _err(400, f"Parametri non validi: {e}", "invalid_request_error")
    if not (req.prompt or "").strip():
        return _err(400, "Il campo 'prompt' e' obbligatorio e non puo' essere vuoto", "invalid_request_error")
    fmt = (req.response_format or "b64_json").strip().lower()
    if fmt not in ("b64_json", "url"):
        return _err(400, "response_format deve essere 'b64_json' o 'url'", "invalid_request_error")
    n = max(1, min(4, int(req.n or 1)))
    model_id = (req.model or "").strip()
    if not model_id or model_id == "omnilocal-image":
        model_id = DEFAULT_IMAGE_MODEL
    aspect = _size_to_aspect(req.size)

    if media_engine is None or start_image_generation is None:
        return _err(
            501,
            "La generazione immagini richiede il modulo OmniLocal Pro (media_engine).",
            "not_implemented_error",
            code="pro_module_required",
        )
    data: List[Dict[str, Any]] = []
    created = int(time.time())
    for i in range(n):
        res = await start_image_generation(
            prompt=req.prompt.strip(),
            model_id=model_id,
            aspect_ratio=aspect,
            seed=(req.seed + i) if req.seed is not None else None,
        )
        if not res.get("success"):
            if res.get("error_code") == "unknown_model":
                return _err(
                    400,
                    str(res.get("error") or f"Modello immagine sconosciuto: '{model_id}'."),
                    "invalid_request_error",
                    code="model_not_found",
                )
            return _err(409, str(res.get("error") or "Motore media occupato: riprova tra poco."),
                        "server_error", code="media_busy")

        job_id = res.get("job_id") or (res.get("job") or {}).get("job_id")
        if job_id and media_engine.get_job_by_id(job_id) is not None:
            job = await media_engine.wait_for_image_job(
                job_id,
                timeout=IMAGE_JOB_TIMEOUT_SEC,
                on_disconnect=request.is_disconnected,
            )
        else:
            # Fallback compatibile per mock legacy che restituiscono direttamente il dict job gia' completato.
            job = dict(res.get("job") or {})

        status = job.get("status")
        if status == "cancelled":
            if job.get("disconnected"):
                return _err(499, "Richiesta annullata: client disconnesso.", "request_cancelled", code="client_disconnected")
            return _err(409, str(job.get("message") or "Generazione immagine annullata."), "request_cancelled", code="media_cancelled")
        if status == "timed_out":
            return _err(
                504,
                str(job.get("error") or f"Timeout generazione immagine ({int(IMAGE_JOB_TIMEOUT_SEC)}s): controlla lo stato in OmniLocal."),
                "upstream_error",
                code="media_timeout",
            )
        if status == "error":
            return _err(
                502,
                f"Generazione immagine fallita: {job.get('error') or job.get('message') or 'errore sconosciuto'}",
                "upstream_error",
            )
        if status != "done" or not job.get("result"):
            return _err(
                502,
                f"Stato finale generazione non valido: {status or 'sconosciuto'}",
                "upstream_error",
            )

        item = dict(job["result"])
        entry: Dict[str, Any] = {"revised_prompt": req.prompt.strip()}
        if fmt == "b64_json":
            path = Path(MEDIA_DIR) / str(item.get("filename") or "")
            if not path.is_file():
                return _err(502, "File immagine generato non trovato sul disco.", "upstream_error")
            entry["b64_json"] = base64.b64encode(path.read_bytes()).decode("ascii")
        else:
            url = str(item.get("url") or "")
            try:
                ticket = create_media_ticket(str(item.get("filename") or ""))["ticket"]
                base = str(request.base_url).rstrip("/")
                url = f"{base}/api/media/file/{item.get('filename')}?ticket={ticket}"
            except Exception:
                url = f"{str(request.base_url).rstrip('/')}/{url.lstrip('/')}" if url else url
            entry["url"] = url
        data.append(entry)

    return {"created": created, "data": data}