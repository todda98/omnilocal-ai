"""Optional loader for private OmniLocal AI Pro modules (`omnilocal_pro/`).

OmniLocal AI uses an Open-Core architecture:
- The public repository (`todda98/omnilocal.ai`, AGPL-3.0) contains the clean
  open-source core: local chat, local GGUF / Strata & external API LLM
  providers, SSE streaming, voice (STT/TTS/Omni), OpenAI-compatible chat
  gateway, system settings, backup, and quick start.
- Optional Pro modules (image generation / media studio, domain agents &
  autonomous computer-use agent, projects workspaces, App Factory & internal
  apps under `programs/`, semantic memory v2 / RAG, external integrations,
  extensions/MCP, device bridge, mesh relay, vertical connectors) live in the
  private gitignored `omnilocal_pro/` directory (typically a separate private
  Git repository).

When `omnilocal_pro/` is present locally and `OMNILOCAL_DISABLE_PRO` is not set,
`install_pro_aliases()` wires `omnilocal_pro/backend` into `sys.path` and
extends `routers.__path__` / `features.__path__` so all existing imports run
seamlessly with zero duplication.
When absent (e.g. open-source clones or GitHub CI), `is_pro_available()` returns
False and the Core starts cleanly with zero errors.
"""
from __future__ import annotations

import importlib
import importlib.util
import os
import sys
from pathlib import Path
from types import ModuleType
from typing import Dict, Optional

BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent
PRO_DIR = Path(os.environ.get("OMNILOCAL_PRO_DIR", str(REPO_ROOT / "omnilocal_pro"))).resolve()
PRO_BACKEND_DIR = PRO_DIR / "backend"

PRO_CAPABILITY_PROBES: Dict[str, str] = {
    "media": "media_engine",
    "agents": "agent_runner",
    "computer_use": "pc_computer_agent",
    "projects": "projects_manager",
    "apps": "features.apps.router",
    "programs": "features.programs.router",
    "personal_os": "features.finance.router",
    "pantry": "features.pantry.router",
    "training": "features.training.router",
    "memory": "memory_manager",
    "integrations": "routers.integrations",
    "extensions": "extensions_engine",
    "device_bridge": "device_bridge",
    "teams": "teams_manager",
    "mesh": "mesh_relay",
    "worldfin": "worldfin_connector",
    "vinted": "vinted_connector",
    "lsp": "lsp_bridge",
    "ptc": "ptc_runtime",
    "scheduler": "agent_scheduler",
    "cad": "features.cad.router",
}

_INSTALLED = False
_CAPABILITY_REGISTRY: Dict[str, object] = {}


def register_capability(name: str, provider: object) -> None:
    """Register a named capability seam (used by Pro modules or tests to extend Core cleanly)."""
    key = (name or "").strip().lower()
    if key:
        _CAPABILITY_REGISTRY[key] = provider


def unregister_capability(name: str) -> None:
    """Remove a registered capability seam (primarily for tests/teardown)."""
    key = (name or "").strip().lower()
    _CAPABILITY_REGISTRY.pop(key, None)


def get_capability(name: str, fallback_module: Optional[str] = None) -> Optional[object]:
    """Retrieve a registered capability seam, optionally lazy-importing a Pro module when enabled.

    Returns None cleanly when `OMNILOCAL_DISABLE_PRO=1` or the capability is unavailable.
    """
    key = (name or "").strip().lower()
    if is_pro_disabled():
        return None
    if key in _CAPABILITY_REGISTRY:
        return _CAPABILITY_REGISTRY[key]
    mod_name = fallback_module or PRO_CAPABILITY_PROBES.get(key)
    if mod_name:
        mod = optional_import(mod_name)
        if mod is not None:
            _CAPABILITY_REGISTRY.setdefault(key, mod)
            return _CAPABILITY_REGISTRY[key]
    return None


def list_capabilities() -> Dict[str, bool]:
    """Return a boolean map of all known capability seams (registered + discoverable Pro probes)."""
    if is_pro_disabled():
        return {cap: False for cap in PRO_CAPABILITY_PROBES}
    if getattr(sys, "frozen", False):
        try:
            from licensing import get_licensing_status
            st = get_licensing_status()
            if st.get("mode") == "strict" and not st.get("license_valid"):
                return {cap: False for cap in PRO_CAPABILITY_PROBES}
        except Exception:
            # Fail-closed in frozen binaries if license verification errors out
            return {cap: False for cap in PRO_CAPABILITY_PROBES}
    caps: Dict[str, bool] = {cap: has_pro_module(probe) for cap, probe in PRO_CAPABILITY_PROBES.items()}
    for key in _CAPABILITY_REGISTRY:
        caps[key] = True
    return caps


def is_pro_disabled() -> bool:
    """Return True if Pro loading was explicitly disabled via env var (e.g. Core-only CI/testing)."""
    return os.environ.get("OMNILOCAL_DISABLE_PRO", "").strip().lower() in ("1", "true", "yes", "on")


