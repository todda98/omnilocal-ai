"""
OmniLocal AI - Multilingual Voice STT & Multi-Engine TTS Manager
Supporta:
  1. Edge Neural TTS (`edge:...`) — voci neurali multilingua ad alta fedeltà (0 MB VRAM)
  2. Qwen3-TTS 1.7B (`qwen3:...`) — sintesi neurale locale su GPU CUDA (`engines/tts_venv`)
  3. Piper ONNX (`piper:...` / legacy `it_IT-...`) — fallback CPU offline
  4. STT locale Whisper via `ml_client` nella lingua selezionata
"""

import asyncio
import base64
import io
import ipaddress
import json
import logging
import re
import shutil
import subprocess
import tempfile
import time
import uuid
import wave
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import numpy as np

from config import DATA_DIR
from ml_client import ml_client

logger = logging.getLogger("omnilocal.voice")
CUSTOM_VOICES_DIR = DATA_DIR / "custom_voices"
CUSTOM_VOICES_INDEX = CUSTOM_VOICES_DIR / "voices.json"

SUPPORTED_LANGUAGES: List[Dict[str, str]] = [
    {"code": "it", "name": "Italiano", "native": "Italiano", "qwen3_name": "Italian", "flag": "🇮🇹"},
    {"code": "en", "name": "Inglese", "native": "English", "qwen3_name": "English", "flag": "🇺🇸"},
    {"code": "es", "name": "Spagnolo", "native": "Español", "qwen3_name": "Spanish", "flag": "🇪🇸"},
    {"code": "fr", "name": "Francese", "native": "Français", "qwen3_name": "French", "flag": "🇫🇷"},
    {"code": "de", "name": "Tedesco", "native": "Deutsch", "qwen3_name": "German", "flag": "🇩🇪"},
    {"code": "pt", "name": "Portoghese", "native": "Português", "qwen3_name": "Portuguese", "flag": "🇵🇹"},
    {"code": "zh", "name": "Cinese", "native": "中文", "qwen3_name": "Chinese", "flag": "🇨🇳"},
    {"code": "ja", "name": "Giapponese", "native": "日本語", "qwen3_name": "Japanese", "flag": "🇯🇵"},
    {"code": "ko", "name": "Coreano", "native": "한국어", "qwen3_name": "Korean", "flag": "🇰🇷"},
    {"code": "ru", "name": "Russo", "native": "Русский", "qwen3_name": "Russian", "flag": "🇷🇺"},
]

LANGUAGE_MAP: Dict[str, Dict[str, str]] = {item["code"]: item for item in SUPPORTED_LANGUAGES}

EDGE_VOICES_CATALOG: List[Dict[str, str]] = [
    # Italiano
    {"id": "edge:it-IT-IsabellaNeural", "name": "Isabella", "label": "Isabella · Neural (IT)", "gender": "F", "lang": "it", "engine": "edge", "quality": "neural"},
    {"id": "edge:it-IT-GiuseppeMultilingualNeural", "name": "Giuseppe", "label": "Giuseppe · Neural (IT)", "gender": "M", "lang": "it", "engine": "edge", "quality": "neural"},
    {"id": "edge:it-IT-ElsaNeural", "name": "Elsa", "label": "Elsa · Neural (IT)", "gender": "F", "lang": "it", "engine": "edge", "quality": "neural"},
    {"id": "edge:it-IT-DiegoNeural", "name": "Diego", "label": "Diego · Neural (IT)", "gender": "M", "lang": "it", "engine": "edge", "quality": "neural"},
    # English
    {"id": "edge:en-US-AvaMultilingualNeural", "name": "Ava", "label": "Ava · Neural (EN-US)", "gender": "F", "lang": "en", "engine": "edge", "quality": "neural"},
    {"id": "edge:en-US-AndrewMultilingualNeural", "name": "Andrew", "label": "Andrew · Neural (EN-US)", "gender": "M", "lang": "en", "engine": "edge", "quality": "neural"},
    {"id": "edge:en-GB-SoniaNeural", "name": "Sonia", "label": "Sonia · Neural (EN-UK)", "gender": "F", "lang": "en", "engine": "edge", "quality": "neural"},
    # Español
    {"id": "edge:es-ES-XimenaNeural", "name": "Ximena", "label": "Ximena · Neural (ES)", "gender": "F", "lang": "es", "engine": "edge", "quality": "neural"},
    {"id": "edge:es-ES-AlvaroNeural", "name": "Alvaro", "label": "Alvaro · Neural (ES)", "gender": "M", "lang": "es", "engine": "edge", "quality": "neural"},
    # Français
    {"id": "edge:fr-FR-VivienneMultilingualNeural", "name": "Vivienne", "label": "Vivienne · Neural (FR)", "gender": "F", "lang": "fr", "engine": "edge", "quality": "neural"},
    {"id": "edge:fr-FR-RemyMultilingualNeural", "name": "Remy", "label": "Remy · Neural (FR)", "gender": "M", "lang": "fr", "engine": "edge", "quality": "neural"},
    # Deutsch
    {"id": "edge:de-DE-SeraphinaMultilingualNeural", "name": "Seraphina", "label": "Seraphina · Neural (DE)", "gender": "F", "lang": "de", "engine": "edge", "quality": "neural"},
    {"id": "edge:de-DE-FlorianMultilingualNeural", "name": "Florian", "label": "Florian · Neural (DE)", "gender": "M", "lang": "de", "engine": "edge", "quality": "neural"},
    # Português
    {"id": "edge:pt-BR-ThalitaMultilingualNeural", "name": "Thalita", "label": "Thalita · Neural (PT)", "gender": "F", "lang": "pt", "engine": "edge", "quality": "neural"},
    {"id": "edge:pt-PT-DuarteNeural", "name": "Duarte", "label": "Duarte · Neural (PT)", "gender": "M", "lang": "pt", "engine": "edge", "quality": "neural"},
    # 中文
    {"id": "edge:zh-CN-XiaoxiaoNeural", "name": "Xiaoxiao", "label": "Xiaoxiao · Neural (ZH)", "gender": "F", "lang": "zh", "engine": "edge", "quality": "neural"},
    {"id": "edge:zh-CN-YunxiNeural", "name": "Yunxi", "label": "Yunxi · Neural (ZH)", "gender": "M", "lang": "zh", "engine": "edge", "quality": "neural"},
    # 日本語
    {"id": "edge:ja-JP-NanamiNeural", "name": "Nanami", "label": "Nanami · Neural (JA)", "gender": "F", "lang": "ja", "engine": "edge", "quality": "neural"},
    {"id": "edge:ja-JP-KeitaNeural", "name": "Keita", "label": "Keita · Neural (JA)", "gender": "M", "lang": "ja", "engine": "edge", "quality": "neural"},
    # 한국어
    {"id": "edge:ko-KR-SunHiNeural", "name": "SunHi", "label": "SunHi · Neural (KO)", "gender": "F", "lang": "ko", "engine": "edge", "quality": "neural"},
    {"id": "edge:ko-KR-InJoonNeural", "name": "InJoon", "label": "InJoon · Neural (KO)", "gender": "M", "lang": "ko", "engine": "edge", "quality": "neural"},
    # Русский
    {"id": "edge:ru-RU-SvetlanaNeural", "name": "Svetlana", "label": "Svetlana · Neural (RU)", "gender": "F", "lang": "ru", "engine": "edge", "quality": "neural"},
    {"id": "edge:ru-RU-DmitryNeural", "name": "Dmitry", "label": "Dmitry · Neural (RU)", "gender": "M", "lang": "ru", "engine": "edge", "quality": "neural"},
]

