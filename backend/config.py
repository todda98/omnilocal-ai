"""
OmniLocal AI - Configuration & Dynamic Model Auto-Discovery System
Permette all'applicazione di funzionare in modo 100% autonomo e portatile
senza dipendenze fisse o percorsi hardcoded legati a un singolo utente o vendor.
"""

import os
import re
import sys
import json
import secrets
import shutil
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

from version import PRODUCT_VERSION

logger = logging.getLogger("omnilocal.config")

BASE_DIR = Path(__file__).parent.resolve()
PROJECT_ROOT = BASE_DIR.parent.resolve()
# OMNILOCAL_DATA_DIR permette di tenere config.json (e, via database.py, il DB
# SQLite) in una cartella esterna — es. un volume Docker — senza toccare il codice.
DATA_DIR = Path(os.environ.get("OMNILOCAL_DATA_DIR", "").strip() or BASE_DIR)
CONFIG_FILE = DATA_DIR / "config.json"

def _extra_drive_model_dirs() -> List[Path]:
    """Scansiona lettere disco locali extra (es. SSD dedicato ai modelli E:\\, F:\\) su Windows."""
    found: List[Path] = []
    if sys.platform != "win32":
        return found
    for letter in "DEFGHIJKLMNOPQRSTUVWXYZ":
        root = Path(f"{letter}:\\")
        try:
            if not root.exists():
                continue
        except OSError:
            continue
        for sub in ("huggingface\\hub", "Modelli", "models"):
            cand = root / sub
            try:
                if cand.is_dir():
                    found.append(cand)
            except OSError:
                continue
    return found


def _detect_default_models_dirs() -> List[Path]:
    """Rileva automaticamente le cartelle dei modelli presenti su qualsiasi macchina."""
    candidates = []

    # 1. Cartella locale ./models all'interno del progetto
    local_models = PROJECT_ROOT / "models"
    if local_models.is_dir():
        candidates.append(local_models)

    # 2. Variabile d'ambiente personalizzata
    env_models = os.environ.get("MODELS_DIR")
    if env_models and Path(env_models).is_dir():
        candidates.append(Path(env_models))

    # 3. HuggingFace cache (HF_HOME, ~/.cache/huggingface/hub, dischi locali / SSD extra)
    hf_home = os.environ.get("HF_HOME")
    if hf_home:
        hf_hub = Path(hf_home) / "hub"
        if hf_hub.is_dir() and hf_hub not in candidates:
            candidates.append(hf_hub)

    home = Path.home()
    # I percorsi specifici macchina (es. D:\...) non sono hardcoded: la scansione
    # generica dei dischi (_extra_drive_model_dirs) copre huggingface\hub,
    # Modelli e models su qualsivoglia lettera di disco locale.
    fixed_cands = [home / ".cache" / "huggingface" / "hub"]
    fixed_cands.extend(_extra_drive_model_dirs())
    for p in fixed_cands:
        if p.is_dir() and p not in candidates:
            candidates.append(p)

    return candidates

def _detect_default_python() -> str:
    """Trova l'interprete Python dedicato al Media Engine (./engines/media_venv) o locale."""
    py_sub = Path("Scripts/python.exe") if sys.platform == "win32" else Path("bin/python")
    for venv_dir in [
        PROJECT_ROOT / "engines" / "media_venv",
        PROJECT_ROOT / ".venv",
        PROJECT_ROOT / "venv",
        BASE_DIR / ".venv",
    ]:
        py_cand = venv_dir / py_sub
        if py_cand.is_file():
            return str(py_cand)

    return sys.executable

def _detect_llama_server() -> Optional[str]:
    """Cerca l'eseguibile di llama-server nel sistema (privilegiando ./bin/ portatile)."""
    exe_name = "llama-server.exe" if sys.platform == "win32" else "llama-server"

    # 1. Nella cartella bin locale del progetto (es. scaricata dal bootstrapper automatico)
    for candidate in [
        PROJECT_ROOT / "bin" / exe_name,
        PROJECT_ROOT / "engines" / "llama" / exe_name,
        BASE_DIR / "bin" / exe_name
    ]:
        if candidate.is_file():
            return str(candidate)

    # 2. Nel PATH di sistema
    which_server = shutil.which("llama-server") or shutil.which("llama-server.exe")
    if which_server:
        return which_server

    # 3. Percorsi standard compilati o cache utente
    home = Path.home()
    for candidate in [
        home / ".unsloth" / "llama.cpp" / "build" / "bin" / "Release" / exe_name,
        home / ".llama" / exe_name,
        home / "llama.cpp" / "build" / "bin" / "Release" / exe_name,
        home / "llama.cpp" / "build" / "bin" / exe_name,
    ]:
        if candidate.is_file():
            return str(candidate)

    return None

