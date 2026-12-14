"""
OmniLocal AI - Qwen3-TTS-12Hz-1.7B-CustomVoice GPU Worker
Eseguito nell'ambiente isolato `engines/tts_venv` (`transformers==4.57.3`)
per generare audio vocale studio multilingua 100% locale su GPU del server.
"""

import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

# Protegge il canale JSON-RPC su stdout da print() di librerie (es. qwen_tts flash-attn banner)
_PROTO_OUT = sys.stdout
sys.stdout = sys.stderr


os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
# Su Windows l'account del backend non ha il privilegio SeCreateSymbolicLink:
# forza la copia dei blob invece dei symlink nel cache HF (WinError 1314).
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
if os.name == "nt":
    os.environ.setdefault("HF_DEACTIVATE_ASYNC_LOAD", "1")

import base64
import gc
import io
import json
import time
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

DEFAULT_QWEN3_REPO = "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"


def _emit(payload: Dict[str, Any]) -> None:
    _PROTO_OUT.write(json.dumps(payload, ensure_ascii=False) + "\n")
    _PROTO_OUT.flush()


def _is_snapshot_complete(snap: Path) -> bool:
    """Verifica che lo snapshot HF contenga sia i pesi principali sia lo speech_tokenizer completo."""
    if not (snap / "config.json").is_file():
        return False
    has_weights = any(snap.glob("*.safetensors")) or (snap / "model.safetensors.index.json").is_file()
    tok_dir = snap / "speech_tokenizer"
    has_tok = (tok_dir / "config.json").is_file() and (
        any(tok_dir.glob("*.safetensors")) or (tok_dir / "model.safetensors").is_file()
    )
    return bool(has_weights and has_tok)


def _resolve_cached_snapshot(repo_id: str) -> Optional[str]:
    folder_name = f"models--{repo_id.replace('/', '--')}"
    candidates: List[Path] = []
    hf_home = os.environ.get("HF_HOME", "").strip()
    if hf_home:
        candidates.append(Path(hf_home) / "hub" / folder_name / "snapshots")
    candidates.extend([
        Path.home() / ".cache" / "huggingface" / "hub" / folder_name / "snapshots",
    ])
    for snap_root in candidates:
        if not snap_root.is_dir():
            continue
        for snap in sorted(snap_root.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True):
            if _is_snapshot_complete(snap):
                return str(snap)
    return None


def _encode_wav_b64(wav_arr: np.ndarray, sample_rate: int) -> str:
    arr = np.asarray(wav_arr, dtype=np.float32).reshape(-1)
    arr = np.nan_to_num(arr, nan=0.0, posinf=1.0, neginf=-1.0)
    if arr.size == 0:
        return ""
    peak = float(np.max(np.abs(arr)))
    if peak > 1.0:
        arr = arr / peak
    pcm16 = np.clip(arr * 32767.0, -32768.0, 32767.0).astype(np.int16)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(sample_rate))
        wf.writeframes(pcm16.tobytes())
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _load_wav_tuple(wav_path: str):
    """Carica un WAV PCM senza dipendere da sox/torchaudio esterni."""
    with wave.open(wav_path, "rb") as wf:
        sr = wf.getframerate()
        nch = wf.getnchannels()
        sw = wf.getsampwidth()
        raw = wf.readframes(wf.getnframes())
    if sw == 2:
        arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sw == 4:
        arr = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        arr = np.frombuffer(raw, dtype=np.uint8).astype(np.float32) / 128.0 - 1.0
    if nch > 1:
        arr = arr.reshape(-1, nch).mean(axis=1)
    return arr, int(sr)