QWEN3_VOICES_CATALOG: List[Dict[str, str]] = [
    {"id": "qwen3:serena", "name": "Serena · Qwen3", "label": "Serena · Qwen3 (GPU)", "gender": "F", "lang": "all", "engine": "qwen3", "quality": "studio"},
    {"id": "qwen3:vivian", "name": "Vivian · Qwen3", "label": "Vivian · Qwen3 (GPU)", "gender": "F", "lang": "all", "engine": "qwen3", "quality": "studio"},
    {"id": "qwen3:ryan", "name": "Ryan · Qwen3", "label": "Ryan · Qwen3 (GPU)", "gender": "M", "lang": "all", "engine": "qwen3", "quality": "studio"},
    {"id": "qwen3:aiden", "name": "Aiden · Qwen3", "label": "Aiden · Qwen3 (GPU)", "gender": "M", "lang": "all", "engine": "qwen3", "quality": "studio"},
    {"id": "qwen3:eric", "name": "Eric · Qwen3", "label": "Eric · Qwen3 (GPU)", "gender": "M", "lang": "all", "engine": "qwen3", "quality": "studio"},
    {"id": "qwen3:dylan", "name": "Dylan · Qwen3", "label": "Dylan · Qwen3 (GPU)", "gender": "M", "lang": "all", "engine": "qwen3", "quality": "studio"},
    {"id": "qwen3:uncle_fu", "name": "Uncle Fu · Qwen3", "label": "Uncle Fu · Qwen3 (GPU)", "gender": "M", "lang": "all", "engine": "qwen3", "quality": "studio"},
    {"id": "qwen3:ono_anna", "name": "Anna · Qwen3", "label": "Anna · Qwen3 (GPU)", "gender": "F", "lang": "all", "engine": "qwen3", "quality": "studio"},
    {"id": "qwen3:sohee", "name": "Sohee · Qwen3", "label": "Sohee · Qwen3 (GPU)", "gender": "F", "lang": "all", "engine": "qwen3", "quality": "studio"},
]

PIPER_VOICES_CATALOG: List[Dict[str, str]] = [
    {"id": "piper:it_IT-paola-medium", "name": "Paola · Piper", "label": "Paola · Piper Offline (CPU)", "gender": "F", "lang": "it", "engine": "piper", "quality": "offline"},
    {"id": "piper:it_IT-serena-high", "name": "Serena · Piper", "label": "Serena · Piper Offline (CPU)", "gender": "F", "lang": "it", "engine": "piper", "quality": "offline"},
    {"id": "piper:it_IT-riccardo-x_low", "name": "Riccardo · Piper", "label": "Riccardo · Piper Offline (CPU)", "gender": "M", "lang": "it", "engine": "piper", "quality": "offline"},
]

LUXTTS_VOICES_CATALOG: List[Dict[str, str]] = [
    {"id": "luxtts:auto", "name": "Auto Ultra-Fast (LuxTTS EN / Neural IT)", "label": "Auto Ultra-Fast · LuxTTS EN / Neural IT", "gender": "N", "lang": "all", "engine": "luxtts", "quality": "studio"},
    {"id": "luxtts:en-studio", "name": "LuxTTS · 150x 48kHz (EN)", "label": "LuxTTS · 150x 48kHz (<1 GB VRAM, EN)", "gender": "N", "lang": "en", "engine": "luxtts", "quality": "studio"},
]

# Preset "TARS" (stile robotico da assistente di astronave): RIMOSSO dal
# catalogo su richiesta utente 2026-12-14 (resa audio scarsa: mescolava
# inglese/italiano e ometteva parole). Il motore di sintesi resta pronto
# (sintesi TARS + effetto robotico) ma non viene piu' offerto: per ripristinare
# basta riaggiungere l'entry qui sotto.
TARS_VOICE_ID = "tars:robot"
TARS_VOICES_CATALOG: List[Dict[str, str]] = []


def normalize_language_code(lang: Optional[str]) -> str:
    code = (lang or "it").strip().lower().split("-")[0].split("_")[0]
    return code if code in LANGUAGE_MAP else "it"


def get_language_meta(lang: Optional[str]) -> Dict[str, str]:
    return LANGUAGE_MAP[normalize_language_code(lang)]


def get_default_voice_for_language(lang: Optional[str]) -> str:
    code = normalize_language_code(lang)
    for item in EDGE_VOICES_CATALOG:
        if item["lang"] == code:
            return item["id"]
    return "edge:it-IT-IsabellaNeural"


def list_supported_languages() -> List[Dict[str, str]]:
    return SUPPORTED_LANGUAGES


def get_hidden_voice_ids() -> set:
    try:
        import database
        raw = (database.get_settings() or {}).get("hidden_voices", "[]")
        parsed = json.loads(raw) if isinstance(raw, str) else raw
        if isinstance(parsed, list):
            return {str(x).strip() for x in parsed if str(x).strip()}
    except Exception:
        pass
    return set()


