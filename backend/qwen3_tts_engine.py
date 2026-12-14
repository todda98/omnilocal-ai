"""
OmniLocal AI - Qwen3-TTS-12Hz-1.7B-CustomVoice Manager
Supervisiona il sottoprocesso dedicato `qwen3_tts_worker.py` in `engines/tts_venv`.
"""

import base64
from collections import deque
import json
import logging
import os
import subprocess
import sys
import threading
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import PROJECT_ROOT

logger = logging.getLogger("omnilocal.qwen3_tts")

QWEN3_TTS_REPO = os.environ.get("OMNILOCAL_QWEN3_CUSTOM_REPO", "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice")
QWEN3_VOICE_DESIGN_REPO = os.environ.get("OMNILOCAL_QWEN3_DESIGN_REPO", "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign")
QWEN3_VOICE_CLONE_17B_REPO = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"
QWEN3_VOICE_CLONE_06B_REPO = "Qwen/Qwen3-TTS-12Hz-0.6B-Base"
QWEN3_VOICE_CLONE_REPO = os.environ.get("OMNILOCAL_QWEN3_BASE_REPO", QWEN3_VOICE_CLONE_17B_REPO)
WORKER_SCRIPT = Path(__file__).resolve().parent / "qwen3_tts_worker.py"
TTS_VENV_DIR = PROJECT_ROOT / "engines" / "tts_venv"


def get_tts_venv_python() -> Optional[str]:
    cand = TTS_VENV_DIR / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    return str(cand) if cand.is_file() else None


def is_qwen3_model_downloaded(repo_id: str = QWEN3_TTS_REPO) -> bool:
    folder = f"models--{repo_id.replace('/', '--')}"
    roots: List[Path] = []
    hf_home = os.environ.get("HF_HOME", "").strip()
    if hf_home:
        roots.append(Path(hf_home) / "hub" / folder / "snapshots")
    roots.extend([
        Path.home() / ".cache" / "huggingface" / "hub" / folder / "snapshots",
    ])
    for snap_root in roots:
        if not snap_root.is_dir():
            continue
        for snap in snap_root.glob("*"):
            has_weights = any(snap.glob("*.safetensors")) or (snap / "model.safetensors.index.json").is_file()
            tok_dir = snap / "speech_tokenizer"
            has_tok = (tok_dir / "config.json").is_file() and (
                any(tok_dir.glob("*.safetensors")) or (tok_dir / "model.safetensors").is_file()
            )
            if (snap / "config.json").is_file() and has_weights and has_tok:
                return True
    return False