def main() -> None:
    model = None
    loaded_repo: Optional[str] = None
    _emit({"ready": True, "loaded": False})

    def _unload() -> None:
        nonlocal model, loaded_repo
        try:
            if model is not None:
                del model
        finally:
            model = None
            loaded_repo = None
            gc.collect()
            try:
                import torch
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                    torch.cuda.ipc_collect()
            except Exception:
                pass

    def _ensure_loaded(repo_id: str = DEFAULT_QWEN3_REPO, req_id: Optional[str] = None) -> None:
        nonlocal model, loaded_repo
        target_repo = (repo_id or DEFAULT_QWEN3_REPO).strip()
        if model is not None and loaded_repo == target_repo:
            return
        if model is not None and loaded_repo != target_repo:
            _unload()
        _emit({
            "event": "progress",
            "req_id": req_id,
            "progress_pct": 15,
            "message": f"Verifica / download {target_repo}...",
        })
        snap = _resolve_cached_snapshot(target_repo)
        if not snap:
            import huggingface_hub.file_download as _hf_fd
            from huggingface_hub import snapshot_download
            # Su Windows `os.symlink` solleva OSError WinError 1314 (non catturato da PermissionError):
            # disabilita sempre i symlink in questo processo prima di scaricare.
            _hf_fd.are_symlinks_supported = lambda *a, **kw: False
            snap = snapshot_download(repo_id=target_repo)

        _emit({
            "event": "progress",
            "req_id": req_id,
            "progress_pct": 70,
            "message": f"Caricamento {target_repo.split('/')[-1]} su GPU...",
        })

        import torch
        from qwen_tts import Qwen3TTSModel

        has_cuda = torch.cuda.is_available()
        model = Qwen3TTSModel.from_pretrained(
            snap,
            device_map="cuda:0" if has_cuda else "cpu",
            dtype=torch.float16 if has_cuda else torch.float32,
            attn_implementation="sdpa",
        )
        loaded_repo = target_repo

    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        req_id = None
        try:
            req = json.loads(raw)
            req_id = req.get("id")
            op = req.get("op") or ""

            if op == "quit":
                _unload()
                _emit({"id": req_id, "ok": True})
                break

            if op == "unload":
                _unload()
                _emit({"id": req_id, "ok": True, "loaded": False})
                continue

            if op == "warmup":
                repo = str(req.get("model_id") or DEFAULT_QWEN3_REPO).strip()
                _ensure_loaded(repo, req_id=req_id)
                _emit({"id": req_id, "ok": True, "loaded": True, "message": "Qwen3-TTS pronto sulla GPU."})
                continue

            if op == "tts":
                text = str(req.get("text") or "").strip()
                speaker = str(req.get("speaker") or "serena").strip().lower()
                language = str(req.get("language") or "Italian").strip()
                instruct = str(req.get("instruct") or "").strip()
                repo = str(req.get("model_id") or DEFAULT_QWEN3_REPO).strip()
                if not text:
                    _emit({"id": req_id, "wav_b64": "", "sample_rate": 24000})
                    continue

                _ensure_loaded(repo, req_id=req_id)
                t0 = time.perf_counter()
                max_toks = max(240, min(1600, len(text) * 7))
                wavs, sr = model.generate_custom_voice(
                    text=text,
                    speaker=speaker,
                    language=language,
                    instruct=instruct if instruct else None,
                    non_streaming_mode=True,
                    max_new_tokens=max_toks,
                )
                wav_b64 = _encode_wav_b64(wavs[0], sr) if wavs else ""
                _emit({
                    "id": req_id,
                    "ok": True,
                    "wav_b64": wav_b64,
                    "sample_rate": int(sr),
                    "duration_ms": round((time.perf_counter() - t0) * 1000),
                })
                continue

            if op == "design":
                text = str(req.get("text") or "").strip()
                instruct = str(req.get("instruct") or "").strip()
                language = str(req.get("language") or "Italian").strip()
                repo = str(req.get("model_id") or "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign").strip()
                if not text or not instruct:
                    _emit({"id": req_id, "error": "Servono testo e descrizione della voce (instruct)."})
                    continue

                _ensure_loaded(repo, req_id=req_id)
                t0 = time.perf_counter()
                wavs, sr = model.generate_voice_design(
                    text=text,
                    instruct=instruct,
                    language=language,
                    non_streaming_mode=True,
                )
                wav_b64 = _encode_wav_b64(wavs[0], sr) if wavs else ""
                _emit({
                    "id": req_id,
                    "ok": True,
                    "wav_b64": wav_b64,
                    "sample_rate": int(sr),
                    "duration_ms": round((time.perf_counter() - t0) * 1000),
                })
                continue

            if op == "clone":
                text = str(req.get("text") or "").strip()
                ref_audio_path = str(req.get("ref_audio_path") or "").strip()
                ref_text = str(req.get("ref_text") or "").strip()
                language = str(req.get("language") or "Italian").strip()
                repo = str(req.get("model_id") or "Qwen/Qwen3-TTS-12Hz-1.7B-Base").strip()
                x_vec = bool(req.get("x_vector_only")) or (not bool(ref_text))
                raw_temp = req.get("temperature")
                if not text or not ref_audio_path or not Path(ref_audio_path).is_file():
                    _emit({"id": req_id, "error": "Testo o file campione ref_audio mancante."})
                    continue

                _ensure_loaded(repo, req_id=req_id)
                t0 = time.perf_counter()
                ref_tuple = _load_wav_tuple(ref_audio_path)
                max_toks = max(240, min(1600, len(text) * 7))
                clone_kwargs: Dict[str, Any] = {"max_new_tokens": max_toks}
                if raw_temp is not None:
                    # Temperature troppo basse (<0.45) su speech codec causano loop/EOS saltato:
                    # teniamo >=0.45 con repetition_penalty leggera per stabilita'.
                    temp_f = min(max(float(raw_temp), 0.45), 1.2)
                    clone_kwargs["temperature"] = temp_f
                    clone_kwargs["subtalker_temperature"] = max(0.55, min(1.0, temp_f))
                    if temp_f <= 0.65:
                        clone_kwargs["repetition_penalty"] = 1.12
                        clone_kwargs["top_p"] = 0.88
                wavs, sr = model.generate_voice_clone(
                    text=text,
                    language=language,
                    ref_audio=ref_tuple,
                    ref_text=None if x_vec else (ref_text or None),
                    x_vector_only_mode=x_vec,
                    non_streaming_mode=True,
                    **clone_kwargs,
                )
                wav_b64 = _encode_wav_b64(wavs[0], sr) if wavs else ""
                _emit({
                    "id": req_id,
                    "ok": True,
                    "wav_b64": wav_b64,
                    "sample_rate": int(sr),
                    "duration_ms": round((time.perf_counter() - t0) * 1000),
                })
                continue

            _emit({"id": req_id, "error": f"Operazione Qwen3-TTS sconosciuta: {op}"})
        except Exception as e:
            _emit({"id": req_id, "error": str(e)})


if __name__ == "__main__":
    main()
