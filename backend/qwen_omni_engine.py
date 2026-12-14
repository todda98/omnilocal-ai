"""
OmniLocal AI - Qwen2.5-Omni Voice Engine Manager
Gestisce il sottoprocesso dedicato `qwen_omni_worker.py` in `engines/media_venv`,
il coordinamento VRAM con `llama_manager` su GPU del server e la decodifica audio 16kHz via PyAV.
"""

from collections import deque
import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from media_bootstrap import get_media_venv_python

logger = logging.getLogger("omnilocal.qwen_omni")

WORKER_SCRIPT = Path(__file__).resolve().parent / "qwen_omni_worker.py"

QWEN_OMNI_CATALOG: List[Dict[str, Any]] = [
    {
        "id": "Qwen/Qwen2.5-Omni-3B",
        "name": "Qwen2.5-Omni 3B (Veloce)",
        "size_gb": 12.0,
        "vram_gb": 11.5,
        # int8 misurato con Strata residente: picco 8,9 GB (6,3 GB pesi + ~2,6 GB inferenza).
        # int4 è una stima (non ancora misurato).
        "quant_vram_gb": {"int8": 9.0, "int4": 7.5},
        "description": "Voce end-to-end ultra-rapida per chat vocale su GPU del server.",
    },
    {
        "id": "Qwen/Qwen2.5-Omni-7B",
        "name": "Qwen2.5-Omni 7B (Qualità Pro)",
        "size_gb": 22.4,
        "vram_gb": 22.5,
        "quant_vram_gb": {"int8": 13.0, "int4": 9.5},  # stime, non misurati
        "description": "Modello flagship Thinker-Talker multimodale nativo.",
    },
]

QWEN_OMNI_SPEAKERS: List[Dict[str, str]] = [
    {"id": "edge:it-IT-IsabellaNeural", "name": "Isabella · Neural (IT)", "gender": "F", "label": "Isabella · Neural (Italiano Naturale)"},
    {"id": "edge:it-IT-GiuseppeMultilingualNeural", "name": "Giuseppe · Neural (IT)", "gender": "M", "label": "Giuseppe · Neural (Italiano Naturale)"},
    {"id": "qwen3:serena", "name": "Serena · Qwen3 (GPU)", "gender": "F", "label": "Serena · Qwen3-TTS Locale"},
    {"id": "qwen3:ryan", "name": "Ryan · Qwen3 (GPU)", "gender": "M", "label": "Ryan · Qwen3-TTS Locale"},
    {"id": "piper:it_IT-serena-high", "name": "Serena · Piper Offline", "gender": "F", "label": "Serena · Piper CPU Offline"},
    {"id": "Chelsie", "name": "Chelsie (EN Nativa)", "gender": "F", "label": "Chelsie (Voce Qwen Nativa · EN)"},
    {"id": "Ethan", "name": "Ethan (EN Nativo)", "gender": "M", "label": "Ethan (Voce Qwen Nativa · EN)"},
]


OMNI_VRAM_MARGIN_GB = 0.8


def get_free_vram_gb() -> Optional[float]:
    """Memoria video libera (GB) su GPU 0, oppure None se nvidia-smi non risponde."""
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if out.returncode != 0:
            return None
        vals = [float(x.strip()) for x in out.stdout.strip().splitlines() if x.strip()]
        return max(vals) / 1024.0 if vals else None
    except Exception:
        return None


def omni_vram_requirement(model_id: str) -> float:
    for entry in QWEN_OMNI_CATALOG:
        if entry.get("id") == model_id:
            return float(entry.get("vram_gb", 12.0))
    return 12.0