def set_hidden_voice_ids(hidden_ids: List[str]) -> List[str]:
    clean = sorted({str(x).strip() for x in hidden_ids if str(x).strip()})
    try:
        import database
        database.save_settings({"hidden_voices": json.dumps(clean, ensure_ascii=False)})
    except Exception:
        pass
    return clean


def list_available_voices(language: Optional[str] = None, include_hidden: bool = False) -> List[Dict[str, Any]]:
    lang = normalize_language_code(language) if language else None
    piper_dir = Path(__file__).resolve().parent.parent / "models" / "piper"
    hidden_set = get_hidden_voice_ids()

    qwen3_installed = False
    qwen3_clone_installed = False
    try:
        from qwen3_tts_engine import qwen3_tts_manager
        qwen3_installed = qwen3_tts_manager.is_ready_or_downloaded()
        qwen3_clone_installed = qwen3_tts_manager.is_ready_or_downloaded(qwen3_tts_manager.get_clone_repo())
    except Exception:
        pass

    out: List[Dict[str, Any]] = []
    for item in EDGE_VOICES_CATALOG:
        if lang and item["lang"] != lang:
            continue
        out.append({**item, "downloaded": True, "is_custom": False})

    for item in QWEN3_VOICES_CATALOG:
        out.append({**item, "downloaded": qwen3_installed, "is_custom": False})

    lux_installed = False
    try:
        from lux_tts_engine import luxtts_manager
        lux_installed = luxtts_manager.is_installed()
    except Exception:
        pass
    for item in LUXTTS_VOICES_CATALOG:
        if lang and item["lang"] not in ("all", lang):
            continue
        out.append({**item, "downloaded": lux_installed, "is_custom": False})

    for item in PIPER_VOICES_CATALOG:
        if lang and item["lang"] != lang:
            continue
        raw_vid = item["id"].split(":", 1)[1]
        out.append({**item, "downloaded": (piper_dir / f"{raw_vid}.onnx").is_file(), "is_custom": False})

    for item in TARS_VOICES_CATALOG:
        out.append({**item, "downloaded": qwen3_installed, "is_custom": False})

    for item in list_custom_voices():
        out.append({**item, "downloaded": qwen3_clone_installed, "is_custom": True})

    filtered: List[Dict[str, Any]] = []
    for v in out:
        is_hid = v["id"] in hidden_set
        if not include_hidden and is_hid:
            continue
        filtered.append({**v, "hidden": is_hid})
    return filtered


def is_known_voice_id(voice_id: str) -> bool:
    v = (voice_id or "").strip()
    if not v:
        return True
    return any(item["id"] == v for item in list_available_voices(include_hidden=True))


def _load_custom_voice_records() -> List[Dict[str, Any]]:
    try:
        if CUSTOM_VOICES_INDEX.is_file():
            data = json.loads(CUSTOM_VOICES_INDEX.read_text(encoding="utf-8", errors="ignore"))
            if isinstance(data, list):
                return [x for x in data if isinstance(x, dict)]
    except Exception:
        pass
    return []


def _save_custom_voice_records(records: List[Dict[str, Any]]) -> None:
    CUSTOM_VOICES_DIR.mkdir(parents=True, exist_ok=True)
    CUSTOM_VOICES_INDEX.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")


def list_custom_voices() -> List[Dict[str, Any]]:
    records = _load_custom_voice_records()
    out: List[Dict[str, Any]] = []
    for rec in records:
        vid = str(rec.get("id") or "").strip()
        wav_path = str(rec.get("wav_path") or "").strip()
        if not vid or not wav_path or not Path(wav_path).is_file():
            continue
        src = str(rec.get("source") or "upload")
        tag = "VoiceDesign" if src == "voicedesign" else "Clonata"
        out.append({
            "id": vid,
            "name": str(rec.get("name") or vid.split(":", 1)[-1]),
            "label": f"{rec.get('name') or vid} · {tag} (Qwen3)",
            "gender": "custom",
            "lang": "all",
            "engine": "qwen3_clone",
            "quality": "clone",
            "source": src,
            "ref_text": str(rec.get("ref_text") or ""),
            "instruct": str(rec.get("instruct") or ""),
            "wav_path": wav_path,
            "downloaded": True,
            "created_at": str(rec.get("created_at") or ""),
        })
    return out


def save_custom_voice_wav(
    name: str,
    wav_bytes: bytes,
    *,
    source: str = "upload",
    ref_text: str = "",
    instruct: str = "",
) -> Dict[str, Any]:
    clean_name = " ".join((name or "").strip().split())[:48] or "Voce Custom"
    if not wav_bytes or len(wav_bytes) < 256:
        raise ValueError("Audio campione vuoto o non valido.")
    slug_base = re.sub(r"[^a-z0-9_-]+", "_", clean_name.lower()).strip("_")[:28] or "voice"
    uid = uuid.uuid4().hex[:6]
    vid = f"clone:{slug_base}_{uid}"
    CUSTOM_VOICES_DIR.mkdir(parents=True, exist_ok=True)
    wav_file = CUSTOM_VOICES_DIR / f"{slug_base}_{uid}.wav"
    wav_file.write_bytes(wav_bytes)

    records = _load_custom_voice_records()
    entry = {
        "id": vid,
        "name": clean_name,
        "source": source,
        "ref_text": (ref_text or "").strip(),
        "instruct": (instruct or "").strip(),
        "wav_path": str(wav_file),
        "created_at": datetime.utcnow().isoformat(),
    }
    records.insert(0, entry)
    _save_custom_voice_records(records)
    return {**entry, "label": f"{clean_name} · {'VoiceDesign' if source == 'voicedesign' else 'Clonata'} (Qwen3)", "engine": "qwen3_clone"}


def update_custom_voice(voice_id: str, *, name: Optional[str] = None, ref_text: Optional[str] = None) -> Optional[Dict[str, Any]]:
    vid = (voice_id or "").strip()
    records = _load_custom_voice_records()
    updated_rec = None
    for rec in records:
        if str(rec.get("id") or "") == vid:
            if name is not None and name.strip():
                rec["name"] = " ".join(name.strip().split())[:48]
            if ref_text is not None:
                rec["ref_text"] = ref_text.strip()
            updated_rec = rec
            break
    if updated_rec is None:
        return None
    _save_custom_voice_records(records)
    return updated_rec


