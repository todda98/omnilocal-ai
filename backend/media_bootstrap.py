"""
OmniLocal AI - Automatic PyTorch CUDA + Diffusers Media Engine Bootstrapper
Crea un ambiente Python isolato (./engines/media_venv) e installa automaticamente
PyTorch CUDA + Hugging Face Diffusers + Transformers + Accelerate (+ bitsandbytes opzionale),
rendendo la generazione immagini 100% indipendente da ComfyUI o altri software esterni.
"""

import os
import sys
import re
import json
import time
import struct
import shutil
import logging
import threading
import subprocess
from pathlib import Path
from typing import Dict, Any, Optional, Tuple, Callable, List

from config import PROJECT_ROOT

logger = logging.getLogger("omnilocal.media_bootstrap")

ENGINES_DIR = PROJECT_ROOT / "engines"
MEDIA_VENV_DIR = ENGINES_DIR / "media_venv"
MARKER_FILE = MEDIA_VENV_DIR / ".installed_ok.json"

CORE_DIFFUSERS_PACKAGES = [
    "diffusers>=0.43.0",
    "transformers>=5.20.0",
    "accelerate>=1.0.0",
    "safetensors>=0.4.5",
    "pillow>=10.0.0",
    "sentencepiece",
    "protobuf",
    "psutil>=5.9.0",
    "comfy-kitchen>=0.2.42",
]

_install_lock = threading.Lock()
_install_state: Dict[str, Any] = {
    "status": "idle",  # idle, checking, creating_env, installing_torch, installing_diffusers, verifying, installed, error
    "progress_pct": 0,
    "message": "",
    "cuda_tag": None,
    "python_path": None,
    "error": None,
    "versions": {},
}


def get_media_venv_python() -> Path:
    if sys.platform == "win32":
        return MEDIA_VENV_DIR / "Scripts" / "python.exe"
    return MEDIA_VENV_DIR / "bin" / "python"


def _site_packages_has_diffusers() -> bool:
    if sys.platform == "win32":
        sp = MEDIA_VENV_DIR / "Lib" / "site-packages"
        return (sp / "diffusers").is_dir() and (sp / "torch").is_dir()
    for p in (MEDIA_VENV_DIR / "lib").glob("python*/site-packages"):
        if (p / "diffusers").is_dir() and (p / "torch").is_dir():
            return True
    return False


def is_media_engine_installed() -> bool:
    py = get_media_venv_python()
    return py.is_file() and MARKER_FILE.is_file() and _site_packages_has_diffusers()


def _detect_min_compute_cap() -> Optional[float]:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=compute_cap", "--format=csv,noheader"],
            encoding="utf-8",
            errors="ignore",
            timeout=4,
        )
        caps = [float(line.strip()) for line in out.splitlines() if line.strip()]
        return min(caps) if caps else None
    except Exception:
        return None


def detect_cuda_index_tag() -> Tuple[bool, str, str]:
    """Rileva la GPU NVIDIA, compute capability e versione CUDA per scegliere l'indice PyTorch compatibile."""
    try:
        out = subprocess.check_output(
            ["nvidia-smi"], encoding="utf-8", errors="ignore", timeout=4
        )
        cc = _detect_min_compute_cap()
        m = re.search(r"CUDA Version:\s*(\d+)\.(\d+)", out)
        if m:
            major, minor = int(m.group(1)), int(m.group(2))
            ver_num = major * 10 + minor
            # PyTorch cu128 rimuove sm_70 (Volta / Tesla V100): per CC < 7.5 usiamo cu126
            if cc is not None and cc < 7.5:
                tag = "cu126" if ver_num >= 126 else ("cu124" if ver_num >= 124 else "cu121")
                return True, tag, f"CUDA {major}.{minor} (CC {cc}) -> PyTorch {tag}"
            if ver_num >= 128:
                return True, "cu128", f"CUDA {major}.{minor} -> PyTorch cu128"
            if ver_num >= 126:
                return True, "cu126", f"CUDA {major}.{minor} -> PyTorch cu126"
            if ver_num >= 124:
                return True, "cu124", f"CUDA {major}.{minor} -> PyTorch cu124"
            return True, "cu121", f"CUDA {major}.{minor} -> PyTorch cu121"
        return True, "cu126", "NVIDIA rilevata -> PyTorch cu126"
    except Exception:
        if sys.platform == "darwin":
            return False, "mps", "Apple Silicon / macOS (MPS)"
        return False, "cpu", "Nessuna GPU NVIDIA rilevata (CPU)"