def pick_omni_model(requested: str) -> Dict[str, Any]:
    """Sceglie da solo il più grande Qwen-Omni (e la miglior quantizzazione) che sta nella VRAM libera.

    Ritorna {"model": id_o_vuoto, "quant": ""|"int8"|"int4", "note": "", "free_gb": float_o_None}.
    `model` vuoto significa che nessun modello ci sta in nessuna precisione: la `note`
    spiega in italiano cosa fare (chiudere Strata o usare le voci Neural/Piper).
    """
    requested = (requested or "").strip() or "Qwen/Qwen2.5-Omni-3B"
    free = get_free_vram_gb()
    if free is None:
        return {"model": requested, "quant": "", "note": "", "free_gb": None}

    quant_pref = ("int8", "int4")
    # Il picco quantizzato è misurato (3B int8: 8,9 GB con Strata residente, 0,5 GB di scarto);
    # uso un margine più stretto del fp16, altrimenti int8 non verrebbe mai scelto sulla GPU dell'utente.
    quant_margin = 0.4

    def _fit_quant(entry: Dict[str, Any]) -> Optional[str]:
        # "" = fp16 pieno, "int8"/"int4" = quantizzato, None = non ci sta in nessuna precisione.
        if free >= float(entry.get("vram_gb", 12.0)) + OMNI_VRAM_MARGIN_GB:
            return ""
        qv = entry.get("quant_vram_gb") or {}
        for q in quant_pref:
            need = qv.get(q)
            if need is not None and free >= float(need) + quant_margin:
                return q
        return None

    def _entry(mid: str) -> Optional[Dict[str, Any]]:
        for e in QWEN_OMNI_CATALOG:
            if e.get("id") == mid:
                return e
        return None

    def _fit(mid: str) -> Optional[Dict[str, Any]]:
        e = _entry(mid)
        if e is None:
            return None
        q = _fit_quant(e)
        return None if q is None else {"model": mid, "quant": q}

    chosen = _fit(requested)
    if chosen is None:
        # Il richiesto non ci sta in nessuna precisione: ripiega sul più grande che ci sta.
        for cand in sorted(QWEN_OMNI_CATALOG, key=lambda e: -float(e.get("vram_gb", 0))):
            if cand.get("id") == requested:
                continue
            chosen = _fit(cand.get("id", ""))
            if chosen is not None:
                break
    if chosen is None:
        smallest = min(QWEN_OMNI_CATALOG, key=lambda e: float(e.get("vram_gb", 99)))
        return {
            "model": "",
            "quant": "",
            "note": (
                f"Memoria video insufficiente per Qwen-Omni: liberi {free:.1f} GB, "
                f"{smallest['name']} ne richiede ~{float(smallest.get('vram_gb', 12)):.0f} anche quantizzato. "
                "Chiudi il modello locale di Strata per usarlo, oppure l'app userà "
                "automaticamente le voci Neurali senza GPU."
            ),
            "free_gb": free,
        }

    note = ""
    if chosen["quant"]:
        note = (
            f"Il modello non sta a precisione piena nella VRAM disponibile ({free:.1f} GB): "
            f"sarà caricato con quantizzazione {chosen['quant']}."
        )
    return {"model": chosen["model"], "quant": chosen["quant"], "note": note, "free_gb": free}


def is_model_downloaded(repo_id: str) -> bool:
    return _is_snapshot_downloaded(repo_id)


def _is_snapshot_downloaded(repo_id: str) -> bool:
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
            if (snap / "config.json").is_file() and (
                any(snap.glob("*.safetensors")) or (snap / "model.safetensors.index.json").is_file()
            ):
                return True
    return False


def _decode_audio_to_wav16k(audio_bytes: bytes, mime: str, out_wav_path: str) -> bool:
    """Decodifica audio browser (webm/ogg/m4a/wav) in WAV mono 16kHz PCM16 tramite PyAV."""
    import av

    ext = ".webm"
    ml = (mime or "").lower()
    if "wav" in ml:
        ext = ".wav"
    elif "ogg" in ml:
        ext = ".ogg"
    elif "mp4" in ml or "m4a" in ml or "aac" in ml:
        ext = ".m4a"
    elif "mp3" in ml or "mpeg" in ml:
        ext = ".mp3"

    tmp_in = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
    try:
        tmp_in.write(audio_bytes)
        tmp_in.close()

        container = av.open(tmp_in.name)
        try:
            resampler = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=16000)
            chunks: List[np.ndarray] = []
            for frame in container.decode(audio=0):
                for rf in resampler.resample(frame):
                    chunks.append(rf.to_ndarray().reshape(-1))
            if not chunks:
                return False
            pcm = np.concatenate(chunks).astype(np.int16, copy=False)
        finally:
            container.close()

        with wave.open(out_wav_path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(pcm.tobytes())
        return pcm.size > 0
    finally:
        try:
            os.remove(tmp_in.name)
        except Exception:
            pass


class QwenOmniManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._req_lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self._state: str = "idle"  # idle | downloading | loading | ready | error
        self._progress_pct: int = 0
        self._message: str = "Qwen-Omni non caricato"
        self._error: Optional[str] = None
        self._active_model: Optional[str] = None
        self._active_quant: str = ""  # "" = fp16, "int8"/"int4" = quantizzato
        self._stderr_tail: deque = deque(maxlen=60)
        self._load_started_at: Optional[float] = None
        threading.Thread(target=self._load_watchdog, daemon=True, name="omni-load-watchdog").start()

    def _load_watchdog(self) -> None:
        """Se un caricamento resta appeso oltre 240s (es. VRAM insufficiente
        perche' Strata occupa la GPU), uccide il worker e porta lo stato in
        errore azionabile invece di un 84% eterno."""
        while True:
            time.sleep(10)
            with self._lock:
                stuck = (
                    self._state in ("loading", "downloading")
                    and self._load_started_at is not None
                    and (time.time() - self._load_started_at) > 240
                )
                if not stuck:
                    continue
                self._cleanup_proc_unlocked()
                self._state = "error"
                self._error = (
                    "Caricamento bloccato da oltre 4 minuti: probabile VRAM insufficiente "
                    "(altre app GPU attive, es. Strata). Libera memoria GPU e riprova."
                )
                self._message = f"Errore Qwen-Omni: {self._error}"
                self._active_model = None
                self._load_started_at = None
            logger.error("Watchdog caricamento Qwen-Omni: timeout 240s, worker terminato.")

    def _cleanup_proc_unlocked(self) -> None:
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

            py_bin = get_media_venv_python()
            if not py_bin or not os.path.isfile(py_bin):
                raise RuntimeError("Ambiente Python CUDA (`engines/media_venv`) non installato.")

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

            def _drain_stderr(pipe) -> None:
                try:
                    for err_line in iter(pipe.readline, ""):
                        clean_l = err_line.rstrip()
                        if clean_l:
                            self._stderr_tail.append(clean_l)
                            logger.info(f"[qwen_omni_worker] {clean_l}")
                except Exception:
                    pass

            if proc.stderr is not None:
                threading.Thread(target=_drain_stderr, args=(proc.stderr,), daemon=True).start()

            ready_line = proc.stdout.readline() if proc.stdout else ""
            if not ready_line:
                err_tail = "\n".join(self._stderr_tail)
                proc.kill()
                raise RuntimeError(f"Worker Qwen-Omni terminato all'avvio: {err_tail[-300:]}")

            data = json.loads(ready_line.strip())
            if not data.get("ready"):
                proc.kill()
                raise RuntimeError("Handshaking worker Qwen-Omni fallito.")

            self._proc = proc
            return proc

    def _send_request(self, payload: Dict[str, Any], on_progress=None, on_event=None) -> Dict[str, Any]:
        with self._req_lock:
            proc = self._ensure_worker()
            req_id = uuid.uuid4().hex[:10]
            payload = dict(payload)
            payload["id"] = req_id

            if not proc.stdin or not proc.stdout:
                raise RuntimeError("Pipe worker Qwen-Omni non disponibile.")

            proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
            proc.stdin.flush()

            while True:
                line = proc.stdout.readline()
                if not line:
                    err_tail = "\n".join(self._stderr_tail)[-400:]
                    with self._lock:
                        self._proc = None
                        self._active_model = None
                        self._state = "error"
                        self._error = err_tail or "Worker Qwen-Omni terminato inaspettatamente."
                    raise RuntimeError(self._error)

                msg = json.loads(line.strip())
                if msg.get("event") == "progress":
                    if on_progress:
                        on_progress(msg)
                    continue
                if msg.get("event") == "token":
                    if on_event:
                        on_event(msg)
                    continue
                if msg.get("id") == req_id:
                    return msg

    def get_status(self) -> Dict[str, Any]:
        media_py = get_media_venv_python()
        worker_alive = self._proc is not None and self._proc.poll() is None
        if not worker_alive and self._state == "ready":
            self._state = "idle"
            self._active_model = None
            self._progress_pct = 0

        models = []
        for item in QWEN_OMNI_CATALOG:
            models.append({**item, "downloaded": _is_snapshot_downloaded(item["id"])})

        return {
            "media_venv_ready": bool(media_py and os.path.isfile(media_py)),
            "state": self._state,
            "loaded": bool(worker_alive and self._state == "ready" and self._active_model),
            "active_model": self._active_model,
            "quant": self._active_quant,
            "progress_pct": self._progress_pct,
            "message": self._message,
            "error": self._error,
            "models": models,
            "speakers": QWEN_OMNI_SPEAKERS,
        }

    def start_warmup(self, model_id: str = "Qwen/Qwen2.5-Omni-3B", llama_manager=None, quant: str = "") -> Dict[str, Any]:
        valid_ids = {m["id"] for m in QWEN_OMNI_CATALOG}
        chosen = model_id if model_id in valid_ids else "Qwen/Qwen2.5-Omni-3B"
        quant = (quant or "").strip().lower()
        if quant not in ("", "int8", "int4"):
            quant = ""

        with self._lock:
            if self._state in ("downloading", "loading"):
                return self.get_status()
            if (
                self._state == "ready"
                and self._active_model == chosen
                and self._active_quant == quant
                and self._proc
                and self._proc.poll() is None
            ):
                return self.get_status()

            downloaded = _is_snapshot_downloaded(chosen)
            self._active_model = None
            self._state = "loading" if downloaded else "downloading"
            self._load_started_at = time.time()
            self._progress_pct = 15 if downloaded else 5
            self._error = None
            self._message = (
                f"Preparazione {chosen} sulla GPU del server..."
                if downloaded
                else f"Avvio download {chosen} (~{'12 GB' if '3B' in chosen else '22 GB'}) su D:\\huggingface..."
            )

        def _worker_thread() -> None:
            try:
                # Scarica GGUF da VRAM se attivo o in caricamento per garantire spazio al Thinker-Talker
                if llama_manager is not None and getattr(llama_manager, "status", "stopped") in ("ready", "loading"):
                    logger.info("Scaricamento temporaneo llama-server dalla VRAM per Qwen-Omni...")
                    llama_manager.stop_model()

                def _on_prog(ev: Dict[str, Any]) -> None:
                    with self._lock:
                        pct = int(ev.get("progress_pct") or self._progress_pct)
                        self._progress_pct = pct
                        self._state = "loading" if pct >= 55 else "downloading"
                        if ev.get("message"):
                            self._message = str(ev["message"])

                res = self._send_request({"op": "warmup", "model_id": chosen, "quant": quant}, on_progress=_on_prog)
                if res.get("error"):
                    raise RuntimeError(res["error"])

                loaded_quant = res.get("quant")
                with self._lock:
                    self._active_model = res.get("model_id") or chosen
                    self._active_quant = loaded_quant if loaded_quant in ("int8", "int4") else quant
                    self._state = "ready"
                    self._load_started_at = None
                    self._progress_pct = 100
                    self._error = None
                    self._message = res.get("message") or f"{self._active_model} pronto."
            except Exception as e:
                logger.error(f"Errore caricamento Qwen-Omni ({chosen}): {e}")
                with self._lock:
                    self._state = "error"
                    self._load_started_at = None
                    self._error = str(e)
                    self._message = f"Errore Qwen-Omni: {e}"
                    self._active_model = None

        threading.Thread(target=_worker_thread, daemon=True).start()
        return self.get_status()

    def unload(self) -> Dict[str, Any]:
        with self._lock:
            self._cleanup_proc_unlocked()
            self._active_model = None
            self._active_quant = ""
            self._state = "idle"
            self._load_started_at = None
            self._progress_pct = 0
            self._error = None
            self._message = "Qwen-Omni scaricato dalla VRAM"
        return self.get_status()

    def unload_if_active(self) -> bool:
        if self._proc is not None or self._state in ("ready", "loading", "downloading"):
            self.unload()
            return True
        return False

    def chat_audio_turn(
        self,
        audio_bytes: Optional[bytes] = None,
        mime: str = "audio/webm",
        user_text: str = "",
        history: Optional[List[Dict[str, Any]]] = None,
        speaker: str = "edge:it-IT-IsabellaNeural",
        system_prompt: str = "",
        max_new_tokens: int = 320,
        language: str = "it",
        on_event=None,
    ) -> Dict[str, Any]:
        st = self.get_status()
        if not st["loaded"]:
            raise RuntimeError(st.get("error") or st.get("message") or "Qwen-Omni non è ancora pronto sulla GPU.")

        tmp_dir = tempfile.mkdtemp(prefix="omnilocal_omni_")
        wav_in_path = str(Path(tmp_dir) / "user_16k.wav")
        has_audio = False
        try:
            if audio_bytes and len(audio_bytes) >= 256:
                has_audio = _decode_audio_to_wav16k(audio_bytes, mime, wav_in_path)

            if not has_audio and not user_text.strip():
                return {"text": "", "wav_b64": "", "empty_audio": True}

            generate_audio = not str(speaker or "").startswith(("piper:", "edge:", "qwen3:"))
            res = self._send_request({
                "op": "chat",
                "audio_wav_path": wav_in_path if has_audio else "",
                "text": user_text.strip(),
                "history": history or [],
                "speaker": speaker if generate_audio else "Chelsie",
                "generate_audio": generate_audio,
                "language": (language or "it").strip().lower(),
                "system_prompt": system_prompt,
                "max_new_tokens": int(max_new_tokens or 320),
                "stream": on_event is not None,
            }, on_event=on_event)
            if res.get("error"):
                raise RuntimeError(res["error"])
            return res
        finally:
            try:
                shutil.rmtree(tmp_dir, ignore_errors=True)
            except Exception:
                pass


qwen_omni_manager = QwenOmniManager()
