"""Router: TTS/STT (pipeline locale + Qwen3-Omni live), voci e warmup."""
import asyncio
import base64
import json
import logging
import os
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel

import projects_manager
import voice_engine
from database import (
    add_message,
    get_conversation,
    get_messages,
    get_settings,
    save_settings,
    touch_conversation,
)
from llama_manager import llama_manager
from qwen_omni_engine import is_model_downloaded as is_omni_model_downloaded
from qwen_omni_engine import qwen_omni_manager
from server_core import ensure_llama_server

logger = logging.getLogger("unsloth_phone")
router = APIRouter()

@router.get("/api/voice/status")
def api_voice_status():
    ts_dns = projects_manager.detect_tailscale_dns()
    st = voice_engine.get_stt_status()
    st["tailscale_https_url"] = f"https://{ts_dns}:8443" if ts_dns else None
    return st


@router.get("/api/voice/languages")
def api_voice_languages():
    active_lang = voice_engine.normalize_language_code(get_settings().get("voice_language", "it"))
    return {"languages": voice_engine.list_supported_languages(), "active_language": active_lang}


@router.get("/api/voice/voices")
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


@router.post("/api/voice/warmup")
def api_voice_warmup(voice: Optional[str] = None):
    cfg = get_settings()
    lang = cfg.get("voice_language", "it")
    active = voice or cfg.get("tts_voice") or voice_engine.get_default_voice_for_language(lang)
    voice_engine.warmup_stt()
    voice_engine.warmup_tts(voice=active)
    return voice_engine.get_stt_status()


@router.get("/api/voice/qwen3/status")
def api_qwen3_tts_status():
    from qwen3_tts_engine import qwen3_tts_manager
    return qwen3_tts_manager.get_status()


@router.post("/api/voice/qwen3/warmup")
async def api_qwen3_tts_warmup():
    from qwen3_tts_engine import qwen3_tts_manager
    return await asyncio.to_thread(qwen3_tts_manager.start_warmup)


@router.post("/api/voice/qwen3/unload")
async def api_qwen3_tts_unload():
    from qwen3_tts_engine import qwen3_tts_manager
    return await asyncio.to_thread(qwen3_tts_manager.unload)


class TtsRequest(BaseModel):
    text: str
    speed: float = 1.05
    voice: Optional[str] = None
    language: Optional[str] = None


@router.post("/api/voice/tts")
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


@router.post("/api/voice/stt")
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


@router.get("/api/voice/omni/status")
def api_qwen_omni_status():
    return qwen_omni_manager.get_status()


@router.post("/api/voice/omni/warmup")
async def api_qwen_omni_warmup(model: Optional[str] = None):
    chosen_model = (model or get_settings().get("omni_model") or "Qwen/Qwen2.5-Omni-3B").strip()
    if model and chosen_model:
        save_settings({"omni_model": chosen_model})
    return await asyncio.to_thread(qwen_omni_manager.start_warmup, chosen_model, llama_manager)


@router.post("/api/voice/omni/unload")
async def api_qwen_omni_unload(restore_llm: bool = False):
    st = await asyncio.to_thread(qwen_omni_manager.unload)
    if restore_llm:
        asyncio.create_task(asyncio.to_thread(ensure_llama_server))
    return st


@router.post("/api/voice/omni/chat")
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


