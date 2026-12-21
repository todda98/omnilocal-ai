"""
OmniLocal AI — LuxTTS Optional Engine Manager (Apache-2.0, <1 GB VRAM, 48 kHz, 150x+ EN).

Gestisce LuxTTS (`ysharma3501/LuxTTS` / `YatharthS/LuxTTS`) come motore TTS opzionale
ultra-veloce dedicato all'inglese (con fallback fail-open verso Edge/Piper se non
ancora installato), in un virtualenv isolato `engines/luxtts_venv`.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger("omnilocal.luxtts")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LUXTTS_VENV_DIR = PROJECT_ROOT / "engines" / "luxtts_venv"
LUXTTS_REPO_URL = "https://github.com/ysharma3501/LuxTTS.git"
LUXTTS_HF_MODEL = "YatharthS/LuxTTS"


def _venv_python() -> Optional[Path]:
    candidates = [
        LUXTTS_VENV_DIR / "Scripts" / "python.exe",
        LUXTTS_VENV_DIR / "bin" / "python",
    ]
    for p in candidates:
        if p.is_file():
            return p
    return None


_SYNTH_SCRIPT = r"""
import sys, os
text = sys.argv[1]
out_wav = sys.argv[2]
ref_audio = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] else ""
model_id = sys.argv[4] if len(sys.argv) > 4 and sys.argv[4] else "YatharthS/LuxTTS"

import soundfile as sf
import torch
from zipvoice.luxvoice import LuxTTS

device = "cuda" if torch.cuda.is_available() else "cpu"
tts = LuxTTS(model_id, device=device)
if ref_audio and os.path.isfile(ref_audio):
    encoded = tts.encode_prompt(ref_audio, duration=5, rms=0.01)
else:
    encoded = None

wav = tts.generate_speech(text, encoded, num_steps=4) if encoded is not None else tts.generate_speech(text, num_steps=4)
if hasattr(wav, "detach"):
    wav = wav.detach().cpu().numpy()
wav = wav.squeeze()
sf.write(out_wav, wav, 48000)
"""


class LuxTTSManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._installing = False
        self._install_error = ""
        self._install_status = "idle"
        self._last_used_at: Optional[float] = None

    def external_url(self) -> str:
        return str(os.environ.get("OMNILOCAL_LUXTTS_URL") or "").strip().rstrip("/")

    def is_installed(self) -> bool:
        if self.external_url():
            return True
        py = _venv_python()
        if py is not None:
            return True
        try:
            import importlib.util
            return importlib.util.find_spec("zipvoice") is not None
        except Exception:
            return False

    def get_status(self) -> Dict[str, Any]:
        return {
            "installed": self.is_installed(),
            "installing": self._installing,
            "status": "installing" if self._installing else ("ready" if self.is_installed() else self._install_status),
            "error": self._install_error,
            "repo_id": LUXTTS_HF_MODEL,
            "license": "Apache-2.0",
            "vram_est_gb": 0.9,
            "supported_langs": ["en"],
            "sample_rate": 48000,
        }

    def start_install(self) -> Dict[str, Any]:
        with self._lock:
            if self.is_installed():
                return {"ok": True, "already_installed": True, **self.get_status()}
            if self._installing:
                return {"ok": True, "already_installing": True, **self.get_status()}
            self._installing = True
            self._install_error = ""
            self._install_status = "installing"
            threading.Thread(target=self._run_install, daemon=True, name="luxtts-install").start()
            return {"ok": True, **self.get_status()}

    def _run_install(self) -> None:
        try:
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            LUXTTS_VENV_DIR.parent.mkdir(parents=True, exist_ok=True)
            if _venv_python() is None:
                uv = shutil.which("uv")
                if uv:
                    r = subprocess.run(
                        [uv, "venv", str(LUXTTS_VENV_DIR)],
                        capture_output=True,
                        text=True,
                        timeout=120,
                        creationflags=creationflags,
                    )
                else:
                    r = subprocess.run(
                        [sys.executable, "-m", "venv", str(LUXTTS_VENV_DIR)],
                        capture_output=True,
                        text=True,
                        timeout=120,
                        creationflags=creationflags,
                    )
                if r.returncode != 0:
                    raise RuntimeError((r.stderr or r.stdout or "Impossibile creare luxtts_venv")[:400])

            py = _venv_python()
            if not py:
                raise RuntimeError("Python venv LuxTTS non trovato dopo creazione.")

            pip_cmd = [str(py), "-m", "pip", "install", "--upgrade", f"git+{LUXTTS_REPO_URL}", "soundfile", "huggingface_hub"]
            r2 = subprocess.run(
                pip_cmd,
                capture_output=True,
                text=True,
                timeout=600,
                creationflags=creationflags,
            )
            if r2.returncode != 0:
                raise RuntimeError((r2.stderr or r2.stdout or "Installazione LuxTTS fallita")[:500])

            self._install_status = "ready"
        except Exception as exc:
            logger.warning("Installazione LuxTTS fallita: %s", exc)
            self._install_error = str(exc)
            self._install_status = "error"
        finally:
            self._installing = False

    def unload(self) -> Dict[str, Any]:
        return {"ok": True, **self.get_status()}

    def synthesize(
        self,
        text: str,
        *,
        ref_audio_path: Optional[str] = None,
        speed: float = 1.05,
    ) -> bytes:
        clean = " ".join((text or "").strip().split())
        if not clean:
            return b""
        if not self.is_installed():
            raise RuntimeError("LuxTTS non installato (usa Gestione Voci -> Installa LuxTTS).")

        ext_url = self.external_url()
        if ext_url:
            import urllib.request
            import json as _json
            req = urllib.request.Request(
                f"{ext_url}/tts",
                data=_json.dumps({"text": clean, "speed": speed}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=45) as resp:
                return resp.read()

        py = _venv_python()
        py_bin = str(py) if py else sys.executable
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            out_path = tmp.name
        try:
            res = subprocess.run(
                [py_bin, "-c", _SYNTH_SCRIPT, clean[:1800], out_path, ref_audio_path or "", LUXTTS_HF_MODEL],
                capture_output=True,
                text=True,
                timeout=90,
                creationflags=creationflags,
            )
            if res.returncode != 0 or not Path(out_path).is_file():
                err = (res.stderr or res.stdout or "Errore sintesi LuxTTS")[:350]
                raise RuntimeError(err)
            return Path(out_path).read_bytes()
        finally:
            try:
                Path(out_path).unlink(missing_ok=True)
            except Exception:
                pass


luxtts_manager = LuxTTSManager()