def get_media_engine_status() -> Dict[str, Any]:
    """Restituisce lo stato attuale del runtime standalone PyTorch CUDA + Diffusers."""
    installed = is_media_engine_installed()
    py_path = str(get_media_venv_python()) if installed else None
    state = dict(_install_state)
    state["installed"] = installed
    state["python_path"] = py_path
    state["venv_dir"] = str(MEDIA_VENV_DIR)

    if installed and state["status"] == "idle":
        state["status"] = "installed"
        state["progress_pct"] = 100
        try:
            marker_data = json.loads(MARKER_FILE.read_text(encoding="utf-8"))
            state["cuda_tag"] = marker_data.get("cuda_tag")
            state["versions"] = marker_data.get("versions", {})
            v_torch = state["versions"].get("torch", "?")
            v_diff = state["versions"].get("diffusers", "?")
            state["message"] = f"Pronto (PyTorch {v_torch}, Diffusers {v_diff})"
        except Exception:
            state["message"] = "Pronto (PyTorch + Diffusers)"
    elif not state["cuda_tag"]:
        _, tag, _ = detect_cuda_index_tag()
        state["cuda_tag"] = tag
    return state


def _find_uv_executable() -> Optional[str]:
    uv = shutil.which("uv") or shutil.which("uv.exe")
    if uv:
        return uv
    home = Path.home()
    candidates = [
        home / ".local" / "bin" / ("uv.exe" if sys.platform == "win32" else "uv"),
        home / ".cargo" / "bin" / ("uv.exe" if sys.platform == "win32" else "uv"),
    ]
    if sys.platform == "win32":
        winget_pkgs = home / "AppData" / "Local" / "Microsoft" / "WinGet" / "Packages"
        if winget_pkgs.is_dir():
            candidates.extend(winget_pkgs.glob("astral-sh.uv*/uv.exe"))
    for c in candidates:
        if c.is_file():
            return str(c)
    return None


def _run_step(cmd: list, timeout_sec: int = 1800) -> str:
    logger.info(f"[media_bootstrap] Exec: {' '.join(str(x) for x in cmd)}")
    proc = subprocess.run(
        [str(x) for x in cmd],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_sec,
    )
    if proc.returncode != 0:
        tail = (proc.stdout or "")[-2000:]
        raise RuntimeError(f"Comando fallito (exit {proc.returncode}): {tail}")
    return proc.stdout or ""


