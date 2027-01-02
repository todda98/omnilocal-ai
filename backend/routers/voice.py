"""Router: TTS/STT (pipeline locale + Qwen3-Omni live), voci e warmup."""
import asyncio
import base64
import hmac
import json
import logging
import os
import re
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

import net_utils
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
from qwen_omni_engine import (
    get_free_vram_gb,
    is_model_downloaded as is_omni_model_downloaded,
    pick_omni_model,
)
from qwen_omni_engine import qwen_omni_manager
from server_core import ensure_llama_server, get_configured_api_token

logger = logging.getLogger("omnilocal")
router = APIRouter()

@router.get("/api/voice/status")
def api_voice_status():
    ts_dns = net_utils.detect_tailscale_dns()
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
    instruct: Optional[str] = None
    voice_style: Optional[Dict[str, Any]] = None
    local_only: bool = False


class VoiceDesignRequest(BaseModel):
    instruct: str
    text: str = "Hello! I am your custom voice, ready to work together."
    language: Optional[str] = "it"
    save_name: Optional[str] = None


@router.get("/api/voice/custom-voices")
def api_list_custom_voices():
    return {"voices": voice_engine.list_custom_voices()}


@router.get("/api/voice/styles")
def api_list_voice_styles():
    return {"presets": voice_engine.list_voice_style_presets()}


@router.post("/api/voice/qwen3/design")
async def api_qwen3_voice_design(req: VoiceDesignRequest):
    instruct = (req.instruct or "").strip()
    text = (req.text or "").strip()
    if len(instruct) < 4 or not text:
        raise HTTPException(status_code=400, detail="Servono descrizione della voce (instruct) e frase di prova.")
    cfg = get_settings()
    lang_code = voice_engine.normalize_language_code(req.language or cfg.get("voice_language", "it"))
    qwen_lang = voice_engine.get_language_meta(lang_code)["qwen3_name"]
    from qwen3_tts_engine import qwen3_tts_manager

    try:
        wav_bytes = await asyncio.to_thread(qwen3_tts_manager.synthesize_design, text[:600], instruct[:600], qwen_lang)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Errore VoiceDesign Qwen3-TTS: {e}")
    if not wav_bytes:
        raise HTTPException(status_code=500, detail="Nessun audio generato da VoiceDesign.")

    saved_voice = None
    if (req.save_name or "").strip():
        saved_voice = voice_engine.save_custom_voice_wav(
            req.save_name.strip(),
            wav_bytes,
            source="voicedesign",
            ref_text=text,
            instruct=instruct,
        )
    return {
        "ok": True,
        "wav_b64": base64.b64encode(wav_bytes).decode("ascii"),
        "saved_voice": saved_voice,
    }


@router.post("/api/voice/custom-voices")
async def api_upload_custom_voice(
    request: Request,
    name: str,
    ref_text: str = "",
    start_time: str = "0",
    duration: float = 10.0,
    clean_audio: bool = True,
    source: str = "upload",
    instruct: str = "",
):
    raw_bytes = await request.body()
    if not raw_bytes or len(raw_bytes) < 256:
        raise HTTPException(status_code=400, detail="File audio troppo piccolo o vuoto.")
    if len(raw_bytes) > 60 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File massimo 60 MB (usa una clip pulita di 5-15 secondi).")
    try:
        start_s = voice_engine.parse_timestamp_seconds(start_time)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    dur_s = min(max(float(duration or 10.0), 3.0), 15.0)
    try:
        wav_bytes = await asyncio.to_thread(
            voice_engine.normalize_audio_to_wav24k,
            raw_bytes,
            max_seconds=dur_s,
            start_seconds=start_s,
            clean_voice=bool(clean_audio),
        )
    except voice_engine.AudioBackendUnavailableError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Impossibile decodificare l'audio: {e}")

    transcript = (ref_text or "").strip()
    if not transcript:
        try:
            stt_res = await asyncio.to_thread(voice_engine.transcribe_audio, wav_bytes, "audio/wav", "it")
            transcript = str((stt_res or {}).get("text") or "").strip()
        except Exception:
            transcript = ""

    clean_src = "voicedesign" if (source or "").strip().lower() == "voicedesign" else "upload"
    saved = voice_engine.save_custom_voice_wav(
        name,
        wav_bytes,
        source=clean_src,
        ref_text=transcript,
        instruct=(instruct or "").strip(),
    )
    return {"ok": True, "voice": saved}