def delete_custom_voice(voice_id: str) -> bool:
    vid = (voice_id or "").strip()
    records = _load_custom_voice_records()
    kept: List[Dict[str, Any]] = []
    deleted = False
    for rec in records:
        if str(rec.get("id") or "") == vid:
            deleted = True
            wp = str(rec.get("wav_path") or "")
            if wp and Path(wp).is_file():
                try:
                    Path(wp).unlink()
                except Exception:
                    pass
        else:
            kept.append(rec)
    if deleted:
        _save_custom_voice_records(kept)
    return deleted


def get_custom_voice_wav_path(voice_id: str) -> Optional[Path]:
    vid = (voice_id or "").strip()
    for rec in _load_custom_voice_records():
        if str(rec.get("id") or "") == vid:
            wp = str(rec.get("wav_path") or "")
            if wp and Path(wp).is_file():
                return Path(wp)
    return None


def warmup_stt():
    ml_client.warmup_stt()


def warmup_tts(voice: Optional[str] = None):
    chosen = (voice or "").strip()
    if chosen.startswith(("edge:", "luxtts:")):
        return
    if chosen.startswith(("qwen3:", "tars:")):
        try:
            from qwen3_tts_engine import qwen3_tts_manager
            qwen3_tts_manager.start_warmup()
        except Exception as e:
            logger.warning(f"Warmup Qwen3-TTS non riuscito: {e}")
        return
    raw_vid = chosen.split(":", 1)[1] if chosen.startswith("piper:") else (chosen or "it_IT-paola-medium")
    ml_client.warmup_tts(voice=raw_vid)


def get_stt_status() -> Dict[str, Any]:
    return ml_client.get_stt_status()


def parse_timestamp_seconds(val: Any) -> float:
    """Converte 'ss', 'mm:ss' o 'hh:mm:ss' in secondi float non negativi."""
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        sec = float(val)
        if sec < 0:
            raise ValueError("Il timestamp non può essere negativo.")
        return sec
    raw = str(val).strip()
    if not raw:
        return 0.0
    if ":" not in raw:
        try:
            sec = float(raw.replace(",", "."))
        except ValueError as exc:
            raise ValueError(f"Timestamp non valido: {raw}") from exc
        if sec < 0:
            raise ValueError("Il timestamp non può essere negativo.")
        return sec
    parts = raw.split(":")
    if len(parts) > 3:
        raise ValueError(f"Formato timestamp non valido: {raw}")
    try:
        nums = [float(p.replace(",", ".")) for p in parts]
    except ValueError as exc:
        raise ValueError(f"Timestamp non valido: {raw}") from exc
    if any(n < 0 for n in nums):
        raise ValueError("Il timestamp non può essere negativo.")
    if len(nums) == 2:
        return nums[0] * 60.0 + nums[1]
    return nums[0] * 3600.0 + nums[1] * 60.0 + nums[2]


def _find_ffmpeg() -> Optional[str]:
    found = shutil.which("ffmpeg")
    if found:
        return found
    winget_root = Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Packages"
    if winget_root.exists():
        for exe in winget_root.glob("Gyan.FFmpeg*/**/ffmpeg.exe"):
            return str(exe)
    return None