def install_media_engine(
    force: bool = False,
    progress_cb: Optional[Callable[[str, int], None]] = None,
) -> Dict[str, Any]:
    """
    Crea ./engines/media_venv e installa PyTorch CUDA + Diffusers + Transformers + Accelerate.
    Thread-safe e idempotente.
    """
    if not force and is_media_engine_installed():
        return {"success": True, **get_media_engine_status()}

    with _install_lock:
        if not force and is_media_engine_installed():
            return {"success": True, **get_media_engine_status()}

        def update(status: str, pct: int, msg: str):
            _install_state.update({
                "status": status,
                "progress_pct": pct,
                "message": msg,
                "error": None,
            })
            if progress_cb:
                try:
                    progress_cb(msg, pct)
                except Exception:
                    pass

        try:
            update("checking", 5, "Rilevamento GPU NVIDIA e versione CUDA...")
            has_nvidia, cuda_tag, cuda_desc = detect_cuda_index_tag()
            _install_state["cuda_tag"] = cuda_tag

            ENGINES_DIR.mkdir(parents=True, exist_ok=True)
            uv_bin = _find_uv_executable()

            if force and MEDIA_VENV_DIR.exists():
                shutil.rmtree(MEDIA_VENV_DIR, ignore_errors=True)

            # 1. Creazione ambiente virtuale Python 3.12 (stabile per wheel PyTorch CUDA & bitsandbytes)
            update("creating_env", 12, f"Creazione ambiente isolato Media Engine ({cuda_desc})...")
            if uv_bin:
                _run_step([uv_bin, "venv", "--python", "3.12", "--clear", str(MEDIA_VENV_DIR)], timeout_sec=300)
            else:
                if sys.version_info >= (3, 14):
                    raise RuntimeError(
                        "Python 3.14 richiede 'uv' per creare un venv Python 3.12 compatibile con PyTorch CUDA. "
                        "Installa uv (pip install uv o winget install astral-sh.uv) e riprova."
                    )
                _run_step([sys.executable, "-m", "venv", str(MEDIA_VENV_DIR)], timeout_sec=180)

            venv_py = get_media_venv_python()
            if not venv_py.is_file():
                raise RuntimeError(f"Interprete virtuale non trovato dopo la creazione: {venv_py}")

            # 2. Installazione PyTorch CUDA / CPU
            if has_nvidia and cuda_tag.startswith("cu"):
                torch_idx = f"https://download.pytorch.org/whl/{cuda_tag}"
                update("installing_torch", 30, f"Download e installazione PyTorch + CUDA ({cuda_tag})...")
                if uv_bin:
                    _run_step([uv_bin, "pip", "install", "--python", str(venv_py), "torch", "torchvision", "--index-url", torch_idx], timeout_sec=1800)
                else:
                    _run_step([str(venv_py), "-m", "pip", "install", "torch", "torchvision", "--index-url", torch_idx], timeout_sec=1800)
            else:
                update("installing_torch", 30, "Download e installazione PyTorch...")
                if uv_bin:
                    _run_step([uv_bin, "pip", "install", "--python", str(venv_py), "torch", "torchvision"], timeout_sec=1200)
                else:
                    _run_step([str(venv_py), "-m", "pip", "install", "torch", "torchvision"], timeout_sec=1200)

            # 3. Installazione Diffusers + Transformers + Accelerate
            update("installing_diffusers", 68, "Installazione Hugging Face Diffusers, Transformers e Accelerate...")
            if uv_bin:
                _run_step([uv_bin, "pip", "install", "--python", str(venv_py), *CORE_DIFFUSERS_PACKAGES], timeout_sec=900)
            else:
                _run_step([str(venv_py), "-m", "pip", "install", *CORE_DIFFUSERS_PACKAGES], timeout_sec=900)

            # 4. Installazione opzionale bitsandbytes per quantizzazione 4-bit/8-bit su GPU/RAM limitate
            if has_nvidia:
                update("installing_diffusers", 84, "Installazione bitsandbytes (quantizzazione low-VRAM/low-RAM)...")
                try:
                    if uv_bin:
                        _run_step([uv_bin, "pip", "install", "--python", str(venv_py), "bitsandbytes>=0.45.0"], timeout_sec=300)
                    else:
                        _run_step([str(venv_py), "-m", "pip", "install", "bitsandbytes>=0.45.0"], timeout_sec=300)
                except Exception as bnb_err:
                    logger.warning(f"[media_bootstrap] bitsandbytes opzionale non installato: {bnb_err}")

            # 5. Verifica import & supporto CUDA reale (test kernel GPU effettivo)
            update("verifying", 94, "Verifica PyTorch CUDA e Diffusers...")
            probe_code = (
                "import json, torch, diffusers, transformers; "
                "kernel_ok = False; "
                "\nif torch.cuda.is_available(): "
                "\n    x = torch.ones((4, 4), device='cuda'); "
                "\n    kernel_ok = (round(float((x @ x).sum().item()), 1) == 64.0); "
                "\nprint(json.dumps({"
                "'torch': torch.__version__, "
                "'cuda_available': torch.cuda.is_available(), "
                "'cuda_kernel_ok': kernel_ok, "
                "'cuda_version': torch.version.cuda, "
                "'diffusers': diffusers.__version__, "
                "'transformers': transformers.__version__"
                "}))"
            )
            probe_out = _run_step([str(venv_py), "-c", probe_code], timeout_sec=60).strip().splitlines()[-1]
            versions = json.loads(probe_out)

            if has_nvidia and (not versions.get("cuda_available") or not versions.get("cuda_kernel_ok")):
                raise RuntimeError(
                    f"PyTorch installato ({versions.get('torch')}) ma i kernel CUDA non sono compatibili con questa GPU."
                )

            MARKER_FILE.write_text(
                json.dumps(
                    {
                        "installed_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                        "cuda_tag": cuda_tag,
                        "versions": versions,
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            _install_state.update({
                "status": "installed",
                "progress_pct": 100,
                "cuda_tag": cuda_tag,
                "python_path": str(venv_py),
                "versions": versions,
                "error": None,
                "message": f"Pronto (PyTorch {versions.get('torch')}, Diffusers {versions.get('diffusers')})",
            })
            return {"success": True, **get_media_engine_status()}

        except Exception as e:
            logger.error(f"Errore installazione Media Engine: {e}")
            _install_state.update({
                "status": "error",
                "progress_pct": 0,
                "error": str(e),
                "message": f"Errore installazione: {e}",
            })
            return {"success": False, "error": str(e), **get_media_engine_status()}


def is_safetensors_shard_healthy(path: Path, min_size_bytes: int = 1024 * 1024) -> bool:
    """
    Verifica in pochi millisecondi (solo stdlib) che un file .safetensors non sia troncato
    ne' composto da tensori sparsi/azzerati da un download interrotto.
    """
    try:
        st_size = path.stat().st_size
        if st_size < min_size_bytes:
            return False
        with open(path, "rb") as f:
            raw_len = f.read(8)
            if len(raw_len) < 8:
                return False
            header_len = struct.unpack("<Q", raw_len)[0]
            if header_len <= 2 or header_len > 100 * 1024 * 1024 or (8 + header_len) >= st_size:
                return False
            header = json.loads(f.read(header_len).decode("utf-8"))
            data_base = 8 + header_len

            weight_entries = []
            for name, meta in header.items():
                if name == "__metadata__" or not isinstance(meta, dict):
                    continue
                if not name.endswith(".weight"):
                    continue
                offs = meta.get("data_offsets")
                if not isinstance(offs, list) or len(offs) != 2 or offs[1] <= offs[0]:
                    continue
                if (data_base + offs[1]) > st_size:
                    return False
                shape = meta.get("shape") or []
                is_1d = len(shape) == 1
                weight_entries.append((is_1d, offs[0], offs[1]))

            if not weight_entries:
                return True

            # Preferisci tensori 1D (norm/layernorm/gamma: mai tutti zero in un modello valido),
            # poi estendi ai pesi multi-dim per coprire tutti gli shard.
            preferred = [w for w in weight_entries if w[0]]
            pool = preferred if len(preferred) >= 4 else weight_entries
            step = max(1, len(pool) // 8)
            sample = pool[::step][:8]

            zero_count = 0
            for _, start, end in sample:
                probe_len = min(end - start, 32768)
                f.seek(data_base + start)
                buf = f.read(probe_len)
                if len(buf) < probe_len or buf == (b"\x00" * probe_len):
                    zero_count += 1

            if len(sample) >= 2 and zero_count >= 2:
                return False
            return True
    except Exception:
        return False


def is_hf_snapshot_healthy(
    snap: Path,
    require_transformer: bool = True,
    require_text_encoder: bool = True,
    require_vae: bool = True,
) -> bool:
    """Controlla presenza dei componenti Diffusers (DiT o UNet/SDXL) e integrita' degli shard."""
    if not (snap / "model_index.json").is_file():
        return False
    backbone = "unet" if ((snap / "unet").is_dir() and not (snap / "transformer").is_dir()) else "transformer"
    parts = []
    if require_vae and (snap / "vae").is_dir():
        parts.append("vae")
    if require_transformer:
        parts.append(backbone)
    if require_text_encoder:
        parts.append("text_encoder")
    if not parts:
        # Solo config JSON (quando tutti i pesi sono forniti come file singoli locali)
        return (
            (snap / backbone / "config.json").is_file()
            and (snap / "text_encoder" / "config.json").is_file()
            and (snap / "vae" / "config.json").is_file()
        )
    for part in parts:
        part_dir = snap / part
        if not part_dir.is_dir():
            return False
        shards = sorted(
            [f for pat in ("*.safetensors", "*.bin") for f in part_dir.rglob(pat)],
            key=lambda p: p.name,
        )
        big_shards = [f for f in shards if f.stat().st_size > 10 * 1024 * 1024]
        if not big_shards:
            return False
        for sf in big_shards:
            if sf.suffix == ".safetensors" and not is_safetensors_shard_healthy(sf):
                logger.warning(f"[cache_health] Shard corrotto/azzerato rilevato: {sf}")
                return False
    if not require_transformer and not (snap / backbone / "config.json").is_file():
        return False
    if not require_text_encoder and not (snap / "text_encoder" / "config.json").is_file():
        return False
    if not require_vae and not (snap / "vae" / "config.json").is_file():
        return False
    return True


def detect_checkpoint_architecture(ckpt_path: Path) -> str:
    """Rileva l'architettura di un file .safetensors dall'header (<1ms) senza caricare i pesi."""
    try:
        with open(ckpt_path, "rb") as fp:
            raw_len = fp.read(8)
            if len(raw_len) < 8:
                return "unknown"
            hlen = struct.unpack("<Q", raw_len)[0]
            if hlen <= 2 or hlen > 100 * 1024 * 1024:
                return "unknown"
            keys = set(json.loads(fp.read(hlen).decode("utf-8")).keys())
    except Exception:
        return "unknown"

    if any(k.endswith(".comfy_quant") for k in keys) and any("img_mlp.gate_up" in k for k in keys):
        return "qwen21_convrot"
    if any(k.startswith("cap_embedder.") or "context_refiner." in k for k in keys):
        return "zimage"
    if any("single_stream_modulation" in k for k in keys):
        return "flux2"
    if any(k.startswith("double_blocks.") or k.startswith("model.diffusion_model.double_blocks.") for k in keys):
        return "flux1"
    if any("conditioner.embedders.1." in k for k in keys):
        return "sdxl"
    if any("cond_stage_model.transformer." in k or "model.diffusion_model.input_blocks." in k for k in keys):
        return "sd15"
    return "unknown"


def find_local_checkpoint(filenames: List[str], search_dirs: List[Path], min_size_mb: int = 100) -> Optional[Path]:
    """Cerca un checkpoint .safetensors singolo integro nelle directory locali configurate."""
    subfolders = ("", "checkpoints", "diffusion_models", "text_encoders", "vae", "models")
    seen = set()
    for base in search_dirs:
        if not base:
            continue
        for sub in subfolders:
            cand_dir = base / sub if sub else base
            cstr = str(cand_dir)
            if cstr in seen or not cand_dir.is_dir():
                continue
            seen.add(cstr)
            for fname in filenames:
                fp = cand_dir / fname
                if fp.is_file() and is_safetensors_shard_healthy(fp, min_size_bytes=min_size_mb * 1024 * 1024):
                    return fp
    return None