class Qwen3TtsManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._req_lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self._state: str = "idle"
        self._progress_pct: int = 0
        self._message: str = "Qwen3-TTS non caricato"
        self._error: Optional[str] = None
        self._stderr_tail: deque = deque(maxlen=50)

    def is_ready_or_downloaded(self, repo_id: Optional[str] = None) -> bool:
        target = (repo_id or QWEN3_TTS_REPO).strip()
        return bool(get_tts_venv_python()) and is_qwen3_model_downloaded(target)

    def _cleanup_unlocked(self) -> None:
        if self._proc is not None:
            try:
                if self._proc.poll() is None:
                    self._proc.terminate()
                    self._proc.wait(timeout=3)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
            self._proc = None

    def _ensure_worker(self) -> subprocess.Popen:
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                return self._proc

            py_bin = get_tts_venv_python()
            if not py_bin:
                raise RuntimeError("Ambiente isolato `engines/tts_venv` per Qwen3-TTS non installato.")

            env = os.environ.copy()
            env["PYTHONUNBUFFERED"] = "1"
            env.setdefault("TQDM_DISABLE", "1")

            self._stderr_tail.clear()
            proc = subprocess.Popen(
                [py_bin, str(WORKER_SCRIPT)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                env=env,
            )

            def _drain(pipe) -> None:
                try:
                    for err_l in iter(pipe.readline, ""):
                        clean = err_l.rstrip()
                        if clean:
                            self._stderr_tail.append(clean)
                            logger.info(f"[qwen3_tts] {clean}")
                except Exception:
                    pass

            if proc.stderr is not None:
                threading.Thread(target=_drain, args=(proc.stderr,), daemon=True).start()

            ready_line = proc.stdout.readline() if proc.stdout else ""
            if not ready_line:
                err_tail = "\n".join(self._stderr_tail)[-300:]
                proc.kill()
                raise RuntimeError(f"Worker Qwen3-TTS terminato all'avvio: {err_tail}")

            data = json.loads(ready_line.strip())
            if not data.get("ready"):
                proc.kill()
                raise RuntimeError("Handshaking worker Qwen3-TTS fallito.")

            self._proc = proc
            return proc

    def _send_request(self, payload: Dict[str, Any], on_progress=None) -> Dict[str, Any]:
        with self._req_lock:
            proc = self._ensure_worker()
            req_id = uuid.uuid4().hex[:10]
            payload = dict(payload)
            payload["id"] = req_id

            if not proc.stdin or not proc.stdout:
                raise RuntimeError("Pipe Qwen3-TTS non disponibile.")

            proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
            proc.stdin.flush()

            while True:
                line = proc.stdout.readline()
                if not line:
                    err_tail = "\n".join(self._stderr_tail)[-400:]
                    with self._lock:
                        self._proc = None
                        self._state = "error"
                        self._error = err_tail or "Worker Qwen3-TTS terminato inaspettatamente."
                    raise RuntimeError(self._error)

                msg = json.loads(line.strip())
                if msg.get("event") == "progress":
                    if on_progress:
                        on_progress(msg)
                    continue
                if msg.get("id") == req_id:
                    return msg

    def get_status(self) -> Dict[str, Any]:
        worker_alive = self._proc is not None and self._proc.poll() is None
        if not worker_alive and self._state == "ready":
            self._state = "idle"
            self._progress_pct = 0
        clone_repo = self.get_clone_repo()
        return {
            "venv_ready": bool(get_tts_venv_python()),
            "downloaded": is_qwen3_model_downloaded(QWEN3_TTS_REPO),
            "design_downloaded": is_qwen3_model_downloaded(QWEN3_VOICE_DESIGN_REPO),
            "clone_17b_downloaded": is_qwen3_model_downloaded(QWEN3_VOICE_CLONE_17B_REPO),
            "clone_06b_downloaded": is_qwen3_model_downloaded(QWEN3_VOICE_CLONE_06B_REPO),
            "loaded": bool(worker_alive and self._state == "ready"),
            "state": self._state,
            "progress_pct": self._progress_pct,
            "message": self._message,
            "error": self._error,
            "model_id": QWEN3_TTS_REPO,
            "design_model_id": QWEN3_VOICE_DESIGN_REPO,
            "clone_model_id": clone_repo,
        }

    def get_clone_repo(self) -> str:
        env_override = os.environ.get("OMNILOCAL_QWEN3_BASE_REPO", "").strip()
        if env_override:
            return env_override
        try:
            import database
            size = str((database.get_settings() or {}).get("qwen3_clone_size") or "1.7B").strip().upper()
            return QWEN3_VOICE_CLONE_06B_REPO if size == "0.6B" else QWEN3_VOICE_CLONE_17B_REPO
        except Exception:
            return QWEN3_VOICE_CLONE_REPO

    def start_warmup(self) -> Dict[str, Any]:
        with self._lock:
            if self._state in ("downloading", "loading"):
                return self.get_status()
            if self._state == "ready" and self._proc and self._proc.poll() is None:
                return self.get_status()
            dl = is_qwen3_model_downloaded()
            self._state = "loading" if dl else "downloading"
            self._progress_pct = 15 if dl else 5
            self._error = None
            self._message = "Caricamento Qwen3-TTS..." if dl else "Download Qwen3-TTS..."

        def _bg() -> None:
            try:
                def _prog(ev: Dict[str, Any]) -> None:
                    with self._lock:
                        pct = int(ev.get("progress_pct") or self._progress_pct)
                        self._progress_pct = pct
                        self._state = "loading" if pct >= 55 else "downloading"
                        if ev.get("message"):
                            self._message = str(ev["message"])

                res = self._send_request({"op": "warmup", "model_id": QWEN3_TTS_REPO}, on_progress=_prog)
                if res.get("error"):
                    raise RuntimeError(res["error"])
                with self._lock:
                    self._state = "ready"
                    self._progress_pct = 100
                    self._error = None
                    self._message = res.get("message") or "Qwen3-TTS pronto."
            except Exception as e:
                logger.error(f"Errore warmup Qwen3-TTS: {e}")
                with self._lock:
                    self._state = "error"
                    self._error = str(e)
                    self._message = f"Errore Qwen3-TTS: {e}"

        threading.Thread(target=_bg, daemon=True).start()
        return self.get_status()

    def synthesize(self, text: str, speaker: str = "serena", language: str = "Italian", instruct: Optional[str] = None) -> bytes:
        res = self._send_request({
            "op": "tts",
            "model_id": QWEN3_TTS_REPO,
            "text": text,
            "speaker": speaker or "serena",
            "language": language or "Italian",
            "instruct": (instruct or "").strip(),
        })
        if res.get("error"):
            raise RuntimeError(res["error"])
        with self._lock:
            self._state = "ready"
            self._progress_pct = 100
            self._error = None
        wav_b64 = res.get("wav_b64") or ""
        return base64.b64decode(wav_b64) if wav_b64 else b""

    def synthesize_design(self, text: str, instruct: str, language: str = "Italian") -> bytes:
        res = self._send_request({
            "op": "design",
            "model_id": QWEN3_VOICE_DESIGN_REPO,
            "text": text,
            "instruct": (instruct or "").strip(),
            "language": language or "Italian",
        })
        if res.get("error"):
            raise RuntimeError(res["error"])
        with self._lock:
            self._state = "ready"
            self._progress_pct = 100
            self._error = None
        wav_b64 = res.get("wav_b64") or ""
        return base64.b64decode(wav_b64) if wav_b64 else b""

    def synthesize_clone(
        self,
        text: str,
        ref_audio_path: str,
        ref_text: str = "",
        language: str = "Italian",
        model_id: Optional[str] = None,
        x_vector_only: bool = False,
        temperature: Optional[float] = None,
    ) -> bytes:
        payload: Dict[str, Any] = {
            "op": "clone",
            "model_id": (model_id or self.get_clone_repo()),
            "text": text,
            "ref_audio_path": ref_audio_path,
            "ref_text": (ref_text or "").strip(),
            "language": language or "Italian",
            "x_vector_only": bool(x_vector_only),
        }
        if temperature is not None:
            payload["temperature"] = float(temperature)
        res = self._send_request(payload)
        if res.get("error"):
            raise RuntimeError(res["error"])
        with self._lock:
            self._state = "ready"
            self._progress_pct = 100
            self._error = None
        wav_b64 = res.get("wav_b64") or ""
        return base64.b64decode(wav_b64) if wav_b64 else b""

    def unload(self) -> Dict[str, Any]:
        with self._lock:
            self._cleanup_unlocked()
            self._state = "idle"
            self._progress_pct = 0
            self._error = None
            self._message = "Qwen3-TTS scaricato dalla VRAM"
        return self.get_status()


qwen3_tts_manager = Qwen3TtsManager()