DEFAULT_CONFIG: Dict[str, Any] = {
    "app_name": "OmniLocal AI",
    "version": PRODUCT_VERSION,
    "server_host": "0.0.0.0",
    "server_port": 8000,
    "llama_server_url": os.environ.get("LLAMA_SERVER_URL", "http://127.0.0.1:8080"),
    "llama_server_bin": _detect_llama_server(),
    "python_executable": _detect_default_python(),
    "primary_models_dir": str(_detect_default_models_dirs()[0]) if _detect_default_models_dirs() else str(PROJECT_ROOT / "models"),
    "extra_models_dirs": [str(p) for p in _detect_default_models_dirs()[1:]],
    "media_dir": str(DATA_DIR / "media"),
    "database_path": str(DATA_DIR / "app_data.db"),
    "device": "cuda",
    "enable_web_search": True,
    "allow_on_device_offload": True
}

def load_config() -> Dict[str, Any]:
    """Carica la configurazione da config.json o la genera automaticamente con auto-discovery.
    Al primo avvio (config.json assente) genera anche un token API robusto:
    le API sono protette fin da subito senza intervento manuale (spec Fase 2)."""
    config = dict(DEFAULT_CONFIG)
    if CONFIG_FILE.is_file():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
                config.update(saved)
        except Exception as e:
            logger.warning(f"Impossibile leggere {CONFIG_FILE}, uso default: {e}")
    else:
        if not str(config.get("api_token") or "").strip():
            config["api_token"] = secrets.token_urlsafe(32)
            logger.info("Nessun config.json: generato token API automatico per la prima installazione.")
        save_config(config)
    # La versione di prodotto non deve restare bloccata a un valore salvato da
    # una configurazione precedente.
    config["version"] = PRODUCT_VERSION
    return config

def save_config(config: Dict[str, Any]) -> bool:
    """Salva la configurazione su config.json."""
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        logger.error(f"Errore salvataggio {CONFIG_FILE}: {e}")
        return False

def get_python_executable() -> str:
    """Restituisce l'eseguibile Python dedicato al Media Engine (preferendo ./engines/media_venv)."""
    py_sub = Path("Scripts/python.exe") if sys.platform == "win32" else Path("bin/python")
    media_venv_py = PROJECT_ROOT / "engines" / "media_venv" / py_sub
    if media_venv_py.is_file():
        return str(media_venv_py)

    cfg = load_config()
    py = cfg.get("python_executable")
    if py and os.path.isfile(py) and "comfy-desktop" not in py.lower():
        return py
    return _detect_default_python()

def get_all_models_dirs() -> List[Path]:
    """Restituisce tutte le cartelle modelli configurate e accessibili."""
    cfg = load_config()
    dirs = []
    primary = Path(cfg.get("primary_models_dir", ""))
    if primary.is_dir():
        dirs.append(primary)

    for extra in cfg.get("extra_models_dirs", []):
        p = Path(extra)
        if p.is_dir() and p not in dirs:
            dirs.append(p)

    hf_home = os.environ.get("HF_HOME")
    extra_cands = [Path.home() / ".cache" / "huggingface" / "hub"]
    extra_cands.extend(_extra_drive_model_dirs())
    if hf_home:
        extra_cands.insert(0, Path(hf_home) / "hub")

    for custom_candidate in extra_cands:
        if custom_candidate.is_dir() and custom_candidate not in dirs:
            dirs.append(custom_candidate)

    local_m = PROJECT_ROOT / "models"
    if local_m.is_dir() and local_m not in dirs:
        dirs.append(local_m)

    llm_dl = str(cfg.get("llm_download_dir") or "").strip()
    if llm_dl:
        p_dl = Path(llm_dl)
        if p_dl.is_dir() and p_dl not in dirs:
            dirs.insert(0, p_dl)

    return dirs


def _drive_free_gb(path: Path) -> Optional[float]:
    try:
        probe = path
        while not probe.exists() and probe.parent != probe:
            probe = probe.parent
        usage = shutil.disk_usage(str(probe))
        return round(usage.free / (1024 ** 3), 1)
    except Exception:
        return None


_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")


def _get_host_os() -> str:
    return os.name


def _is_windows_style_path(raw: str) -> bool:
    return bool(_WINDOWS_DRIVE_RE.match(raw)) or raw.startswith("\\\\") or ("\\" in raw)


def _is_posix_absolute_path(raw: str) -> bool:
    return raw.startswith("/")


