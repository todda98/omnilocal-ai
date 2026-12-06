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
from typing import Any, Dict, List, Optional

from ml_client import ml_client

logger = logging.getLogger("omnilocal.voice")

PIPER_VOICES_CATALOG: List[Dict[str, str]] = [
    {"id": "it_IT-paola-medium", "name": "Paola", "label": "Paola (Femminile • Equilibrata)", "gender": "F", "quality": "medium"},
    {"id": "it_IT-serena-high", "name": "Serena HD", "label": "Serena HD (Femminile • Alta Qualità)", "gender": "F", "quality": "high"},
    {"id": "it_IT-riccardo-x_low", "name": "Riccardo", "label": "Riccardo (Maschile • Rapida)", "gender": "M", "quality": "x_low"},
    {"id": "it_IT-serena-medium", "name": "Serena", "label": "Serena (Femminile • Leggera)", "gender": "F", "quality": "medium"},
]


def list_available_voices() -> List[Dict[str, Any]]:
    piper_dir = Path(__file__).resolve().parent.parent / "models" / "piper"
    out = []
    for item in PIPER_VOICES_CATALOG:
        vid = item["id"]
        downloaded = (piper_dir / f"{vid}.onnx").is_file()
        out.append({**item, "downloaded": downloaded})
    return out


def warmup_stt():
    ml_client.warmup_stt()


def warmup_tts(voice: Optional[str] = None):
    ml_client.warmup_tts(voice=voice)


def get_stt_status() -> Dict[str, Any]:
    return ml_client.get_stt_status()


def synthesize_speech(text: str, speed: float = 1.05, voice: Optional[str] = None) -> bytes:
    clean = " ".join((text or "").strip().split())
    if not clean:
        return b""

    if not ml_client.tts_ready:
        ml_client.warmup_tts(voice=voice)
        for _ in range(120):
            if ml_client.tts_ready:
                break
            st = ml_client.get_stt_status()
            if not st.get("tts_warming") and st.get("error"):
                raise RuntimeError(st["error"])
            time.sleep(0.25)

    payload: Dict[str, Any] = {"op": "tts", "text": clean[:2500], "speed": float(speed or 1.05)}
    if voice:
        payload["voice"] = voice
    res = ml_client.request(payload)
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