def _module_file_exists(base_dir: Path, dotted_name: str) -> bool:
    parts = dotted_name.split(".")
    parent = base_dir.joinpath(*parts[:-1]) if len(parts) > 1 else base_dir
    stem = parts[-1]
    if (parent / f"{stem}.py").is_file():
        return True
    if (base_dir.joinpath(*parts, "__init__.py")).is_file():
        return True
    # Also recognize native compiled extensions (.pyd on Windows, .so on Linux/macOS)
    if parent.is_dir():
        for ext in (".pyd", ".so"):
            if (parent / f"{stem}{ext}").is_file():
                return True
            if any(parent.glob(f"{stem}.*{ext}")):
                return True
    return False


def _module_importable_when_frozen(dotted_name: str) -> bool:
    if not getattr(sys, "frozen", False):
        return False
    try:
        return importlib.util.find_spec(dotted_name) is not None
    except Exception:
        return False


def has_pro_module(name: str) -> bool:
    """Return True if the named module exists in `omnilocal_pro/backend/` (or locally in Core/frozen)."""
    if is_pro_disabled():
        return _module_file_exists(BACKEND_DIR, name)
    if PRO_BACKEND_DIR.is_dir() and _module_file_exists(PRO_BACKEND_DIR, name):
        return True
    if _module_file_exists(BACKEND_DIR, name):
        return True
    return _module_importable_when_frozen(name)


def is_pro_available() -> bool:
    """Return True if the private `omnilocal_pro/` bundle is installed and enabled."""
    if is_pro_disabled():
        return False
    if getattr(sys, "frozen", False):
        try:
            from licensing import get_licensing_status
            st = get_licensing_status()
            if st.get("mode") == "strict" and not st.get("license_valid"):
                return False
        except Exception:
            # Fail-closed in frozen binaries
            return False
        return any(_module_importable_when_frozen(probe) for probe in PRO_CAPABILITY_PROBES.values())
    if not PRO_BACKEND_DIR.is_dir():
        return False
    return any(_module_file_exists(PRO_BACKEND_DIR, probe) for probe in PRO_CAPABILITY_PROBES.values())


def get_programs_root() -> Path:
    """Return the built-in internal web-apps directory (`omnilocal_pro/programs` when Pro is active)."""
    if not is_pro_disabled():
        pro_programs = PRO_DIR / "programs"
        if pro_programs.is_dir():
            return pro_programs.resolve()
    return (REPO_ROOT / "programs").resolve()


def get_user_programs_root() -> Path:
    """Return a writable directory for user/agent-created App Factory web apps.

    When `OMNILOCAL_DATA_DIR` is set (frozen Windows installer), store generated
    apps under `<OMNILOCAL_DATA_DIR>/programs` so writes succeed even when the
    app is installed under a read-only folder (e.g. `Program Files`).
    """
    data_dir = os.environ.get("OMNILOCAL_DATA_DIR", "").strip()
    if data_dir:
        p = Path(data_dir).expanduser().resolve() / "programs"
        try:
            p.mkdir(parents=True, exist_ok=True)
            return p
        except Exception:
            pass
    return get_programs_root()


def install_pro_aliases() -> bool:
    """Expose private `omnilocal_pro/backend` modules under standard backend/routers/features imports."""
    global _INSTALLED
    if is_pro_disabled():
        return False
    if not PRO_BACKEND_DIR.is_dir():
        return False

    pro_backend_str = str(PRO_BACKEND_DIR)
    if pro_backend_str not in sys.path:
        sys.path.append(pro_backend_str)

    # Extend existing Core packages (`routers`, `features`) so submodules located in
    # `omnilocal_pro/backend/routers` and `omnilocal_pro/backend/features` resolve natively.
    for pkg_name in ("routers", "features"):
        sub_dir = PRO_BACKEND_DIR / pkg_name
        if not sub_dir.is_dir():
            continue
        try:
            pkg = importlib.import_module(pkg_name)
            sub_str = str(sub_dir)
            if hasattr(pkg, "__path__") and sub_str not in pkg.__path__:
                pkg.__path__.append(sub_str)  # type: ignore[attr-defined]
        except Exception:
            pass

    _INSTALLED = True
    return is_pro_available()


def optional_import(module_name: str) -> Optional[ModuleType]:
    """Import a Pro module if available; return None cleanly when absent or disabled."""
    if not has_pro_module(module_name):
        return None
    if not _INSTALLED and not is_pro_disabled():
        install_pro_aliases()
    try:
        return importlib.import_module(module_name)
    except ModuleNotFoundError:
        return None


def get_pro_capabilities() -> Dict[str, object]:
    """Return a JSON-serializable map of available Pro capabilities for `/api/status` & UI."""
    modules = list_capabilities()
    return {
        "pro_available": is_pro_available(),
        "modules": modules,
    }