def validate_download_dir(raw_path: str) -> Path:
    """Valida e normalizza una cartella di destinazione download.

    Contratto client-host: il percorso deve usare la sintassi nativa del
    sistema operativo su cui gira il backend (Windows su host nt, POSIX su
    host posix). Rifiuta traversal ('..'), sintassi di un altro sistema
    operativo e directory di sistema.
    """
    cleaned = (raw_path or "").strip()
    if not cleaned:
        raise ValueError("Percorso cartella non valido")
    raw_parts = [part for part in re.split(r"[\\/]+", cleaned) if part]
    if ".." in raw_parts:
        raise ValueError("Percorso cartella non valido: traversal '..' non consentito")

    host_os = _get_host_os()
    if host_os != "nt" and _is_windows_style_path(cleaned):
        raise ValueError(
            "Percorso in sintassi Windows non valido su questo host POSIX: "
            "usa un percorso nativo (es. /home/user/models)."
        )
    if host_os == "nt" and _is_posix_absolute_path(cleaned):
        raise ValueError(
            "Percorso in sintassi POSIX non valido su questo host Windows: "
            "usa un percorso nativo (es. C:\\Modelli\\LLM)."
        )

    p = Path(cleaned).expanduser()
    if not p.is_absolute():
        p = (PROJECT_ROOT / p).resolve()
    else:
        p = p.resolve()

    low = str(p).lower().rstrip("\\/")
    if host_os == "nt":
        forbidden = ("c:\\windows", "c:\\program files", "c:\\program files (x86)")
    else:
        forbidden = ("/bin", "/sbin", "/usr", "/etc", "/system", "/proc", "/sys", "/dev")
    if any(low == f or low.startswith(f + "\\") or low.startswith(f + "/") for f in forbidden):
        raise ValueError("Percorso di sistema non consentito per il download dei modelli")
    return p


def get_default_llm_download_dir() -> Path:
    """Restituisce la cartella predefinita per salvare i modelli GGUF (privilegia <Drive>:\\Modelli\\LLM se presente)."""
    cfg = load_config()
    configured = str(cfg.get("llm_download_dir") or "").strip()
    if configured:
        try:
            return validate_download_dir(configured)
        except ValueError:
            pass

    # Cerca una cartella "Modelli" già configurata (es. G:\Modelli\Immagini -> G:\Modelli\LLM)
    candidates: List[Path] = []
    for raw in [cfg.get("primary_models_dir", ""), *(cfg.get("extra_models_dirs") or [])]:
        if not raw:
            continue
        p = Path(str(raw))
        if p.name.lower() in ("immagini", "images", "llm") and p.parent.name.lower() in ("modelli", "models"):
            candidates.append(p.parent / "LLM")
        elif p.name.lower() in ("modelli", "models"):
            candidates.append(p / "LLM")
    for drv_dir in _extra_drive_model_dirs():
        if drv_dir.name.lower() in ("modelli", "models"):
            candidates.append(drv_dir / "LLM")

    if candidates:
        # Scegli quella sul disco con più spazio libero
        best = max(candidates, key=lambda c: _drive_free_gb(c) or 0.0)
        return best

    return PROJECT_ROOT / "models" / "llm"


def register_model_dir(dir_path: Path) -> None:
    """Assicura che dir_path (o una sua cartella padre già coperta) sia indicizzata da scan_discovered_models()."""
    resolved = dir_path.resolve()
    existing = [d.resolve() for d in get_all_models_dirs()]
    for d in existing:
        if resolved == d or d in resolved.parents:
            return
    cfg = load_config()
    extras = list(cfg.get("extra_models_dirs") or [])
    if str(resolved) not in extras:
        extras.insert(0, str(resolved))
        cfg["extra_models_dirs"] = extras
        save_config(cfg)


