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

DEFAULT_QWEN3_REPO = "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice"


def _emit(payload: Dict[str, Any]) -> None:
    _PROTO_OUT.write(json.dumps(payload, ensure_ascii=False) + "\n")
    _PROTO_OUT.flush()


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
            if (snap / "config.json").is_file() and (
                any(snap.glob("*.safetensors")) or (snap / "model.safetensors.index.json").is_file()
            ):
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


def main() -> None:
    model = None
    _emit({"ready": True, "loaded": False})

    def _unload() -> None:
        nonlocal model
        try:
            if model is not None:
                del model
        finally:
            model = None
            gc.collect()
            try:
                import torch
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                    torch.cuda.ipc_collect()
            except Exception:
                pass

    def _ensure_loaded(repo_id: str = DEFAULT_QWEN3_REPO, req_id: Optional[str] = None) -> None:
        nonlocal model
        if model is not None:
            return
        _emit({
            "event": "progress",
            "req_id": req_id,
            "progress_pct": 15,
            "message": f"Verifica / download {repo_id} su D:\\huggingface...",
        })
        snap = _resolve_cached_snapshot(repo_id)
        if not snap:
            from huggingface_hub import snapshot_download
            snap = snapshot_download(repo_id=repo_id, resume_download=True)

        _emit({
            "event": "progress",
            "req_id": req_id,
            "progress_pct": 70,
            "message": "Caricamento Qwen3-TTS CustomVoice su GPU del server...",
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
                if not text:
                    _emit({"id": req_id, "wav_b64": "", "sample_rate": 24000})
                    continue

                _ensure_loaded(req_id=req_id)
                t0 = time.perf_counter()
                wavs, sr = model.generate_custom_voice(
                    text=text,
                    speaker=speaker,
                    language=language,
                    instruct=instruct if instruct else None,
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

            _emit({"id": req_id, "error": f"Operazione Qwen3-TTS sconosciuta: {op}"})
        except Exception as e:
            _emit({"id": req_id, "error": str(e)})


if __name__ == "__main__":
    main()