def _run_ffmpeg_wav24k(
    in_path: Path,
    out_path: Path,
    *,
    start_seconds: float = 0.0,
    max_seconds: float = 0.0,
    audio_filter: Optional[str] = None,
) -> Optional[bytes]:
    ffmpeg_bin = _find_ffmpeg()
    if not ffmpeg_bin:
        return None
    cmd = [ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error"]
    if start_seconds > 0:
        cmd += ["-ss", f"{start_seconds:.3f}"]
    cmd += ["-i", str(in_path)]
    if max_seconds > 0:
        cmd += ["-t", f"{max_seconds:.3f}"]
    cmd += ["-vn"]
    if audio_filter:
        cmd += ["-af", audio_filter]
    cmd += ["-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(out_path)]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    if res.returncode == 0 and out_path.exists() and out_path.stat().st_size > 44:
        return out_path.read_bytes()
    return None


class AudioBackendUnavailableError(RuntimeError):
    """Sollevata nel profilo minimo quando mancano sia ffmpeg sia PyAV."""


def _decode_audio_to_wav24k(
    raw_bytes: bytes,
    input_format: Optional[str] = None,
    max_seconds: float = 0.0,
    start_seconds: float = 0.0,
) -> bytes:
    """Decodifica MP3/WAV/OGG/WebM/M4A in WAV PCM mono 24kHz tramite PyAV (zero SoX)."""
    try:
        import av
    except ImportError as exc:
        raise AudioBackendUnavailableError(
            "Funzionalita' voce/audio non disponibile in questo profilo minimo "
            "(mancano sia ffmpeg sia PyAV). Installa il profilo audio con "
            "'pip install -r backend/requirements-audio.txt' oppure installa ffmpeg."
        ) from exc

    in_buf = io.BytesIO(raw_bytes)
    container = av.open(in_buf, format=input_format) if input_format else av.open(in_buf)
    try:
        resampler = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=24000)
        chunks: List[np.ndarray] = []
        for frame in container.decode(audio=0):
            for rf in resampler.resample(frame):
                chunks.append(rf.to_ndarray().reshape(-1))
        pcm = np.concatenate(chunks).astype(np.int16, copy=False) if chunks else np.zeros(0, dtype=np.int16)
        start_idx = max(0, int(24000 * start_seconds)) if start_seconds > 0 else 0
        if start_idx:
            pcm = pcm[start_idx:]
        if max_seconds > 0 and pcm.size > int(24000 * max_seconds):
            pcm = pcm[: int(24000 * max_seconds)]
    finally:
        container.close()

    out_buf = io.BytesIO()
    with wave.open(out_buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(pcm.tobytes())
    return out_buf.getvalue()


def normalize_audio_to_wav24k(
    raw_bytes: bytes,
    max_seconds: float = 15.0,
    start_seconds: float = 0.0,
    clean_voice: bool = True,
) -> bytes:
    """Converte una clip audio/video in WAV mono 24kHz tagliato e opzionalmente pulito da rumori."""
    if _find_ffmpeg():
        with tempfile.TemporaryDirectory(prefix="omni_norm_") as tmpdir:
            tmp_path = Path(tmpdir)
            in_path = tmp_path / "input.bin"
            out_path = tmp_path / "output.wav"
            in_path.write_bytes(raw_bytes)
            if clean_voice:
                cleaned = _run_ffmpeg_wav24k(
                    in_path,
                    out_path,
                    start_seconds=start_seconds,
                    max_seconds=max_seconds,
                    audio_filter="highpass=f=80,afftdn=nf=-25,loudnorm=I=-16:TP=-1.5:LRA=11",
                )
                if cleaned:
                    return cleaned
            plain = _run_ffmpeg_wav24k(
                in_path,
                out_path,
                start_seconds=start_seconds,
                max_seconds=max_seconds,
                audio_filter=None,
            )
            if plain:
                return plain
    return _decode_audio_to_wav24k(
        raw_bytes,
        input_format=None,
        max_seconds=max_seconds,
        start_seconds=start_seconds,
    )


def _validate_public_media_url(url: str) -> str:
    clean_url = (url or "").strip()
    parsed = urlparse(clean_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Inserisci un URL http/https valido (es. link YouTube).")
    host = (parsed.hostname or "").strip().lower()
    if not host or host in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("URL locale o privato non consentito.")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None and (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved):
        raise ValueError("Indirizzo IP privato non consentito.")
    return clean_url


def extract_youtube_voice_clip(
    url: str,
    *,
    start_seconds: float = 0.0,
    duration_seconds: float = 10.0,
    clean_voice: bool = True,
) -> Tuple[bytes, Dict[str, Any]]:
    """Scarica solo il segmento audio da YouTube/link video via yt-dlp, pulisce con ffmpeg e restituisce WAV 24kHz."""
    import yt_dlp
    from yt_dlp.utils import download_range_func

    clean_url = _validate_public_media_url(url)
    start_s = max(0.0, float(start_seconds))
    dur_s = min(max(float(duration_seconds), 3.0), 15.0)
    end_s = start_s + dur_s

    ffmpeg_bin = _find_ffmpeg()
    ffmpeg_dir = str(Path(ffmpeg_bin).parent) if ffmpeg_bin else None

    with tempfile.TemporaryDirectory(prefix="omni_yt_") as tmpdir:
        tmp_path = Path(tmpdir)
        base_opts: Dict[str, Any] = {
            "format": "bestaudio/best",
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "outtmpl": str(tmp_path / "source.%(ext)s"),
            "socket_timeout": 20,
        }
        if ffmpeg_dir:
            base_opts["ffmpeg_location"] = ffmpeg_dir

        info: Dict[str, Any] = {}
        used_ranges = False
        downloaded_file: Optional[Path] = None

        if ffmpeg_dir:
            try:
                range_opts = {
                    **base_opts,
                    "download_ranges": download_range_func(None, [(start_s, end_s)]),
                    "force_keyframes_at_cuts": True,
                }
                with yt_dlp.YoutubeDL(range_opts) as ydl:
                    info = ydl.extract_info(clean_url, download=True) or {}
                candidates = [p for p in tmp_path.glob("source.*") if p.is_file() and p.stat().st_size > 512]
                if candidates:
                    downloaded_file = candidates[0]
                    used_ranges = True
            except Exception as exc:
                logger.info(f"Download parziale yt-dlp non riuscito ({exc}), fallback full audio.")
                for old in tmp_path.glob("source.*"):
                    old.unlink(missing_ok=True)

        if downloaded_file is None:
            with yt_dlp.YoutubeDL(base_opts) as ydl:
                info = ydl.extract_info(clean_url, download=True) or {}
            candidates = [p for p in tmp_path.glob("source.*") if p.is_file() and p.stat().st_size > 512]
            if not candidates:
                raise RuntimeError("Nessun flusso audio scaricabile trovato al link indicato.")
            downloaded_file = candidates[0]

        raw_bytes = downloaded_file.read_bytes()
        seek_s = 0.0 if used_ranges else start_s
        wav_bytes = normalize_audio_to_wav24k(
            raw_bytes,
            max_seconds=dur_s,
            start_seconds=seek_s,
            clean_voice=clean_voice,
        )
        if len(wav_bytes) < 4000:
            raise RuntimeError("La porzione audio estratta è vuota o troppo breve (controlla il minuto iniziale).")

        meta = {
            "title": str(info.get("title") or "").strip(),
            "uploader": str(info.get("uploader") or info.get("channel") or "").strip(),
            "video_duration": info.get("duration"),
            "start_seconds": start_s,
            "duration_seconds": dur_s,
            "clean_voice": clean_voice,
        }
        return wav_bytes, meta


def _mp3_bytes_to_wav(mp3_bytes: bytes) -> bytes:
    """Decodifica stream MP3 di Edge TTS in WAV PCM mono 24kHz tramite PyAV per massima compatibilità browser."""
    return _decode_audio_to_wav24k(mp3_bytes, input_format="mp3")


def _synthesize_edge_tts_wav(text: str, edge_voice: str, speed: float = 1.05) -> bytes:
    import edge_tts

    pct = round((float(speed or 1.0) - 1.0) * 100)
    pct = max(-40, min(50, pct))
    rate_str = f"{pct:+d}%"

    async def _run() -> bytes:
        comm = edge_tts.Communicate(text=text, voice=edge_voice, rate=rate_str)
        chunks = bytearray()
        async for ev in comm.stream():
            if ev.get("type") == "audio" and ev.get("data"):
                chunks.extend(ev["data"])
        return bytes(chunks)

    loop = asyncio.new_event_loop()
    try:
        mp3_bytes = loop.run_until_complete(_run())
    finally:
        loop.close()

    if not mp3_bytes:
        raise RuntimeError("Nessun byte audio ricevuto da Edge Neural TTS")
    return _mp3_bytes_to_wav(mp3_bytes)


def _synthesize_piper_wav(text: str, piper_vid: str, speed: float = 1.05) -> bytes:
    raw_vid = piper_vid.split(":", 1)[1] if piper_vid.startswith("piper:") else piper_vid
    if not ml_client.tts_ready:
        ml_client.warmup_tts(voice=raw_vid)
        for _ in range(120):
            if ml_client.tts_ready:
                break
            st = ml_client.get_stt_status()
            if not st.get("tts_warming") and st.get("error"):
                raise RuntimeError(st["error"])
            time.sleep(0.25)

    res = ml_client.request({
        "op": "tts",
        "text": text,
        "speed": float(speed or 1.05),
        "voice": raw_vid,
    })
    if res.get("error"):
        raise RuntimeError(res["error"])
    wav_b64 = res.get("wav_b64") or ""
    return base64.b64decode(wav_b64) if wav_b64 else b""


# Stile vocale predefinito per le voci Qwen3-TTS (scelto dall'utente: "stile podcast naturale")
QWEN3_DEFAULT_INSTRUCT = (
    "Parla in modo naturale e conversazionale, con un ritmo fluido, "
    "pause naturali e una leggera enfasi, come il conduttore di un podcast."
)

VALID_AUDIO_FX = ("none", "warm", "intercom", "crisp")

VOICE_STYLE_PRESETS: Dict[str, Dict[str, Any]] = {
    "naturale": {
        "id": "naturale",
        "label": "🎙️ Naturale",
        "description": "Tono conversazionale equilibrato senza enfasi forzata",
        "speed": 1.0,
        "humor": 20,
        "audio_fx": "none",
        "timbre_only": False,
        "temperature": 0.70,
        "qwen3_instruct": "Speak in a natural, calm, balanced conversational tone without exaggerated excitement.",
    },
    "neutro": {
        "id": "neutro",
        "label": "🧊 Neutro / Asciutto",
        "description": "Tono piatto, pragmatico, controllato e zero entusiasmo",
        "speed": 0.96,
        "humor": 50,
        "audio_fx": "intercom",
        "timbre_only": True,
        "temperature": 0.50,
        "qwen3_instruct": (
            "Speak in a deep, calm, flat, neutral matter-of-fact voice, "
            "steady even cadence, zero excitement, crisp dry articulation."
        ),
    },
    "serio": {
        "id": "serio",
        "label": "🏛️ Serio / Autorevole",
        "description": "Voce ferma, grave, posata e professionale",
        "speed": 0.92,
        "humor": 0,
        "audio_fx": "warm",
        "timbre_only": True,
        "temperature": 0.55,
        "qwen3_instruct": (
            "Speak in a deep, serious, calm, authoritative voice with a slow measured pace and zero enthusiasm."
        ),
    },
    "ironico": {
        "id": "ironico",
        "label": "😏 Ironico / Deadpan",
        "description": "Battute asciutte dette con calma e faccia seria",
        "speed": 0.96,
        "humor": 85,
        "audio_fx": "warm",
        "timbre_only": True,
        "temperature": 0.60,
        "qwen3_instruct": (
            "Speak with a dry, calm, understated deadpan sarcastic tone, completely relaxed and unhurried."
        ),
    },
    "calmo": {
        "id": "calmo",
        "label": "😌 Calmo / Rilassato",
        "description": "Voce lenta, calda e rassicurante",
        "speed": 0.88,
        "humor": 10,
        "audio_fx": "warm",
        "timbre_only": True,
        "temperature": 0.55,
        "qwen3_instruct": (
            "Speak slowly in a soft, warm, calm, reassuring and relaxed voice with gentle pauses."
        ),
    },
    "energico": {
        "id": "energico",
        "label": "⚡ Energico / Coach",
        "description": "Tono carico, diretto e motivazionale",
        "speed": 1.08,
        "humor": 25,
        "audio_fx": "crisp",
        "timbre_only": False,
        "temperature": 0.90,
        "qwen3_instruct": (
            "Speak with high energy, strong motivational intensity, bright projection, and dynamic fast pace."
        ),
    },
}


def list_voice_style_presets() -> List[Dict[str, Any]]:
    return [dict(v) for v in VOICE_STYLE_PRESETS.values()]


def normalize_voice_style(raw: Any) -> Dict[str, Any]:
    """Normalizza preset e slider stile vocale (dict o JSON string)."""
    data: Dict[str, Any] = {}
    if isinstance(raw, dict):
        data = raw
    elif isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                data = parsed
        except Exception:
            if raw.strip().lower() in VOICE_STYLE_PRESETS:
                data = {"preset": raw.strip().lower()}

    preset_id = str(data.get("preset") or "naturale").strip().lower()
    if preset_id == "tars":
        preset_id = "neutro"
    if preset_id not in VOICE_STYLE_PRESETS:
        preset_id = "naturale"
    base = VOICE_STYLE_PRESETS[preset_id]

    try:
        humor = int(round(float(data.get("humor", base["humor"]))))
    except (TypeError, ValueError):
        humor = int(base["humor"])
    humor = max(0, min(100, humor))

    try:
        speed = float(data.get("speed", base["speed"]))
    except (TypeError, ValueError):
        speed = float(base["speed"])
    speed = round(max(0.75, min(1.30, speed)), 2)

    audio_fx = str(data.get("audio_fx", base["audio_fx"]) or "none").strip().lower()
    if audio_fx not in VALID_AUDIO_FX:
        audio_fx = str(base["audio_fx"])

    if "timbre_only" in data and data["timbre_only"] is not None:
        timbre_only = bool(data["timbre_only"])
    else:
        timbre_only = bool(base["timbre_only"])

    try:
        temperature = float(data.get("temperature", base["temperature"]))
    except (TypeError, ValueError):
        temperature = float(base["temperature"])
    temperature = round(max(0.10, min(1.20, temperature)), 2)

    custom_instruct = str(data.get("custom_instruct") or "").strip()[:300]

    return {
        "preset": preset_id,
        "humor": humor,
        "speed": speed,
        "audio_fx": audio_fx,
        "timbre_only": timbre_only,
        "temperature": temperature,
        "custom_instruct": custom_instruct,
    }


def build_qwen3_style_instruct(voice_style: Any) -> str:
    cfg = normalize_voice_style(voice_style)
    if cfg["custom_instruct"]:
        return cfg["custom_instruct"]
    base_txt = VOICE_STYLE_PRESETS[cfg["preset"]]["qwen3_instruct"]
    if cfg["humor"] >= 65 and cfg["preset"] not in ("ironico",):
        return f"{base_txt} Add dry understated sarcastic wit."
    if cfg["humor"] == 0 and cfg["preset"] in ("neutro", "serio"):
        return f"{base_txt} Maximum seriousness, zero humor."
    return base_txt


def _apply_voice_style_fx(
    wav_bytes: bytes,
    *,
    speed: float = 1.0,
    audio_fx: str = "none",
) -> bytes:
    """Applica velocita', pitch shift lieve ed effetti EQ/interfono normalizzati via FFmpeg."""
    if not wav_bytes or len(wav_bytes) < 64:
        return wav_bytes
    spd = max(0.75, min(1.30, float(speed or 1.0)))
    fx = (audio_fx or "none").strip().lower()
    need_speed = abs(spd - 1.0) >= 0.02
    need_fx = fx in ("warm", "intercom", "crisp")
    if not need_speed and not need_fx:
        return wav_bytes

    ffmpeg_bin = _find_ffmpeg()
    if not ffmpeg_bin:
        return wav_bytes

    filters: List[str] = []
    if fx == "warm":
        # Pitch leggermente piu' grave (-1.4 semitoni) + calore sui bassi + volume costante
        pitch = 0.92
        comp_atempo = min(1.5, spd / pitch)
        filters.append(f"asetrate=24000*{pitch:.3f},aresample=24000,atempo={comp_atempo:.3f}")
        filters.append("equalizer=f=160:width_type=o:width=1.4:g=4.0,equalizer=f=3200:width_type=o:width=1.2:g=-4.0,loudnorm=I=-16:TP=-1.5:LRA=9")
    elif fx == "intercom":
        # Pitch leggermente piu' profondo (-1.0 semitoni) + effetto interfono pulito + normalizzazione forte
        pitch = 0.94
        comp_atempo = min(1.5, spd / pitch)
        filters.append(f"asetrate=24000*{pitch:.3f},aresample=24000,atempo={comp_atempo:.3f}")
        filters.append("highpass=f=260,lowpass=f=3500,aecho=0.85:0.75:7:0.32,acompressor=threshold=-20dB:ratio=4:attack=4:release=50,loudnorm=I=-16:TP=-1.5:LRA=8")
    elif fx == "crisp":
        if need_speed:
            filters.append(f"atempo={spd:.3f}")
        filters.append("highpass=f=85,equalizer=f=2600:width_type=o:width=1.2:g=3.5,acompressor=threshold=-16dB:ratio=3,loudnorm=I=-15:TP=-1.5:LRA=9")
    elif need_speed:
        filters.append(f"atempo={spd:.3f}")

    if not filters:
        return wav_bytes

    with tempfile.TemporaryDirectory(prefix="omni_fx_") as tmpdir:
        tmp_path = Path(tmpdir)
        in_wav = tmp_path / "in.wav"
        out_wav = tmp_path / "out.wav"
        in_wav.write_bytes(wav_bytes)
        cmd = [
            ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(in_wav),
            "-af", ",".join(filters),
            "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le",
            str(out_wav),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if res.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 44:
            return out_wav.read_bytes()
    return wav_bytes

# Preset "TARS": tono piatto, ritmo costante, enfasi zero, pausa tra le frasi.
# Non e' una clonazione della voce dell'attore: e' uno stile instruct +
# post-processing audio che rende la voceMaschile Qwen3 (o Edge) "meccanica".
TARS_INSTRUCT = (
    "Parla in modo completamente piatto, monotono e sintetico, come un robot "
    "assistente: ritmo costante e veloce, nessuna emozione, nessuna enfasi, "
    "pause brevi e regolari tra le frasi, pronuncia secca e precisa."
)
TARS_SPEAKER = "eric"  # speaker Qwen3 maschile neutra; l'instruct cambia il resa
TARS_EDGE_VOICE = "edge:en-GB-RyanNeural"  # fallback maschile (neutro/UK)


def _robotize_wav(wav_bytes: bytes) -> bytes:
    """Effetto 'assistente robotico' leggero: pitch invariato ma timbro piu'
    squillante, lieve compressione dinamica e banda piu' stretta. Modifica il
    WAV PCM mono 24kHz prodotto dai sintetizzatori del progetto."""
    try:
        buf = io.BytesIO(wav_bytes)
        with wave.open(buf, "rb") as wf:
            if wf.getcomptype() != "NONE":
                return wav_bytes
            sr = wf.getframerate()
            nch = wf.getnchannels()
            pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
        if nch != 1 or pcm.size == 0:
            return wav_bytes
        x = pcm.astype(np.float32) / 32768.0
        # Envelope a "step" (tenuta robotica): riduce la modulazione naturale
        win = max(1, int(sr * 0.04))  # 40 ms
        pad = win - (x.size % win)
        x2 = np.concatenate([x, np.zeros(pad, dtype=np.float32)])
        blocks = x2.reshape(-1, win)
        env = np.maximum(np.abs(blocks).mean(axis=1), 0.05)
        env = np.repeat(env, win) / max(np.abs(x).max(), 1e-6)
        env = np.clip(env, 0.15, 1.0)
        y = x2[: x.size] * env
        # Ring modulation molto leggera (~110 Hz) per il "twang" metallico
        t = np.arange(y.size, dtype=np.float32) / sr
        ring = 0.90 + 0.10 * np.sin(2 * np.pi * 110.0 * t)
        y = y * ring
        # Limite morbido + dithering via clipping hard
        y = np.tanh(y * 1.2) * 0.92
        out = np.clip(y * 32767.0, -32768, 32767).astype(np.int16)
        out_buf = io.BytesIO()
        with wave.open(out_buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(out.tobytes())
        return out_buf.getvalue()
    except Exception as e:
        logger.warning(f"Effetto robotico TARS non applicato: {e}")
        return wav_bytes


def _local_only_tts_error(voice: Optional[str] = None) -> RuntimeError:
    detail = f" ({voice})" if voice else ""
    return RuntimeError(
        "🔒 Privacy Lock attivo: voce o motore TTS non locale bloccato"
        f"{detail}. Seleziona una voce Piper, LuxTTS o Qwen3-TTS locale."
    )


def synthesize_speech(
    text: str,
    speed: float = 1.05,
    voice: Optional[str] = None,
    language: Optional[str] = None,
    instruct: Optional[str] = None,
    voice_style: Any = None,
    *,
    local_only: bool = False,
) -> bytes:
    clean = " ".join((text or "").strip().split())
    if not clean:
        return b""

    lang_code = normalize_language_code(language)
    chosen = (voice or "").strip() or get_default_voice_for_language(lang_code)
    has_style = bool(voice_style)
    style_cfg = normalize_voice_style(voice_style) if has_style else None
    eff_speed = style_cfg["speed"] if style_cfg else float(speed or 1.05)
    eff_fx = style_cfg["audio_fx"] if style_cfg else "none"

    if chosen.startswith("luxtts:"):
        # Auto-routing intelligente: LuxTTS e' nativo inglese (150x, <1 GB VRAM).
        # Con `luxtts:auto` su italiano/altre lingue instrada subito sul motore
        # multilingua naturale; su inglese usa LuxTTS con fallback fail-open Edge EN.
        if chosen == "luxtts:auto" and lang_code != "en":
            chosen = get_default_voice_for_language(lang_code)
        else:
            try:
                from lux_tts_engine import luxtts_manager
                if luxtts_manager.is_installed():
                    wav = luxtts_manager.synthesize(clean[:1800], speed=eff_speed)
                    if wav:
                        return _apply_voice_style_fx(wav, speed=1.0, audio_fx=eff_fx)
            except Exception as e:
                logger.warning(f"LuxTTS non pronto o errore ({e}); fallback Edge Neural EN...")
            if local_only:
                raise _local_only_tts_error(chosen)
            chosen = get_default_voice_for_language("en" if chosen == "luxtts:en-studio" else lang_code)

    if chosen.startswith("tars:"):
        # Preset stile TARS: Qwen3 con instruct piatto + filtro intercom pulito,
        # fallback Edge maschile se Qwen3 non e' disponibile.
        try:
            from qwen3_tts_engine import qwen3_tts_manager
            qwen_lang = get_language_meta(lang_code)["qwen3_name"]
            wav = qwen3_tts_manager.synthesize(
                clean[:1800], speaker=TARS_SPEAKER, language=qwen_lang,
                instruct=TARS_INSTRUCT,
            )
            if wav:
                return _apply_voice_style_fx(wav, speed=eff_speed, audio_fx="intercom")
        except Exception as e:
            logger.warning(f"Qwen3-TTS TARS non disponibile ({e}); fallback Edge...")
        if local_only:
            raise _local_only_tts_error(chosen)
        try:
            wav = _synthesize_edge_tts_wav(clean[:2500], TARS_EDGE_VOICE.split(":", 1)[1], speed=eff_speed)
            return _apply_voice_style_fx(wav, speed=1.0, audio_fx="intercom")
        except Exception as e:
            logger.warning(f"Edge TARS non disponibile ({e}); fallback Piper...")
        return _synthesize_piper_wav(clean[:2500], "piper:it_IT-riccardo-x_low", speed=0.95)

    if chosen.startswith("clone:"):
        from qwen3_tts_engine import qwen3_tts_manager

        qwen_lang = get_language_meta(lang_code)["qwen3_name"]
        rec = next((v for v in list_custom_voices() if v["id"] == chosen), None)
        if not rec:
            raise RuntimeError(f"Voce custom non trovata: {chosen}")
        wav = qwen3_tts_manager.synthesize_clone(
            clean[:1800],
            ref_audio_path=rec["wav_path"],
            ref_text=rec.get("ref_text") or "",
            language=qwen_lang,
            x_vector_only=bool(style_cfg["timbre_only"]) if style_cfg else False,
            temperature=style_cfg["temperature"] if style_cfg else None,
        )
        return _apply_voice_style_fx(wav, speed=eff_speed, audio_fx=eff_fx)

    if chosen.startswith("qwen3:"):
        from qwen3_tts_engine import qwen3_tts_manager

        speaker_name = chosen.split(":", 1)[1].strip() or "serena"
        qwen_lang = get_language_meta(lang_code)["qwen3_name"]
        if instruct is not None:
            style = instruct
        elif style_cfg is not None:
            style = build_qwen3_style_instruct(style_cfg)
        else:
            style = QWEN3_DEFAULT_INSTRUCT
        try:
            wav = qwen3_tts_manager.synthesize(
                clean[:1800],
                speaker=speaker_name,
                language=qwen_lang,
                instruct=style.strip() or None,
            )
            return _apply_voice_style_fx(wav, speed=eff_speed, audio_fx=eff_fx)
        except Exception as e:
            if local_only:
                raise _local_only_tts_error(chosen) from e
            logger.warning(f"Qwen3-TTS non pronto o errore ({e}); fallback Edge Neural...")
            chosen = get_default_voice_for_language(lang_code)

    if chosen.startswith("edge:"):
        if local_only:
            raise _local_only_tts_error(chosen)
        edge_name = chosen.split(":", 1)[1].strip()
        try:
            wav = _synthesize_edge_tts_wav(clean[:2500], edge_name, speed=eff_speed)
            return _apply_voice_style_fx(wav, speed=1.0, audio_fx=eff_fx)
        except Exception as e:
            logger.warning(f"Edge Neural TTS errore ({edge_name}: {e}); fallback Piper locale...")
            chosen = "piper:it_IT-paola-medium"

    wav = _synthesize_piper_wav(clean[:2500], chosen, speed=eff_speed)
    return _apply_voice_style_fx(wav, speed=1.0, audio_fx=eff_fx)


def truncate_repeated_sentences(text: str, max_repeats: int = 2) -> str:
    """Anti-loop per i turni vocali Live: se la stessa frase si ripete oltre
    ``max_repeats`` volte, taglia il testo alla seconda occorrenza.
    (Es. osservato: 'Eh, non so se ti piace le storie veloci...' in loop.)"""
    raw = text or ""
    sentences = re.split(r"(?<=[.!?])\s+", raw.strip())
    if len(sentences) < 3:
        return raw
    seen: Dict[str, int] = {}
    kept: List[str] = []
    for sent in sentences:
        key = re.sub(r"[^a-z0-9àèéìòù ]", "", sent.lower()).strip()
        if len(key) >= 12:
            seen[key] = seen.get(key, 0) + 1
            if seen[key] > max_repeats:
                break
        kept.append(sent)
    return " ".join(kept).strip()


def transcribe_audio(audio_bytes: bytes, mime: str = "audio/webm", language: str = "it") -> Dict[str, Any]:
    if not audio_bytes or len(audio_bytes) < 256:
        return {"text": "", "error": "Audio troppo breve"}

    lang = normalize_language_code(language)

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
                "language": lang,
            }
        )
        if res.get("error"):
            raise RuntimeError(res["error"])
        return {
            "text": (res.get("text") or "").strip(),
            "language": res.get("language") or lang,
            "duration_ms": round((time.perf_counter() - t0) * 1000),
            "model": res.get("model") or "base",
            "device": res.get("device") or "cpu",
        }
    finally:
        try:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass
