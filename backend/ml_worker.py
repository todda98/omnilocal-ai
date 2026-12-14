"""
OmniLocal AI - Unified Single-Process CPU ML Worker
Unisce in UN solo processo leggero su CPU (0 MB VRAM GPU, nessuna duplicazione DLL PyTorch/Windows pagefile):
  1. Embeddings semantici locali (`bge-small-en-v1.5` 384d)
  2. Speech-to-Text Whisper (`base` di default su CPU) con decodifica audio in-process tramite PyAV (`av`) senza spawn ffmpeg.
"""

import base64
import io
import json
import os
import sys
import wave
from pathlib import Path

# Limita thread/commit CPU prima di importare torch
os.environ.setdefault("OMP_NUM_THREADS", "4")
os.environ.setdefault("MKL_NUM_THREADS", "4")


def _find_local_bge_path() -> str | None:
    env_path = os.environ.get("OMNILOCAL_EMBED_MODEL", "").strip()
    if env_path and os.path.isdir(env_path):
        return env_path
    candidates = [
        Path.home() / ".cache" / "huggingface" / "hub" / "models--unsloth--bge-small-en-v1.5" / "snapshots",
    ]
    hf_home = os.environ.get("HF_HOME", "").strip()
    if hf_home:
        candidates.insert(0, Path(hf_home) / "hub" / "models--unsloth--bge-small-en-v1.5" / "snapshots")
    for base in candidates:
        if base.is_dir():
            for s in sorted(base.glob("*")):
                if (s / "model.safetensors").is_file() or (s / "pytorch_model.bin").is_file():
                    return str(s)
    return None


def _decode_audio_pyav(audio_path: str):
    import av
    import numpy as np

    container = av.open(audio_path)
    try:
        resampler = av.audio.resampler.AudioResampler(format="flt", layout="mono", rate=16000)
        chunks = []
        for frame in container.decode(audio=0):
            for rf in resampler.resample(frame):
                chunks.append(rf.to_ndarray().reshape(-1))
        if not chunks:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(chunks).astype(np.float32)
    finally:
        container.close()


def _find_piper_onnx(voice_id: str) -> str | None:
    env_p = os.environ.get("OMNILOCAL_PIPER_ONNX", "").strip()
    if env_p and os.path.isfile(env_p) and voice_id in os.path.basename(env_p):
        return env_p
    proj_piper = Path(__file__).resolve().parent.parent / "models" / "piper"
    if proj_piper.is_dir():
        exact = proj_piper / f"{voice_id}.onnx"
        if exact.is_file():
            return str(exact)
        for f in sorted(proj_piper.rglob(f"{voice_id}.onnx")):
            if f.is_file():
                return str(f)
        for f in sorted(proj_piper.rglob("*.onnx")):
            if f.is_file() and voice_id in f.stem:
                return str(f)
    return None


