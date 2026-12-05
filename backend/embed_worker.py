"""
OmniLocal AI - Persistent CPU Embedding Worker
Carica bge-small-en-v1.5 locale in RAM di sistema (0 MB VRAM GPU) e serve
richieste JSON-line su stdin/stdout in pochi millisecondi.
"""

import glob
import json
import os
import sys
from pathlib import Path


def _find_local_bge_path() -> str | None:
    env_path = os.environ.get("OMNILOCAL_EMBED_MODEL", "").strip()
    if env_path and os.path.isdir(env_path):
        return env_path

    candidates = [
        Path(r"D:\huggingface\hub\models--unsloth--bge-small-en-v1.5\snapshots"),
        Path.home() / ".cache" / "huggingface" / "hub" / "models--unsloth--bge-small-en-v1.5" / "snapshots",
    ]
    hf_home = os.environ.get("HF_HOME", "").strip()
    if hf_home:
        candidates.insert(0, Path(hf_home) / "hub" / "models--unsloth--bge-small-en-v1.5" / "snapshots")

    for base in candidates:
        if base.is_dir():
            snaps = sorted(base.glob("*"))
            for s in snaps:
                if (s / "model.safetensors").is_file() or (s / "pytorch_model.bin").is_file():
                    return str(s)
    return None


def main():
    model_dir = _find_local_bge_path()
    if not model_dir:
        sys.stdout.write(json.dumps({"ready": False, "error": "Modello bge-small-en-v1.5 non trovato in cache locale"}) + "\n")
        sys.stdout.flush()
        return

    try:
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(model_dir, device="cpu", local_files_only=True)
        dim = int(model.get_sentence_embedding_dimension() or 384)
        sys.stdout.write(json.dumps({"ready": True, "dim": dim, "model": "bge-small-en-v1.5", "path": model_dir}) + "\n")
        sys.stdout.flush()
    except Exception as e:
        sys.stdout.write(json.dumps({"ready": False, "error": str(e)}) + "\n")
        sys.stdout.flush()
        return

    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            req = json.loads(raw)
            if req.get("cmd") == "quit":
                break
            texts = req.get("texts") or []
            if not texts:
                out = {"id": req.get("id"), "vectors": []}
            else:
                vecs = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
                out = {"id": req.get("id"), "vectors": [v.tolist() for v in vecs]}
            sys.stdout.write(json.dumps(out) + "\n")
            sys.stdout.flush()
        except Exception as e:
            sys.stdout.write(json.dumps({"id": None, "error": str(e)}) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
