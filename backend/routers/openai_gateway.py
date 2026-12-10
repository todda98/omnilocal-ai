"""Gateway OpenAI-compatibile: espone /v1/models e /v1/chat/completions.

Permette a qualsiasi client (OpenAI SDK, UI di terze parti, script) di usare
OmniLocal come drop-in replacement dell'API OpenAI: le richieste vengono
inoltrate al target LLM attivo (llama.cpp locale, Strata o provider API
esterno) nello stesso formato, in streaming SSE o non.

Auth: header `Authorization: Bearer <token API>` (oppure X-OmniLocal-Token).
Se nessun token e' configurato il gateway e' aperto, come le rotte /api/*.
"""
import hmac
import json
import time
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

import llm_providers
from database import get_settings
from llama_manager import llama_manager
from server_core import get_configured_api_token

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


def _err(status: int, message: str, err_type: str, code: Optional[int] = None) -> JSONResponse:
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


@router.get("/v1/models")
def api_v1_models(request: Request):
    err = _auth_error_or_none(request)
    if err:
        return err
    settings = get_settings()
    target = llm_providers.resolve_active_llm_target(settings, llama_manager)
    model_id = (target.get("model_id") or "omnilocal-local").strip()
    return {
        "object": "list",
        "data": [
            {
                "id": model_id,
                "object": "model",
                "created": int(time.time()),
                "owned_by": "omnilocal",
            }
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
    target = llm_providers.resolve_active_llm_target(settings, llama_manager, requested_model=req.model)
    if target.get("is_local_llama") and not llama_manager.check_health():
        return _err(503, "Motore LLM locale non pronto (modello in caricamento?). Ripro' tra poco.", "server_error")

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

    upstream_url = f"{target['v1_url']}/chat/completions"
    headers = target.get("headers") or {"Content-Type": "application/json"}

    if not req.stream:
        async with httpx.AsyncClient(timeout=300.0) as client:
            resp = await client.post(upstream_url, json=payload, headers=headers)
        if resp.status_code != 200:
            return _err(resp.status_code, f"Upstream error HTTP {resp.status_code}: {resp.text[:500]}", "upstream_error")
        try:
            return JSONResponse(content=resp.json())
        except Exception:
            return _err(502, "Risposta upstream non valida (non e' JSON)", "upstream_error")

    # Streaming SSE: pass-through fedele del formato OpenAI upstream.
    async def _stream():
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

    return StreamingResponse(_stream(), media_type="text/event-stream")