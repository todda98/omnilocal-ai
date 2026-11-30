"""
OmniLocal AI - Configuration & Dynamic Model Auto-Discovery System
Permette all'applicazione di funzionare in modo 100% autonomo e portatile
senza dipendenze fisse o percorsi hardcoded legati a un singolo utente o vendor.
"""

import os
import sys
import json
import shutil
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional

logger = logging.getLogger("omnilocal.config")

BASE_DIR = Path(__file__).parent.resolve()
PROJECT_ROOT = BASE_DIR.parent.resolve()
CONFIG_FILE = BASE_DIR / "config.json"

def _detect_comfy_yaml_models_dirs() -> List[Path]:
    """Legge eventuali file YAML di ComfyUI Desktop / ComfyUI per trovare cartelle modelli esterne (base_path)."""
    found: List[Path] = []
    home = Path.home()
    yaml_candidates: List[Path] = []

    comfy_desktop_paths_dir = home / "AppData" / "Roaming" / "Comfy Desktop" / "instance-model-paths"
    if comfy_desktop_paths_dir.is_dir():
        yaml_candidates.extend(sorted(comfy_desktop_paths_dir.glob("*.yaml")))

    for extra_yaml in [
        home / "ComfyUI" / "extra_model_paths.yaml",
        Path("C:/ComfyUI/extra_model_paths.yaml"),
        Path("D:/ComfyUI/extra_model_paths.yaml"),
    ]:
        if extra_yaml.is_file():
            yaml_candidates.append(extra_yaml)

    for yfile in yaml_candidates:
        try:
            with open(yfile, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    stripped = line.strip()
                    if stripped.startswith("#"):
                        continue
                    if stripped.lower().startswith("base_path:"):
                        raw_val = stripped.split(":", 1)[1].strip().strip("'\"")
                        if raw_val:
                            p = Path(raw_val)
                            if p.is_dir() and p not in found:
                                found.append(p)
        except Exception as e:
            logger.debug(f"Impossibile leggere {yfile}: {e}")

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

    # 3. Percorsi base_path configurati nei file YAML di ComfyUI Desktop / ComfyUI
    for p in _detect_comfy_yaml_models_dirs():
        if p not in candidates:
            candidates.append(p)

    # 4. ComfyUI Desktop Shared models su Windows / Mac / Linux
    home = Path.home()
    comfy_desktop = home / "AppData" / "Local" / "Comfy-Desktop" / "ComfyUI-Shared" / "models"
    if comfy_desktop.is_dir() and comfy_desktop not in candidates:
        candidates.append(comfy_desktop)

    # 5. Installazioni standard ComfyUI standalone
    for p in [Path("C:/ComfyUI/models"), Path("D:/ComfyUI/models"), home / "ComfyUI" / "models"]:
        if p.is_dir() and p not in candidates:
            candidates.append(p)

    # 6. HuggingFace cache
    hf_cache = home / ".cache" / "huggingface" / "hub"
    if hf_cache.is_dir() and hf_cache not in candidates:
        candidates.append(hf_cache)

    return candidates

def _detect_default_python() -> str:
    """Trova l'interprete Python più idoneo con supporto PyTorch / GPU."""
    # 1. Se il Python corrente ha PyTorch, usa sys.executable
    try:
        import torch
        return sys.executable
    except ImportError:
        pass

    # 2. Python di ComfyUI Desktop (ha già torch cu12x/cu13x compilato)
    home = Path.home()
    comfy_py = home / "AppData" / "Local" / "Comfy-Desktop" / "ComfyUI-Installs" / "ComfyUI" / "ComfyUI" / ".venv" / "Scripts" / "python.exe"
    if comfy_py.is_file():
        return str(comfy_py)

    # 3. Virtualenv locale del progetto
    for venv_path in [
        PROJECT_ROOT / ".venv" / "Scripts" / "python.exe",
        PROJECT_ROOT / "venv" / "Scripts" / "python.exe",
        BASE_DIR / ".venv" / "Scripts" / "python.exe"
    ]:
        if venv_path.is_file():
            return str(venv_path)

    # Fallback: Python di sistema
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
    "version": "2.0.0",
    "server_host": "0.0.0.0",
    "server_port": 8000,
    "llama_server_url": os.environ.get("LLAMA_SERVER_URL", "http://127.0.0.1:8080"),
    "llama_server_bin": _detect_llama_server(),
    "python_executable": _detect_default_python(),
    "primary_models_dir": str(_detect_default_models_dirs()[0]) if _detect_default_models_dirs() else str(PROJECT_ROOT / "models"),
    "extra_models_dirs": [str(p) for p in _detect_default_models_dirs()[1:]],
    "media_dir": str(BASE_DIR / "media"),
    "database_path": str(BASE_DIR / "app_data.db"),
    "device": "cuda",
    "enable_web_search": True,
    "allow_on_device_offload": True
}

def load_config() -> Dict[str, Any]:
    """Carica la configurazione da config.json o la genera automaticamente con auto-discovery."""
    config = dict(DEFAULT_CONFIG)
    if CONFIG_FILE.is_file():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
                config.update(saved)
        except Exception as e:
            logger.warning(f"Impossibile leggere {CONFIG_FILE}, uso default: {e}")
    else:
        save_config(config)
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
    """Restituisce l'eseguibile Python valido per PyTorch/GPU."""
    cfg = load_config()
    py = cfg.get("python_executable")
    if py and os.path.isfile(py):
        return py
    return _detect_default_python()

def get_comfy_dir() -> Optional[str]:
    """Rileva la directory radice di ComfyUI se presente nel sistema."""
    home = Path.home()
    for cand in [
        os.environ.get("COMFYUI_DIR"),
        home / "AppData" / "Local" / "Comfy-Desktop" / "ComfyUI-Installs" / "ComfyUI" / "ComfyUI",
        home / "ComfyUI",
        Path("C:/ComfyUI"),
        Path("D:/ComfyUI")
    ]:
        if cand and Path(cand).is_dir():
            return str(cand)
    return None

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

    # Includi cartelle configurate via ComfyUI YAML e cartelle standard su D:
    for custom_candidate in [*_detect_comfy_yaml_models_dirs(), Path(r"D:\Modelli"), Path(r"D:\huggingface\hub")]:
        if custom_candidate.is_dir() and custom_candidate not in dirs:
            dirs.append(custom_candidate)
            
    # Include sempre anche ./models locale se esiste
    local_m = PROJECT_ROOT / "models"
    if local_m.is_dir() and local_m not in dirs:
        dirs.append(local_m)
        
    return dirs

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

            # 2. Cerca GGUF per LLM
            for f in base.glob("**/*.gguf"):
                if f.name in seen_files:
                    continue
                seen_files.add(f.name)
                size_gb = round(f.stat().st_size / (1024**3), 2)
                llm_models.append({
                    "name": f.name,
                    "path": str(f.resolve()),
                    "size_gb": size_gb,
                    "is_vision": "mmproj" in f.name.lower()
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
