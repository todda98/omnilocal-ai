"""
OmniLocal AI - Shared Non-Blocking Client for Unified ml_worker.py
Condivide UN solo processo Python tra Embeddings semantici (bge-small) e Whisper STT.
"""

import json
import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger("omnilocal.ml_client")


def find_ml_python() -> Optional[str]:
    env_py = os.environ.get("OMNILOCAL_ML_PYTHON", "").strip()
    if env_py and Path(env_py).is_file():
        return env_py
    candidates = [
        Path.home() / ".unsloth" / "studio" / "unsloth_studio" / "Scripts" / "python.exe",
        Path.home() / ".unsloth" / "studio" / "unsloth_studio" / "bin" / "python",
        Path(sys.executable),
    ]
    for c in candidates:
        if c.is_file():
            sp_win = c.parent.parent / "Lib" / "site-packages"
            if (sp_win / "whisper").is_dir() or (sp_win / "sentence_transformers").is_dir():
                return str(c)
            sp_posix = c.parent.parent / "lib"
            if any(sp_posix.glob("python*/site-packages/whisper")) or any(
                sp_posix.glob("python*/site-packages/sentence_transformers")
            ):
                return str(c)
    return None


class _UnifiedMlClient:
    def __init__(self):
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self._ready = False
        self._starting = False
        self._failed = False
        self._embed_ready = False
        self._stt_ready = False
        self._stt_warming = False
        self._tts_ready = False
        self._tts_warming = False
        self._tts_voice = os.environ.get("OMNILOCAL_PIPER_VOICE", "it_IT-paola-medium")
        self._whisper_model = os.environ.get("OMNILOCAL_WHISPER_MODEL", "base")
        self._error: Optional[str] = None
        self._req_id = 0
        self._on_ready_callbacks: List[Callable[[], None]] = []

    def start_background(self, on_ready: Optional[Callable[[], None]] = None):
        if on_ready:
            with self._lock:
                if self._ready:
                    threading.Thread(target=on_ready, daemon=True).start()
                else:
                    self._on_ready_callbacks.append(on_ready)

        with self._lock:
            if self._ready or self._starting or self._failed:
                return
            py_bin = find_ml_python()
            worker_path = Path(__file__).resolve().parent / "ml_worker.py"
            if not py_bin or not worker_path.is_file():
                self._failed = True
                self._error = "Ambiente ML Python non trovato"
                return
            self._starting = True
            self._error = None

        def _boot():
            try:
                flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
                proc = subprocess.Popen(
                    [py_bin, str(worker_path)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    bufsize=1,
                    creationflags=flags,
                )
                first_line = proc.stdout.readline() if proc.stdout else ""
                info = json.loads(first_line) if first_line else {}
                if info.get("ready"):
                    cbs = []
                    with self._lock:
                        self._proc = proc
                        self._ready = True
                        self._starting = False
                        self._embed_ready = bool(info.get("embed_ready"))
                        self._whisper_model = info.get("whisper_model") or self._whisper_model
                        cbs = list(self._on_ready_callbacks)
                        self._on_ready_callbacks.clear()
                    logger.info(f"Unified ML Worker pronto: embed_ready={self._embed_ready}, whisper={self._whisper_model}")
                    for cb in cbs:
                        try:
                            threading.Thread(target=cb, daemon=True).start()
                        except Exception:
                            pass
                    return
                proc.terminate()
                raise RuntimeError(info.get("error", "ml_worker startup failed"))
            except Exception as e:
                logger.warning(f"Unified ML Worker fallback ({e})")
                with self._lock:
                    self._starting = False
                    self._failed = True
                    self._error = str(e)

        threading.Thread(target=_boot, daemon=True).start()

    @property
    def worker_alive(self) -> bool:
        return self._ready and self._proc is not None and self._proc.poll() is None

    @property
    def embed_ready(self) -> bool:
        return self.worker_alive and self._embed_ready

    @property
    def stt_ready(self) -> bool:
        return self.worker_alive and self._stt_ready

    @property
    def tts_ready(self) -> bool:
        return self.worker_alive and self._tts_ready

    def get_stt_status(self) -> Dict[str, Any]:
        return {
            "stt_ready": self.stt_ready,
            "stt_warming": self._stt_warming or self._starting,
            "tts_ready": self.tts_ready,
            "tts_warming": self._tts_warming or self._starting,
            "tts_voice": self._tts_voice,
            "model": self._whisper_model,
            "device": "cpu",
            "whisper_python_available": bool(find_ml_python()),
            "error": self._error,
        }

    def request(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        if not self.worker_alive:
            raise RuntimeError(self._error or "ML Worker non pronto")
        with self._lock:
            if not self.worker_alive:
                raise RuntimeError("ML Worker arrestato")
            self._req_id += 1
            req_payload = {**payload, "id": self._req_id}
            assert self._proc and self._proc.stdin and self._proc.stdout
            self._proc.stdin.write(json.dumps(req_payload, ensure_ascii=False) + "\n")
            self._proc.stdin.flush()
            line = self._proc.stdout.readline()
            if not line:
                self._ready = False
                raise EOFError("EOF da ml_worker")
            return json.loads(line)

    def warmup_stt(self):
        if self.stt_ready or self._stt_warming:
            return
        self._stt_warming = True
        self.start_background()

        def _warm():
            try:
                for _ in range(180):
                    if self.worker_alive:
                        break
                    if self._failed:
                        return
                    time.sleep(0.5)
                if self.worker_alive:
                    res = self.request({"op": "warmup_stt"})
                    if res.get("stt_ready"):
                        self._stt_ready = True
                        self._error = None
                        logger.info(f"Whisper STT pronto su CPU ({res.get('model')})")
                    elif res.get("error"):
                        self._error = res["error"]
            except Exception as e:
                self._error = str(e)
            finally:
                self._stt_warming = False

        threading.Thread(target=_warm, daemon=True).start()

    def warmup_tts(self, voice: Optional[str] = None):
        if self._tts_warming or (self.tts_ready and (not voice or voice == self._tts_voice)):
            return
        self._tts_warming = True
        self.start_background()

        def _warm_tts():
            try:
                for _ in range(180):
                    if self.worker_alive:
                        break
                    if self._failed:
                        return
                    time.sleep(0.5)
                if self.worker_alive:
                    req: Dict[str, Any] = {"op": "warmup_tts"}
                    if voice:
                        req["voice"] = voice
                    res = self.request(req)
                    if res.get("tts_ready"):
                        self._tts_ready = True
                        self._tts_voice = res.get("voice") or self._tts_voice
                        logger.info(f"Piper TTS neurale pronto su CPU ({self._tts_voice})")
                    elif res.get("error"):
                        self._error = res["error"]
            except Exception as e:
                logger.warning(f"Warmup TTS warn: {e}")
            finally:
                self._tts_warming = False

        threading.Thread(target=_warm_tts, daemon=True).start()


ml_client = _UnifiedMlClient()
