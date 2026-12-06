"""
OmniLocal AI - Voice STT Engine Manager
Delega la decodifica audio in-process (PyAV) e la trascrizione locale Whisper
al processo condiviso `ml_worker.py` tramite `ml_client`, evitando duplicazioni DLL su Windows.
"""

import base64
import logging
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any, Dict

from ml_client import ml_client

logger = logging.getLogger("omnilocal.voice")


def warmup_stt():
    ml_client.warmup_stt()


def warmup_tts():
    ml_client.warmup_tts()


def get_stt_status() -> Dict[str, Any]:
    return ml_client.get_stt_status()


def synthesize_speech(text: str, speed: float = 1.05) -> bytes:
    clean = " ".join((text or "").strip().split())
    if not clean:
        return b""

    if not ml_client.tts_ready:
        ml_client.warmup_tts()
        for _ in range(120):
            if ml_client.tts_ready:
                break
            st = ml_client.get_stt_status()
            if not st.get("tts_warming") and st.get("error"):
                raise RuntimeError(st["error"])
            time.sleep(0.25)

    res = ml_client.request({"op": "tts", "text": clean[:2500], "speed": float(speed or 1.05)})
    if res.get("error"):
        raise RuntimeError(res["error"])
    wav_b64 = res.get("wav_b64") or ""
    return base64.b64decode(wav_b64) if wav_b64 else b""


def transcribe_audio(audio_bytes: bytes, mime: str = "audio/webm", language: str = "it") -> Dict[str, Any]:
    if not audio_bytes or len(audio_bytes) < 256:
        return {"text": "", "error": "Audio troppo breve"}

    if not ml_client.stt_ready:
        ml_client.warmup_stt()
        for _ in range(200):
            if ml_client.stt_ready:
                break
            st = ml_client.get_stt_status()
            if not st.get("stt_warming") and st.get("error"):
                raise RuntimeError(st["error"])
            time.sleep(0.5)

    if not ml_client.stt_ready:
        st = ml_client.get_stt_status()
        raise RuntimeError(st.get("error") or "Modello Whisper non ancora pronto")

    ext = ".webm"
    mime_l = (mime or "").lower()
    if "wav" in mime_l:
        ext = ".wav"
    elif "ogg" in mime_l:
        ext = ".ogg"
    elif "mp4" in mime_l or "m4a" in mime_l or "aac" in mime_l:
        ext = ".m4a"
    elif "mp3" in mime_l or "mpeg" in mime_l:
        ext = ".mp3"

    t0 = time.perf_counter()
    tmp_dir = tempfile.mkdtemp(prefix="omnilocal_stt_")
    raw_path = Path(tmp_dir) / f"input{ext}"

    try:
        raw_path.write_bytes(audio_bytes)
        res = ml_client.request(
            {
                "op": "stt",
                "audio_path": str(raw_path),
                "language": language or "it",
            }
        )
        if res.get("error"):
            raise RuntimeError(res["error"])
        return {
            "text": (res.get("text") or "").strip(),
            "language": res.get("language") or language,
            "duration_ms": round((time.perf_counter() - t0) * 1000),
            "model": res.get("model") or "base",
            "device": res.get("device") or "cpu",
        }
    finally:
        try:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass
