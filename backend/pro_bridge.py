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
    "mesh": "mesh_relay",
    "worldfin": "worldfin_connector",
    "vinted": "vinted_connector",
}

_INSTALLED = False


def is_pro_disabled() -> bool:
    """Return True if Pro loading was explicitly disabled via env var (e.g. Core-only CI/testing)."""
    return os.environ.get("OMNILOCAL_DISABLE_PRO", "").strip().lower() in ("1", "true", "yes", "on")


def _module_file_exists(base_dir: Path, dotted_name: str) -> bool:
    parts = dotted_name.split(".")
    as_file = base_dir.joinpath(*parts[:-1], f"{parts[-1]}.py")
    as_pkg = base_dir.joinpath(*parts, "__init__.py")
    return as_file.is_file() or as_pkg.is_file()


def has_pro_module(name: str) -> bool:
    """Return True if the named module exists in `omnilocal_pro/backend/` (or locally in Core)."""
    if is_pro_disabled():
        return _module_file_exists(BACKEND_DIR, name)
    if PRO_BACKEND_DIR.is_dir() and _module_file_exists(PRO_BACKEND_DIR, name):
        return True
    return _module_file_exists(BACKEND_DIR, name)


def is_pro_available() -> bool:
    """Return True if the private `omnilocal_pro/` bundle is installed and enabled."""
    if is_pro_disabled() or not PRO_BACKEND_DIR.is_dir():
        return False
    return any(_module_file_exists(PRO_BACKEND_DIR, probe) for probe in PRO_CAPABILITY_PROBES.values())


def get_programs_root() -> Path:
    """Return the active internal web-apps directory (`omnilocal_pro/programs` when Pro is active)."""
    if not is_pro_disabled():
        pro_programs = PRO_DIR / "programs"
        if pro_programs.is_dir():
            return pro_programs.resolve()
    return (REPO_ROOT / "programs").resolve()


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
    modules = {cap: has_pro_module(probe) for cap, probe in PRO_CAPABILITY_PROBES.items()}
    return {
        "pro_available": is_pro_available(),
        "modules": modules,
    }
