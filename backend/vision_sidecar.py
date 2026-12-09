"""
OmniLocal AI - Local Vision Sidecar Manager (Qwen3-VL-2B GGUF)
Fornisce comprensione visiva reale (paesaggi, oggetti, grafici, UI, foto)
anche quando il modello chat principale è solo-testo (es. Strata Qwen 4, LFM2.5-24B).
"""

from __future__ import annotations

import atexit
import base64
import io
import json
import logging
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Optional, Tuple

from config import PROJECT_ROOT, _detect_llama_server

logger = logging.getLogger("omnilocal.vision_sidecar")

SIDECAR_PORT = int(os.environ.get("OMNILOCAL_VISION_PORT", "8089"))
IDLE_UNLOAD_SEC = int(os.environ.get("OMNILOCAL_VISION_IDLE_SEC", "420"))

_lock = threading.Lock()
_proc: Optional[subprocess.Popen] = None
_last_used_ts: float = 0.0
_active_paths: Optional[Tuple[str, str]] = None


def find_vision_sidecar_paths() -> Tuple[Optional[str], Optional[str]]:
    """Individua modello GGUF + mmproj leggero per il Vision Sidecar."""
    candidates_dirs = [
        Path(r"D:\Modelli\vision_sidecar"),
        PROJECT_ROOT / "models" / "vision_sidecar",
        Path(r"D:\Modelli"),
    ]
    model_names = (
        "Qwen3-VL-2B-Instruct-Q4_K_M.gguf",
        "Qwen3-VL-2B-Instruct-Q4_K_S.gguf",
        "Qwen2-VL-2B-Instruct-Q4_K_M.gguf",
        "SmolVLM2-2.2B-Instruct-Q4_K_M.gguf",
    )
    mmproj_names = (
        "mmproj-Qwen3-VL-2B-F16.gguf",
        "mmproj-Qwen3-VL-2B-BF16.gguf",
        "mmproj-Qwen2-VL-2B-Instruct-Q8_0.gguf",
        "mmproj-SmolVLM2-2.2B-Instruct-Q8_0.gguf",
    )

    for folder in candidates_dirs:
        if not folder.exists():
            continue
        found_model = None
        for mname in model_names:
            p = folder / mname
            if p.is_file() and p.stat().st_size > 100_000_000:
                found_model = str(p)
                break
        if not found_model:
            continue
        found_mmproj = None
        for mmname in mmproj_names:
            mp = folder / mmname
            if mp.is_file() and mp.stat().st_size > 50_000_000:
                found_mmproj = str(mp)
                break
        if not found_mmproj:
            for mmfile in sorted(folder.glob("*mmproj*.gguf")):
                if mmfile.is_file() and "qwen3-vl" in mmfile.name.lower():
                    found_mmproj = str(mmfile)
                    break
        if found_model and found_mmproj:
            return found_model, found_mmproj
    return None, None


def is_vision_sidecar_available() -> bool:
    model_p, mm_p = find_vision_sidecar_paths()
    llama_bin = _detect_llama_server()
    return bool(model_p and mm_p and llama_bin and os.path.isfile(llama_bin))


def _probe_health() -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{SIDECAR_PORT}/health", timeout=1.0) as r:
            if r.status == 200:
                return json.loads(r.read().decode("utf-8")).get("status") == "ok"
    except Exception:
        return False
    return False


def stop_vision_sidecar() -> None:
    """Termina il processo Vision Sidecar per liberare VRAM/RAM."""
    global _proc, _active_paths
    with _lock:
        if _proc is not None:
            try:
                _proc.terminate()
                _proc.wait(timeout=4)
            except Exception:
                try:
                    _proc.kill()
                except Exception:
                    pass
            _proc = None
            _active_paths = None


atexit.register(stop_vision_sidecar)


def _get_free_vram_mb() -> int:
    try:
        from llama_manager import llama_manager
        tel = llama_manager.get_gpu_telemetry()
        return int(tel.get("vram_free_mb") or 0)
    except Exception:
        return 0


def _ensure_sidecar_running() -> bool:
    global _proc, _last_used_ts, _active_paths

    if _proc is not None and _proc.poll() is None and _probe_health():
        _last_used_ts = time.time()
        return True

    if _probe_health():
        _last_used_ts = time.time()
        return True

    llama_bin = _detect_llama_server()
    model_path, mmproj_path = find_vision_sidecar_paths()
    if not llama_bin or not model_path or not mmproj_path:
        return False

    if _proc is not None:
        try:
            _proc.kill()
        except Exception:
            pass
        _proc = None

    free_vram = _get_free_vram_mb()
    # Qwen3-VL-2B Q4_K_M + mmproj-F16 richiede ~2.1 GB in GPU; fallback CPU automatico se VRAM stretta
    ngl = "99" if free_vram >= 2200 else "0"

    env = os.environ.copy()
    env["PATH"] = f"{Path(llama_bin).parent};" + env.get("PATH", "")
    cmd = [
        llama_bin,
        "-m",
        model_path,
        "--mmproj",
        mmproj_path,
        "--host",
        "127.0.0.1",
        "--port",
        str(SIDECAR_PORT),
        "-c",
        "2048",
        "-ngl",
        ngl,
        "-fa",
        "off",
    ]
    creation_flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    try:
        logger.info("Avvio Vision Sidecar (%s, ngl=%s) su porta %d", Path(model_path).name, ngl, SIDECAR_PORT)
        _proc = subprocess.Popen(
            cmd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creation_flags,
        )
        _active_paths = (model_path, mmproj_path)
    except Exception as exc:
        logger.warning("Avvio Vision Sidecar fallito: %s", exc)
        _proc = None
        return False

    deadline = time.time() + 90.0
    while time.time() < deadline:
        if _proc.poll() is not None:
            out_tail = ""
            try:
                out_tail = (_proc.stdout.read() or "")[-500:] if _proc.stdout else ""
            except Exception:
                pass
            logger.warning("Vision Sidecar terminato prematuramente (rc=%s): %s", _proc.poll(), out_tail)
            _proc = None
            return False
        if _probe_health():
            _last_used_ts = time.time()
            return True
        time.sleep(0.5)

    logger.warning("Timeout avvio Vision Sidecar su porta %d", SIDECAR_PORT)
    return False


def _encode_image_b64(resolved_path: Path) -> str:
    raw = resolved_path.read_bytes()
    try:
        from PIL import Image

        with Image.open(io.BytesIO(raw)) as img:
            if max(img.size) > 1280 or img.mode not in ("RGB", "L"):
                rgb = img.convert("RGB")
                rgb.thumbnail((1280, 1280))
                buf = io.BytesIO()
                rgb.save(buf, format="JPEG", quality=88)
                return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        pass
    return base64.b64encode(raw).decode("ascii")


def describe_image_sync(image_path: str, question: str = "") -> str:
    """
    Usa il Vision Sidecar locale (Qwen3-VL-2B) per descrivere visivamente una foto o immagine.
    Restituisce una stringa descrittiva pronta da passare al modello chat/agente, oppure '' se non disponibile.
    """
    raw_clean = (image_path or "").strip()
    if not raw_clean:
        return ""
    cand = Path(raw_clean)
    resolved = cand if cand.is_absolute() else (PROJECT_ROOT / raw_clean)
    if not resolved.is_file():
        return ""

    with _lock:
        if not _ensure_sidecar_running():
            return ""
        b64 = _encode_image_b64(resolved)
        prompt_text = (
            "Descrivi in dettaglio cosa mostra questa immagine: scena o ambiente principale "
            "(es. montagne, città, interni, interfaccia/schermata), oggetti visibili, persone, "
            "colori dominanti, illuminazione e composizione. Sii accurato e concreto su ciò che è visibile."
        )
        if question and question.strip():
            prompt_text += f"\n\nDomanda specifica dell'utente sull'immagine: {question.strip()[:400]}"

        payload = {
            "model": "qwen3-vl-2b-sidecar",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt_text},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                    ],
                }
            ],
            "max_tokens": 380,
            "temperature": 0.2,
        }
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{SIDECAR_PORT}/v1/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=75.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            content = (((data.get("choices") or [{}])[0]).get("message") or {}).get("content") or ""
            _last_used_ts = time.time()
            return content.strip()[:3500]
        except Exception as exc:
            logger.warning("Errore inferenza Vision Sidecar: %s", exc)
            return ""