class CustomVoiceUrlRequest(BaseModel):
    url: str
    name: str
    start_time: str = "0"
    duration: float = 10.0
    ref_text: str = ""
    clean_audio: bool = True


@router.post("/api/voice/custom-voices/from-url")
async def api_create_custom_voice_from_url(req: CustomVoiceUrlRequest):
    if not (req.name or "").strip():
        raise HTTPException(status_code=400, detail="Inserisci un nome per la voce clonata.")
    try:
        start_s = voice_engine.parse_timestamp_seconds(req.start_time)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    try:
        wav_bytes, clip_meta = await asyncio.to_thread(
            voice_engine.extract_youtube_voice_clip,
            req.url,
            start_seconds=start_s,
            duration_seconds=req.duration,
            clean_voice=bool(req.clean_audio),
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Errore estrazione audio dal link: {e}")

    transcript = (req.ref_text or "").strip()
    if not transcript:
        try:
            stt_res = await asyncio.to_thread(voice_engine.transcribe_audio, wav_bytes, "audio/wav", "it")
            transcript = str((stt_res or {}).get("text") or "").strip()
        except Exception:
            transcript = ""

    saved = voice_engine.save_custom_voice_wav(
        req.name,
        wav_bytes,
        source="youtube",
        ref_text=transcript,
    )
    return {"ok": True, "voice": saved, "clip_meta": clip_meta}


@router.get("/api/voice/custom-voices/{voice_id}/sample")
def api_get_custom_voice_sample(voice_id: str):
    wav_path = voice_engine.get_custom_voice_wav_path(voice_id)
    if not wav_path:
        raise HTTPException(status_code=404, detail="Campione audio custom non trovato.")
    return FileResponse(str(wav_path), media_type="audio/wav", headers={"Cache-Control": "no-store"})


class CustomVoiceUpdateRequest(BaseModel):
    name: Optional[str] = None
    ref_text: Optional[str] = None


class VoiceVisibilityRequest(BaseModel):
    voice_id: Optional[str] = None
    hidden: Optional[bool] = None
    action: Optional[str] = None  # "keep_only_italian" | "show_all"


class Qwen3CloneSizeRequest(BaseModel):
    size: str = "1.7B"  # "1.7B" | "0.6B"


@router.get("/api/voice/manage")
def api_manage_voices():
    from lux_tts_engine import luxtts_manager
    from qwen3_tts_engine import qwen3_tts_manager
    cfg = get_settings()
    return {
        "voices": voice_engine.list_available_voices(include_hidden=True),
        "hidden_ids": sorted(voice_engine.get_hidden_voice_ids()),
        "qwen3_status": qwen3_tts_manager.get_status(),
        "qwen3_clone_size": str(cfg.get("qwen3_clone_size") or "1.7B"),
        "luxtts_status": luxtts_manager.get_status(),
    }


@router.get("/api/voice/luxtts/status")
def api_luxtts_status():
    from lux_tts_engine import luxtts_manager
    return luxtts_manager.get_status()


@router.post("/api/voice/luxtts/install")
def api_luxtts_install():
    from lux_tts_engine import luxtts_manager
    return luxtts_manager.start_install()


@router.post("/api/voice/luxtts/unload")
def api_luxtts_unload():
    from lux_tts_engine import luxtts_manager
    return luxtts_manager.unload()


@router.post("/api/voice/visibility")
def api_update_voice_visibility(req: VoiceVisibilityRequest):
    cur = voice_engine.get_hidden_voice_ids()
    all_v = voice_engine.list_available_voices(include_hidden=True)
    if req.action == "show_all":
        next_hidden: List[str] = []
    elif req.action == "keep_only_italian":
        next_hidden = [
            v["id"]
            for v in all_v
            if not v.get("is_custom") and v.get("lang") not in ("it", "all")
        ]
    elif req.voice_id:
        if req.hidden:
            cur.add(req.voice_id.strip())
        else:
            cur.discard(req.voice_id.strip())
        next_hidden = sorted(cur)
    else:
        raise HTTPException(status_code=400, detail="Specifica voice_id oppure action.")

    saved_hidden = voice_engine.set_hidden_voice_ids(next_hidden)
    return {
        "ok": True,
        "hidden_ids": saved_hidden,
        "voices": voice_engine.list_available_voices(include_hidden=True),
    }


@router.post("/api/voice/qwen3/clone-size")
def api_set_qwen3_clone_size(req: Qwen3CloneSizeRequest):
    size = "0.6B" if (req.size or "").strip().upper() == "0.6B" else "1.7B"
    save_settings({"qwen3_clone_size": size})
    from qwen3_tts_engine import qwen3_tts_manager
    return {"ok": True, "qwen3_clone_size": size, "qwen3_status": qwen3_tts_manager.get_status()}


@router.put("/api/voice/custom-voices/{voice_id}")
def api_update_custom_voice(voice_id: str, req: CustomVoiceUpdateRequest):
    updated = voice_engine.update_custom_voice(voice_id, name=req.name, ref_text=req.ref_text)
    if not updated:
        raise HTTPException(status_code=404, detail="Voce custom non trovata.")
    return {"ok": True, "voice": updated}


@router.delete("/api/voice/custom-voices/{voice_id}")
def api_delete_custom_voice(voice_id: str):
    ok = voice_engine.delete_custom_voice(voice_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Voce custom non trovata.")
    return {"deleted": True, "id": voice_id}


@router.post("/api/voice/tts")
async def api_voice_tts(req: TtsRequest, request: Request):
    if not (req.text or "").strip():
        raise HTTPException(status_code=400, detail="Testo vuoto")
    cfg = get_settings()
    effective_local_only = bool(req.local_only) or (
        str(cfg.get("local_only") or "").strip().lower() in ("1", "true", "yes", "on")
    )
    if not effective_local_only:
        try:
            from features.profile import service as profile_service
            from services.request_auth import resolve_active_owner_id

            owner_id = resolve_active_owner_id(request, None)
            prof = profile_service.get_adaptive_profile(owner_id).get("profile") or {}
            if bool(prof.get("local_only")):
                effective_local_only = True
        except Exception:
            pass
    lang = voice_engine.normalize_language_code(req.language or cfg.get("voice_language", "it"))
    chosen_voice = (req.voice or cfg.get("tts_voice") or voice_engine.get_default_voice_for_language(lang)).strip()
    try:
        wav_bytes = await asyncio.to_thread(
            voice_engine.synthesize_speech,
            req.text,
            req.speed,
            chosen_voice,
            lang,
            req.instruct,
            req.voice_style,
            local_only=effective_local_only,
        )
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
    st = dict(qwen_omni_manager.get_status())
    st["free_vram_gb"] = get_free_vram_gb()
    return st


@router.post("/api/voice/omni/warmup")
async def api_qwen_omni_warmup(model: Optional[str] = None):
    chosen_model = (model or get_settings().get("omni_model") or "Qwen/Qwen2.5-Omni-3B").strip()
    pick = pick_omni_model(chosen_model)
    if not pick["model"]:
        raise HTTPException(status_code=503, detail=pick["note"])
    final_model = pick["model"]
    if model and final_model:
        save_settings({"omni_model": final_model})
    res = await asyncio.to_thread(qwen_omni_manager.start_warmup, final_model, llama_manager, pick["quant"])
    if isinstance(res, dict) and pick["note"]:
        res = {**res, "auto_note": pick["note"]}
    return res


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
    local_only: bool = False,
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
            if payload.get("local_only"):
                local_only = True
            raw_bytes = base64.b64decode(b64) if b64 else b""
        except Exception:
            raise HTTPException(status_code=400, detail="Payload JSON audio Qwen-Omni non valido")

    settings_dict = get_settings()
    chosen_lang = voice_engine.normalize_language_code(req_lang or settings_dict.get("voice_language", "it"))
    chosen_speaker = (speaker or settings_dict.get("omni_speaker") or voice_engine.get_default_voice_for_language(chosen_lang)).strip()
    st = qwen_omni_manager.get_status()
    if not st["loaded"]:
        chosen_model = (model_id or settings_dict.get("omni_model") or "Qwen/Qwen2.5-Omni-3B").strip()
        pick = pick_omni_model(chosen_model)
        if not pick["model"]:
            raise HTTPException(status_code=503, detail=pick["note"])
        if st["state"] not in ("downloading", "loading"):
            await asyncio.to_thread(qwen_omni_manager.start_warmup, pick["model"], llama_manager, pick["quant"])
        detail = st.get("message") or "Caricamento Qwen-Omni sulla GPU in corso..."
        if pick["note"]:
            detail = f"{pick['note']} {detail}".strip()
        raise HTTPException(status_code=503, detail=detail)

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

    reply_text = voice_engine.truncate_repeated_sentences((res.get("text") or "").strip())
    wav_b64 = res.get("wav_b64") or ""
    sample_rate = res.get("sample_rate") or 24000

    # Voce multilingua naturale (Edge Neural / Qwen3-TTS 1.7B / Piper fallback) sul cervello audio Qwen-Omni
    if reply_text and chosen_speaker.startswith(("edge:", "qwen3:", "piper:", "tars:")):
        try:
            wav_bytes = await asyncio.to_thread(
                voice_engine.synthesize_speech,
                reply_text,
                1.05,
                chosen_speaker,
                chosen_lang,
                local_only=local_only,
            )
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


# --- WebSocket voce live (Fase 1 + Fase 2 streaming + OL-09 turni isolati) -----
# Connessione persistente per la sessione live: il microfono invia chunk binari
# in streaming, il server esegue Qwen-Omni e restituisce testo + wav a frammenti.
# OL-09: ogni turno ha un oggetto dedicato (_VoiceWsTurn) con turn_id, coda token
# e stato di cancellazione indipendenti. Un nuovo `start` non riabilita mai un
# turno scartato; politica coda max 1 turno in attesa, altrimenti `busy`.
MAX_WS_AUDIO_BUF = 8 * 1024 * 1024


class _VoiceWsTurn:
    """Stato isolato di un singolo turno vocale WebSocket."""

    __slots__ = (
        "turn_id",
        "audio",
        "mime",
        "ctrl",
        "token_q",
        "cancelled",
        "disconnected",
        "loop_cut",
        "cancel_sent",
    )

    def __init__(self, turn_id: str, audio: bytes, mime: str, ctrl: Dict[str, Any]) -> None:
        self.turn_id = turn_id
        self.audio = audio
        self.mime = mime
        self.ctrl = dict(ctrl)
        self.token_q: asyncio.Queue = asyncio.Queue()
        self.cancelled: bool = False
        self.disconnected: bool = False
        self.loop_cut: bool = False
        self.cancel_sent: bool = False

    def is_aborted(self) -> bool:
        return self.cancelled or self.disconnected

    def mark_cancelled(self, *, disconnected: bool = False) -> None:
        self.cancelled = True
        if disconnected:
            self.disconnected = True
        try:
            self.token_q.put_nowait(None)
        except Exception:
            pass


async def _ws_send_json_safe(
    websocket: WebSocket,
    send_lock: asyncio.Lock,
    payload: Dict[str, Any],
) -> bool:
    async with send_lock:
        try:
            await websocket.send_json(payload)
            return True
        except Exception:
            return False


async def _ws_send_bytes_safe(
    websocket: WebSocket,
    send_lock: asyncio.Lock,
    data: bytes,
) -> bool:
    async with send_lock:
        try:
            await websocket.send_bytes(data)
            return True
        except Exception:
            return False


async def _forward_ws_tokens(
    turn: _VoiceWsTurn,
    websocket: WebSocket,
    send_lock: asyncio.Lock,
) -> None:
    """Inoltra i token del singolo turno al client con guardia anti-loop: se la
    stessa frase compare gia' 3 volte, annulla questo turno (e solo questo) e
    smette di inoltrare."""
    buf = ""
    seen: Dict[str, int] = {}
    while True:
        msg = await turn.token_q.get()
        if msg is None:
            break
        if turn.is_aborted():
            continue
        text = str(msg.get("text") or "")
        buf += text
        parts = re.split(r"(?<=[.!?])\s+", buf)
        looped = False
        for sent in parts[:-1]:
            key = re.sub(r"[^a-z0-9àèéìòù ]", "", sent.lower()).strip()
            if len(key) >= 12:
                seen[key] = seen.get(key, 0) + 1
                if seen[key] >= 3:
                    looped = True
                    break
        if looped:
            turn.loop_cut = True
            turn.mark_cancelled()
            logger.warning(
                "[voice ws] loop di ripetizione tagliato (turn=%s): %s",
                turn.turn_id,
                parts[-2][:120] if len(parts) > 1 else buf[:120],
            )
            continue
        buf = parts[-1] if parts else ""
        if turn.is_aborted():
            continue
        ok = await _ws_send_json_safe(
            websocket,
            send_lock,
            {"type": "token", "turn_id": turn.turn_id, "text": text},
        )
        if not ok:
            turn.mark_cancelled(disconnected=True)
            break


async def _run_omni_ws_turn(
    websocket: WebSocket,
    turn: _VoiceWsTurn,
    send_lock: asyncio.Lock,
) -> None:
    if turn.is_aborted():
        return

    ctrl = turn.ctrl
    audio = turn.audio
    mime = turn.mime
    settings_dict = get_settings()
    chosen_lang = voice_engine.normalize_language_code(
        str(ctrl.get("language") or "") or settings_dict.get("voice_language", "it")
    )
    chosen_speaker = (
        str(ctrl.get("speaker") or "")
        or settings_dict.get("omni_speaker")
        or voice_engine.get_default_voice_for_language(chosen_lang)
    ).strip()
    model_in = str(ctrl.get("model_id") or "").strip()
    ws_local_only = str(ctrl.get("local_only") or "").strip().lower() in ("1", "true", "yes", "on")

    st = qwen_omni_manager.get_status()
    if not st["loaded"]:
        chosen_model = model_in or settings_dict.get("omni_model") or "Qwen/Qwen2.5-Omni-3B"
        pick = pick_omni_model(chosen_model)
        if not pick["model"]:
            await _ws_send_json_safe(
                websocket,
                send_lock,
                {"type": "error", "turn_id": turn.turn_id, "detail": pick["note"]},
            )
            return
        if st["state"] not in ("downloading", "loading"):
            await asyncio.to_thread(qwen_omni_manager.start_warmup, pick["model"], llama_manager, pick["quant"])
        detail = st.get("message") or "Caricamento Qwen-Omni sulla GPU in corso..."
        if pick["note"]:
            detail = f"{pick['note']} {detail}".strip()
        await _ws_send_json_safe(
            websocket,
            send_lock,
            {"type": "error", "turn_id": turn.turn_id, "detail": detail},
        )
        return

    history: List[Dict[str, Any]] = []
    cid = (str(ctrl.get("conversation_id") or "")).strip() or None
    if cid:
        conv = get_conversation(cid)
        if conv:
            history = get_messages(cid)[-8:]
        else:
            cid = None

    loop = asyncio.get_running_loop()

    # Meteo a voce: Qwen-Omni non ha accesso a internet e direbbe di "non avere
    # accesso alle previsioni". Se la domanda riguarda il meteo, la trascriviamo
    # al volo con Whisper e iniettiamo dati reali Open-Meteo nel system prompt.
    ws_system_prompt = ""
    web_on = str(settings_dict.get("web_search", "off")).strip().lower() == "on"
    if (not ws_local_only) and web_on and audio and len(audio) >= 256 and not turn.is_aborted():
        try:
            from ml_client import ml_client as _mlc
            if _mlc.stt_ready:
                transcript = ""
                try:
                    tr = await asyncio.wait_for(
                        asyncio.to_thread(voice_engine.transcribe_audio, audio, mime, chosen_lang),
                        timeout=6.0,
                    )
                    transcript = str((tr or {}).get("text") or "").strip()
                except Exception:
                    transcript = ""
                if transcript and re.search(
                    r"\b(meteo|prevision[ei]|tempo|pioggia|piove|neve|nevica|grandine|tempesta)\b",
                    transcript.lower(),
                ):
                    import weather as weather_mod
                    try:
                        wx = await asyncio.wait_for(
                            asyncio.to_thread(weather_mod.get_weather_context, transcript),
                            timeout=8.0,
                        )
                    except Exception:
                        wx = ""
                    if wx:
                        ws_system_prompt = (
                            "[DATI METEO REALI E AGGIORNATI (fonte Open-Meteo) - DA USARE PER RISPONDERE]:\n"
                            f"{wx}\n\n"
                            "[ISTRUZIONE CRITICA: l'utente ha chiesto del meteo a voce; queste previsioni sono "
                            "reali e a tua disposizione: usale per rispondere. NON dire di non avere accesso "
                            "alle previsioni o a internet.]"
                        )
        except Exception:
            ws_system_prompt = ""

    if turn.is_aborted():
        if not turn.disconnected and not turn.cancel_sent:
            turn.cancel_sent = True
            await _ws_send_json_safe(websocket, send_lock, {"type": "cancelled", "turn_id": turn.turn_id})
        return

    def _on_token_event(msg: Dict[str, Any]) -> None:
        if turn.is_aborted():
            return
        try:
            loop.call_soon_threadsafe(turn.token_q.put_nowait, msg)
        except Exception:
            pass

    fwd_task = asyncio.create_task(_forward_ws_tokens(turn, websocket, send_lock))
    res: Optional[Dict[str, Any]] = None
    worker_err: Optional[Exception] = None
    try:
        res = await asyncio.to_thread(
            qwen_omni_manager.chat_audio_turn,
            audio,
            mime,
            "",
            history,
            chosen_speaker,
            ws_system_prompt,
            320,
            chosen_lang,
            on_event=_on_token_event,
        )
    except Exception as e:
        worker_err = e
    finally:
        try:
            turn.token_q.put_nowait(None)
        except Exception:
            pass
        try:
            await fwd_task
        except asyncio.CancelledError:
            pass
        except Exception:
            pass

    if turn.is_aborted():
        if not turn.disconnected and not turn.cancel_sent:
            turn.cancel_sent = True
            await _ws_send_json_safe(websocket, send_lock, {"type": "cancelled", "turn_id": turn.turn_id})
        return

    if worker_err is not None:
        await _ws_send_json_safe(
            websocket,
            send_lock,
            {"type": "error", "turn_id": turn.turn_id, "detail": f"Errore Qwen-Omni: {worker_err}"},
        )
        return

    if not res or res.get("empty_audio"):
        await _ws_send_json_safe(websocket, send_lock, {"type": "empty_audio", "turn_id": turn.turn_id})
        return

    reply_text = voice_engine.truncate_repeated_sentences((res.get("text") or "").strip())
    wav_bytes = base64.b64decode(res.get("wav_b64")) if res.get("wav_b64") else b""
    if reply_text and chosen_speaker.startswith(("edge:", "qwen3:", "piper:", "tars:")):
        if turn.is_aborted():
            if not turn.disconnected and not turn.cancel_sent:
                turn.cancel_sent = True
                await _ws_send_json_safe(websocket, send_lock, {"type": "cancelled", "turn_id": turn.turn_id})
            return
        try:
            synth_kwargs = {"local_only": True} if ws_local_only else {}
            syn = await asyncio.to_thread(
                voice_engine.synthesize_speech,
                reply_text,
                1.05,
                chosen_speaker,
                chosen_lang,
                **synth_kwargs,
            )
            if syn:
                wav_bytes = syn
        except Exception as e:
            logger.warning(f"[voice ws] Errore sintesi vocale ({chosen_speaker}): {e}")

    # Ricontrolla cancellazione/disconnessione prima della persistenza DB e dell'invio finale.
    if turn.is_aborted():
        if not turn.disconnected and not turn.cancel_sent:
            turn.cancel_sent = True
            await _ws_send_json_safe(websocket, send_lock, {"type": "cancelled", "turn_id": turn.turn_id})
        return

    logged_user_text = "🎙️ Messaggio vocale (Qwen-Omni)"
    active_omni_model = res.get("model_id") or st.get("active_model") or "Qwen/Qwen2.5-Omni-3B"

    if cid and reply_text:
        add_message(cid, "user", logged_user_text)
        add_message(
            cid,
            "assistant",
            reply_text,
            model=active_omni_model,
            telemetry={
                "voice_engine": "qwen_omni_ws",
                "speaker": chosen_speaker,
                "duration_ms": res.get("duration_ms"),
            },
        )
        touch_conversation(cid)

    if turn.is_aborted():
        return

    sent_res = await _ws_send_json_safe(
        websocket,
        send_lock,
        {
            "type": "result",
            "turn_id": turn.turn_id,
            "conversation_id": cid or "",
            "user_text": logged_user_text,
            "assistant_text": reply_text,
            "duration_ms": res.get("duration_ms") or 0,
            "model_id": active_omni_model,
            "speaker": chosen_speaker,
            "wav_bytes": len(wav_bytes),
        },
    )
    if not sent_res:
        turn.mark_cancelled(disconnected=True)
        return

    if wav_bytes:
        CHUNK = 64 * 1024
        for i in range(0, len(wav_bytes), CHUNK):
            if turn.is_aborted():
                return
            ok_chunk = await _ws_send_bytes_safe(websocket, send_lock, wav_bytes[i:i + CHUNK])
            if not ok_chunk:
                turn.mark_cancelled(disconnected=True)
                return

    if not turn.is_aborted():
        await _ws_send_json_safe(websocket, send_lock, {"type": "turn_done", "turn_id": turn.turn_id})


@router.websocket("/api/voice/ws")
async def api_voice_ws(websocket: WebSocket):
    """WebSocket voce live con isolamento per turno (OL-09).

    Protocollo:
      -> {"type":"auth","token":...}             primo messaggio (se il server ha un token)
      <- {"type":"ready"}
      -> {"type":"start","mime":...,"turn_id":?} nuovo turno: il server prepara un buffer pulito
      -> <binari>                                chunk microfono (opus/webm) in streaming
      -> {"type":"end","turn_id":?, ...}         fine turno: accoda (max 1) o esegue subito
      <- {"type":"token","turn_id":...,"text":...}
      <- {"type":"result","turn_id":..., ...}
      <- <binari>*                               wav di risposta a frammenti
      <- {"type":"turn_done","turn_id":...}
      <- {"type":"busy","turn_id":...,"detail":...}  coda piena (1 in corso + 1 in attesa)
      <- {"type":"error","code":"audio_too_large",...} buffer oltre MAX_WS_AUDIO_BUF
      -> {"type":"cancel","turn_id":?}           annulla il turno in corso/in attesa
      <- {"type":"cancelled","turn_id":...}      conferma interruzione
    """
    await websocket.accept()
    api_token = get_configured_api_token()
    try:
        first_raw = await asyncio.wait_for(websocket.receive_text(), timeout=15.0)
        first = json.loads(first_raw)
        if not isinstance(first, dict):
            raise ValueError("Handshake JSON non valido")
    except Exception:
        await websocket.close(code=1008, reason="Handshake non valido")
        return
    if api_token and not hmac.compare_digest(str(first.get("token") or "").strip(), api_token):
        await websocket.close(code=1008, reason="Token non valido")
        return

    send_lock = asyncio.Lock()
    await _ws_send_json_safe(websocket, send_lock, {"type": "ready"})

    buf = bytearray()
    buf_overflow = False
    mime = "audio/webm"
    turn_seq = 0
    recording_turn_id: Optional[str] = None
    active_turn: Optional[_VoiceWsTurn] = None
    pending_turn: Optional[_VoiceWsTurn] = None
    runner_task: Optional[asyncio.Task] = None
    ws_closed = False

    def _alloc_turn_id(raw_id: Any) -> str:
        nonlocal turn_seq
        cleaned = str(raw_id or "").strip()
        if cleaned:
            return cleaned
        turn_seq += 1
        return f"vt_{turn_seq}"

    async def _turn_runner() -> None:
        nonlocal active_turn, pending_turn
        while not ws_closed:
            if active_turn is None:
                if pending_turn is None:
                    break
                active_turn = pending_turn
                pending_turn = None
            cur = active_turn
            try:
                if not cur.is_aborted():
                    await _run_omni_ws_turn(websocket, cur, send_lock)
            except asyncio.CancelledError:
                cur.mark_cancelled(disconnected=ws_closed)
                raise
            except Exception as exc:
                logger.warning(f"[voice ws] Errore imprevisto turno {cur.turn_id}: {exc}")
                if not cur.is_aborted():
                    await _ws_send_json_safe(
                        websocket,
                        send_lock,
                        {"type": "error", "turn_id": cur.turn_id, "detail": f"Errore turno vocale: {exc}"},
                    )
            finally:
                if active_turn is cur:
                    active_turn = None

    try:
        while True:
            msg = await websocket.receive()
            if msg.get("type") == "websocket.disconnect":
                break
            data = msg.get("bytes")
            if data:
                if buf_overflow:
                    continue
                if len(buf) + len(data) > MAX_WS_AUDIO_BUF:
                    buf_overflow = True
                    buf = bytearray()
                    await _ws_send_json_safe(
                        websocket,
                        send_lock,
                        {
                            "type": "error",
                            "code": "audio_too_large",
                            "turn_id": recording_turn_id or "",
                            "detail": f"Audio oltre il limite massimo ({MAX_WS_AUDIO_BUF} byte).",
                        },
                    )
                    continue
                buf.extend(data)
                continue
            text = msg.get("text")
            if not text:
                continue
            try:
                ctrl = json.loads(text)
            except Exception:
                continue
            if not isinstance(ctrl, dict):
                continue
            ctype = str(ctrl.get("type") or "")
            if ctype == "start":
                # Prepara un nuovo buffer isolato senza toccare eventuali turni attivi/annullati.
                mime = str(ctrl.get("mime") or "audio/webm")
                buf = bytearray()
                buf_overflow = False
                recording_turn_id = _alloc_turn_id(ctrl.get("turn_id"))
            elif ctype == "cancel":
                target_id = str(ctrl.get("turn_id") or "").strip()
                buf = bytearray()
                buf_overflow = False
                if pending_turn is not None and (not target_id or pending_turn.turn_id == target_id):
                    dropped = pending_turn
                    pending_turn = None
                    dropped.mark_cancelled()
                    if not dropped.cancel_sent:
                        dropped.cancel_sent = True
                        await _ws_send_json_safe(
                            websocket,
                            send_lock,
                            {"type": "cancelled", "turn_id": dropped.turn_id},
                        )
                if active_turn is not None and (not target_id or active_turn.turn_id == target_id):
                    active_turn.mark_cancelled()
                    if not active_turn.cancel_sent:
                        active_turn.cancel_sent = True
                        await _ws_send_json_safe(
                            websocket,
                            send_lock,
                            {"type": "cancelled", "turn_id": active_turn.turn_id},
                        )
            elif ctype == "end":
                turn_id = str(ctrl.get("turn_id") or "").strip() or recording_turn_id or _alloc_turn_id(None)
                recording_turn_id = None
                if buf_overflow:
                    buf_overflow = False
                    buf = bytearray()
                    continue
                audio = bytes(buf)
                buf = bytearray()
                if not audio:
                    await _ws_send_json_safe(
                        websocket,
                        send_lock,
                        {"type": "empty_audio", "turn_id": turn_id},
                    )
                    continue
                new_turn = _VoiceWsTurn(turn_id=turn_id, audio=audio, mime=mime, ctrl=ctrl)
                if runner_task is None or runner_task.done():
                    active_turn = new_turn
                    runner_task = asyncio.create_task(_turn_runner())
                elif pending_turn is None:
                    # Politica OL-09: accoda al massimo 1 turno in attesa mentre il worker libera quello precedente.
                    pending_turn = new_turn
                else:
                    # Coda piena (1 in corso + 1 in attesa): rifiuta esplicitamente senza falsa acquisizione.
                    await _ws_send_json_safe(
                        websocket,
                        send_lock,
                        {
                            "type": "busy",
                            "turn_id": turn_id,
                            "detail": "Occupato, riprova tra un attimo.",
                        },
                    )
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning(f"[voice ws] Connessione chiusa: {e}")
    finally:
        ws_closed = True
        if pending_turn is not None:
            pending_turn.mark_cancelled(disconnected=True)
            pending_turn = None
        if active_turn is not None:
            active_turn.mark_cancelled(disconnected=True)
        if runner_task is not None and not runner_task.done():
            runner_task.cancel()