def main():
    bge_dir = _find_local_bge_path()
    embed_model = None
    embed_dim = 384
    whisper_model = None
    # "small" di default (non "base"): dal telefono i nomi propri esteri
    # (es. "Kimi Antonelli" -> "Chimio Antonelle" con base) si trascrivono
    # molto meglio; costo ~2x su frasi brevi, accettabile per la dettatura.
    whisper_name = os.environ.get("OMNILOCAL_WHISPER_MODEL", "small").strip() or "small"
    tts_voices = {}
    tts_default_voice = os.environ.get("OMNILOCAL_PIPER_VOICE", "it_IT-paola-medium").strip() or "it_IT-paola-medium"

    def _ensure_embed():
        nonlocal embed_model, embed_dim
        if embed_model is None and bge_dir:
            from sentence_transformers import SentenceTransformer

            embed_model = SentenceTransformer(bge_dir, device="cpu", local_files_only=True)
            embed_dim = int(embed_model.get_sentence_embedding_dimension() or 384)
        return embed_model

    sys.stdout.write(
        json.dumps(
            {
                "ready": True,
                "embed_ready": bool(bge_dir),
                "dim": embed_dim,
                "embed_model": "bge-small-en-v1.5" if bge_dir else None,
                "whisper_model": whisper_name,
            }
        )
        + "\n"
    )
    sys.stdout.flush()

    def _ensure_whisper():
        nonlocal whisper_model
        if whisper_model is None:
            import whisper

            whisper_model = whisper.load_model(whisper_name, device="cpu")
        return whisper_model

    def _ensure_tts(voice_id: str | None = None):
        vid = (voice_id or tts_default_voice).strip() or tts_default_voice
        if vid in tts_voices:
            return tts_voices[vid], vid
        from piper_tts.voice import PiperVoice

        onnx_path = _find_piper_onnx(vid)
        if not onnx_path:
            import subprocess

            piper_dir = Path(__file__).resolve().parent.parent / "models" / "piper"
            piper_dir.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [sys.executable, "-m", "piper.download_voices", "--data-dir", str(piper_dir), vid],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=180,
            )
            onnx_path = _find_piper_onnx(vid)
        if not onnx_path:
            raise FileNotFoundError(f"Modello vocale Piper {vid} non trovato")
        if len(tts_voices) >= 2:
            oldest_key = next(iter(tts_voices))
            tts_voices.pop(oldest_key, None)
        tts_voices[vid] = PiperVoice.load(onnx_path, use_cuda=False)
        return tts_voices[vid], vid

    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        req_id = None
        try:
            req = json.loads(raw)
            req_id = req.get("id")
            op = req.get("op") or "embed"

            if op == "quit":
                break

            if op == "embed":
                texts = req.get("texts") or []
                em = _ensure_embed()
                if em is None:
                    out = {"id": req_id, "error": "Embedder non disponibile"}
                elif not texts:
                    out = {"id": req_id, "vectors": []}
                else:
                    vecs = em.encode(texts, normalize_embeddings=True, show_progress_bar=False)
                    out = {"id": req_id, "vectors": [v.tolist() for v in vecs]}
                sys.stdout.write(json.dumps(out) + "\n")
                sys.stdout.flush()
                continue

            if op == "warmup_stt":
                _ensure_whisper()
                sys.stdout.write(json.dumps({"id": req_id, "stt_ready": True, "model": whisper_name, "device": "cpu"}) + "\n")
                sys.stdout.flush()
                continue

            if op == "warmup_tts":
                _, vid = _ensure_tts(req.get("voice"))
                sys.stdout.write(json.dumps({"id": req_id, "tts_ready": True, "voice": vid}) + "\n")
                sys.stdout.flush()
                continue

            if op == "tts":
                text = (req.get("text") or "").strip()
                speed = float(req.get("speed") or 1.05)
                if not text:
                    sys.stdout.write(json.dumps({"id": req_id, "wav_b64": ""}) + "\n")
                    sys.stdout.flush()
                    continue
                tv, vid = _ensure_tts(req.get("voice"))
                from piper_tts.config import SynthesisConfig

                length_scale = max(0.65, min(1.45, 1.0 / max(0.5, speed)))
                syn_cfg = SynthesisConfig(length_scale=length_scale)
                buf = io.BytesIO()
                with wave.open(buf, "wb") as wf:
                    tv.synthesize_wav(text, wf, syn_config=syn_cfg)
                wav_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
                sys.stdout.write(json.dumps({"id": req_id, "wav_b64": wav_b64, "voice": vid}) + "\n")
                sys.stdout.flush()
                continue

            if op == "stt":
                audio_path = req.get("audio_path") or ""
                lang = req.get("language") or "it"
                if not audio_path or not os.path.isfile(audio_path):
                    sys.stdout.write(json.dumps({"id": req_id, "text": "", "error": "File audio mancante"}) + "\n")
                    sys.stdout.flush()
                    continue

                wm = _ensure_whisper()
                audio_np = _decode_audio_pyav(audio_path)
                if len(audio_np) < 800:
                    sys.stdout.write(json.dumps({"id": req_id, "text": "", "language": lang}) + "\n")
                    sys.stdout.flush()
                    continue

                result = wm.transcribe(
                    audio_np,
                    language=None if lang == "auto" else lang,
                    fp16=False,
                    condition_on_previous_text=False,
                    temperature=0.0,
                )
                sys.stdout.write(
                    json.dumps(
                        {
                            "id": req_id,
                            "text": (result.get("text") or "").strip(),
                            "language": result.get("language") or lang,
                            "model": whisper_name,
                            "device": "cpu",
                        }
                    )
                    + "\n"
                )
                sys.stdout.flush()
                continue

            sys.stdout.write(json.dumps({"id": req_id, "error": f"Operazione sconosciuta: {op}"}) + "\n")
            sys.stdout.flush()
        except Exception as e:
            sys.stdout.write(json.dumps({"id": req_id, "error": str(e)}) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