def get_llm_download_targets() -> Dict[str, Any]:
    """Elenca le cartelle suggerite su tutti i dischi disponibili con relativo spazio libero in GB."""
    default_dir = get_default_llm_download_dir()
    cfg = load_config()
    raw_cands: List[Tuple[str, Path]] = []

    if str(cfg.get("llm_download_dir") or "").strip():
        raw_cands.append(("Cartella predefinita salvata", default_dir))

    for drv_dir in _extra_drive_model_dirs():
        if drv_dir.name.lower() in ("modelli", "models"):
            raw_cands.append((f"{drv_dir / 'LLM'}", drv_dir / "LLM"))
            raw_cands.append((f"{drv_dir}", drv_dir))
    for extra in cfg.get("extra_models_dirs") or []:
        p = Path(str(extra))
        if p.name.lower() in ("modelli", "models"):
            raw_cands.append((f"{p / 'LLM'}", p / "LLM"))
    local_llm = PROJECT_ROOT / "models" / "llm"
    raw_cands.append((f"Cartella progetto ({local_llm})", local_llm))

    seen = set()
    options: List[Dict[str, Any]] = []
    # Metti sempre default_dir per primo
    ordered = [(f"Predefinita ({default_dir})", default_dir)] + raw_cands
    for label, p in ordered:
        key = str(p).lower()
        if key in seen:
            continue
        seen.add(key)
        free_gb = _drive_free_gb(p)
        options.append({
            "path": str(p),
            "label": label,
            "free_gb": free_gb,
            "is_default": key == str(default_dir).lower(),
        })
    return {
        "default_dir": str(default_dir),
        "candidates": options,
    }

def scan_discovered_models() -> Dict[str, Any]:
    """Scansiona tutti i dischi/cartelle per trovare pesi .safetensors (diffusione) e .gguf (LLM)."""
    search_dirs = get_all_models_dirs()
    
    diffusion_models = []
    llm_models = []
    vae_models = []
    text_encoders = []
    
    seen_files = set()

    for base in search_dirs:
        try:
            # 1. Cerca safetensors
            for ext in ("*.safetensors", "*.ckpt"):
                for f in base.glob(f"**/{ext}"):
                    if f.name in seen_files:
                        continue
                    seen_files.add(f.name)
                    size_gb = round(f.stat().st_size / (1024**3), 2)
                    path_str = str(f.resolve())
                    parent_name = f.parent.name.lower()
                    
                    if "vae" in parent_name or "vae" in f.name.lower():
                        vae_models.append({"name": f.name, "path": path_str, "size_gb": size_gb})
                    elif "text_encoder" in parent_name or "clip" in parent_name or "clip" in f.name.lower() or "qwen3vl" in f.name.lower():
                        text_encoders.append({"name": f.name, "path": path_str, "size_gb": size_gb})
                    else:
                        diffusion_models.append({
                            "name": f.name,
                            "path": path_str,
                            "size_gb": size_gb,
                            "is_qwen": "qwen" in f.name.lower(),
                            "is_krea": "krea" in f.name.lower(),
                            "is_flux": "flux" in f.name.lower()
                        })

            # 2. Cerca GGUF per LLM (escludendo modelli diffusione video/immagini, text encoder e draft GGUF)
            for f in base.glob("**/*.gguf"):
                if f.name in seen_files:
                    continue
                seen_files.add(f.name)
                size_gb = round(f.stat().st_size / (1024**3), 2)
                path_str = str(f.resolve())
                fn_l = f.name.lower()
                parent_l = f.parent.name.lower()
                parts_l = {p.lower() for p in f.parts}

                if "vae" in parent_l or "vae" in fn_l:
                    vae_models.append({"name": f.name, "path": path_str, "size_gb": size_gb})
                    continue
                if parent_l in ("text_encoders", "clip") or any(k in fn_l for k in ("umt5", "t5xxl", "t5-v1", "clip_l", "clip_g")):
                    text_encoders.append({"name": f.name, "path": path_str, "size_gb": size_gb})
                    continue
                if "diffusion_models" in parts_l or "unet" in parts_l or any(k in fn_l for k in ("wan2.", "wan2_", "flux", "hunyuan", "ltx", "cogvideo", "z_image", "z-image")):
                    diffusion_models.append({
                        "name": f.name,
                        "path": path_str,
                        "size_gb": size_gb,
                        "is_qwen": "qwen" in fn_l,
                        "is_krea": "krea" in fn_l,
                        "is_flux": "flux" in fn_l,
                    })
                    continue
                if any(k in fn_l for k in ("dflash", "dspark", "repair-lora", "-lora.gguf", "ngram")) or "engram" in fn_l or "engram" in parts_l or re.search(r"[-_]ple[-_.]", fn_l):
                    continue
                shard_m = re.search(r"-(\d{5})-of-\d{5}\.gguf$", fn_l)
                if shard_m and shard_m.group(1) != "00001":
                    continue

                llm_models.append({
                    "name": f.name,
                    "path": path_str,
                    "size_gb": size_gb,
                    "is_vision": "mmproj" in fn_l
                })
        except Exception as e:
            logger.debug(f"Errore scansione {base}: {e}")

    return {
        "search_dirs": [str(d) for d in search_dirs],
        "diffusion_models": diffusion_models,
        "llm_models": llm_models,
        "vae_models": vae_models,
        "text_encoders": text_encoders
    }
