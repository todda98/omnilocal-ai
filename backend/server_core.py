"""
server_core — helper condivisi tra main e i router: token API, telemetria GPU,
bootstrap llama-server, sandbox del workspace e sanitizzazione settings.
"""
import base64
import logging
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from fastapi import HTTPException

import pc_agent
import pro_bridge
from config import load_config
from database import get_settings
from llama_manager import llama_manager
from qwen_omni_engine import qwen_omni_manager


def _evict_media_if_available() -> None:
    mod = pro_bridge.optional_import("media_engine")
    if mod is not None and hasattr(mod, "evict_media_for_chat"):
        mod.evict_media_for_chat()

logger = logging.getLogger("omnilocal")

app_cfg = load_config()
LLAMA_SERVER_URL = app_cfg.get("llama_server_url", os.environ.get("LLAMA_SERVER_URL", "http://127.0.0.1:8080"))


def get_configured_api_token() -> str:
    """Token Bearer opzionale per proteggere le API (env OMNILOCAL_API_TOKEN > config.json)."""
    env_tok = os.environ.get("OMNILOCAL_API_TOKEN", "").strip()
    if env_tok:
        return env_tok
    return str(load_config().get("api_token") or "").strip()


# Chiavi di config.json modificabili via POST /api/system/config (whitelist).
ALLOWED_CONFIG_KEYS = {
    "primary_models_dir",
    "extra_models_dirs",
    "llm_download_dir",
    "device",
    "enable_web_search",
    "allow_on_device_offload",
    "llama_server_url",
}


def _resolve_gguf_model_path(model_ref: Optional[str]) -> Optional[str]:
    """Risolve un percorso o nome GGUF in un file esistente su disco."""
    ref = (model_ref or "").strip()
    if not ref:
        return None
    if os.path.isfile(ref):
        return ref
    try:
        from system_scanner import scan_discovered_models
        scanned = scan_discovered_models()
        ref_lower = ref.lower()
        for m in scanned.get("llm_models", []):
            p = str(m.get("path") or "")
            n = str(m.get("name") or "")
            if ref == p or ref == n or ref_lower == p.lower() or ref_lower == n.lower() or ref_lower in p.lower():
                if os.path.isfile(p):
                    return p
    except Exception:
        pass
    return None


def ensure_llama_server(model_path: Optional[str] = None) -> bool:
    """Verifica se il modello LLM è attivo su GPU; se necessario avvia il modello richiesto o flagship."""
    _media_mod = pro_bridge.optional_import("media_engine")
    current_job = getattr(_media_mod, "current_job", {}) if _media_mod is not None else {}
    if current_job.get("status") in ["swapping_vram", "downloading", "loading_model", "generating"]:
        return False

    resolved_target = _resolve_gguf_model_path(model_path) if model_path else None
    is_healthy = llama_manager.check_health()
    if is_healthy:
        if not resolved_target:
            return True
        cur_path = str((llama_manager.current_model_info or {}).get("path") or "")
        if cur_path and (
            os.path.normcase(os.path.abspath(cur_path)) == os.path.normcase(os.path.abspath(resolved_target))
            or Path(cur_path).name.lower() == Path(resolved_target).name.lower()
        ):
            return True

    qwen_omni_manager.unload_if_active()
    _evict_media_if_available()
    if llama_manager.status != "loading" or resolved_target:
        configured_ctx = int(get_settings().get("context_window", 51200) or 51200)
        started = llama_manager.start_model(model_path=resolved_target, ctx_size=configured_ctx)
        if not started:
            return False

    # Attendi che il server sia pronto (interrompi subito se va in error/stopped)
    for _ in range(240):
        time.sleep(1.0)
        if llama_manager.check_health():
            return True
        if llama_manager.status in ("error", "stopped"):
            return False
    return False

def get_gpu_status() -> Dict[str, Any]:
    tel = llama_manager.get_gpu_telemetry()
    tot = int(tel.get("vram_total_mb") or 0)
    used = int(tel.get("vram_used_mb") or 0)
    free = int(tel.get("vram_free_mb") or max(0, tot - used))
    return {
        "available": bool(tel.get("cuda_available") or tel.get("backend") in ("rocm", "mps")),
        "name": tel.get("name", "Host System"),
        "memory_total_mb": tot,
        "memory_used_mb": used,
        "memory_free_mb": free,
        "temp_c": int(tel.get("temperature_c") or 0),
        "utilization_pct": int(tel.get("gpu_util_percent") or 0),
        "backend": tel.get("backend", "cpu"),
        "compute_cap": str(tel.get("compute_cap") or ""),
        "vram_warning": str(tel.get("vram_warning") or ""),
    }

def _sanitize_settings_for_client(raw: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(raw)
    ak = str(out.get("api_key") or "")
    sk = str(out.get("strata_api_key") or "")
    out["has_api_key"] = str(bool(ak)).lower()
    out["api_key_masked"] = (f"{ak[:4]}...{ak[-4:]}" if len(ak) > 9 else ("••••" if ak else ""))
    out["has_strata_api_key"] = str(bool(sk)).lower()
    out["api_key"] = ""
    out["strata_api_key"] = ""
    return out


_BLOCKED_WS_PARTS = {".git", ".venv", "venv", "node_modules", "__pycache__"}
_BLOCKED_WS_FILES = {".env", "omnilocal.db", "omnilocal.db-wal", "omnilocal.db-shm"}


def _resolve_workspace_safe(raw_path: str) -> tuple[Path, str]:
    cleaned = (raw_path or "").strip().strip('"').strip("'")
    if cleaned.lower().startswith("file:///"):
        cleaned = cleaned[8:]
        if not re.match(r"^[a-zA-Z]:[/\\]", cleaned):
            cleaned = "/" + cleaned
    cleaned = cleaned.replace("\\", "/")
    root = pc_agent.DEFAULT_CWD.resolve()
    cand = Path(cleaned)
    target = cand.resolve() if cand.is_absolute() else (root / cleaned.lstrip("/")).resolve()
    if (not target.exists() or not target.is_file()) and "/" not in cleaned.lstrip("/"):
        req_name = Path(cleaned).name
        req_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", Path(req_name).stem).strip("_").lower()
        req_ext = Path(req_name).suffix.lower()
        if req_stem:
            search_dirs = [root / "scratch" / "_uploads", root / "scratch" / "_previews"]
            matches = []
            for sdir in search_dirs:
                if sdir.exists() and sdir.is_dir():
                    for f in sdir.iterdir():
                        if not f.is_file():
                            continue
                        if req_ext and f.suffix.lower() != req_ext:
                            continue
                        tail_stem = re.sub(r"^\d{8}_\d{6}_\d+_", "", f.stem).lower()
                        if (
                            f.name.lower() == req_name.lower()
                            or tail_stem == req_stem
                            or (len(tail_stem) >= 16 and req_stem.startswith(tail_stem))
                            or (len(req_stem) >= 16 and tail_stem.startswith(req_stem[:32]))
                        ):
                            try:
                                matches.append((f.stat().st_mtime, f))
                            except OSError:
                                matches.append((0.0, f))
            if matches:
                matches.sort(key=lambda x: x[0], reverse=True)
                target = matches[0][1].resolve()
    try:
        rel = target.relative_to(root).as_posix()
    except ValueError:
        raise HTTPException(status_code=403, detail="Percorso fuori dal workspace OmniLocal.")
    parts_lower = {p.lower() for p in Path(rel).parts}
    if parts_lower & _BLOCKED_WS_PARTS or target.name.lower() in _BLOCKED_WS_FILES or target.suffix.lower() in (".pem", ".key", ".sqlite", ".db"):
        raise HTTPException(status_code=403, detail="Accesso negato a file sensibile o di ambiente.")
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail=f"File non trovato: {rel}")
    return target, rel


def _classify_workspace_kind(path_obj: Path) -> str:
    ext = path_obj.suffix.lower()
    if ext in (".html", ".htm"):
        return "html"
    if ext in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".bmp", ".ico"):
        return "image"
    if ext in (".md", ".markdown"):
        return "markdown"
    if ext in (".py", ".ts", ".tsx", ".js", ".jsx", ".json", ".css", ".scss", ".txt", ".log", ".yaml", ".yml", ".toml", ".xml", ".sh", ".ps1", ".bat", ".sql", ".csv"):
        return "code"
    return "binary"


def _save_data_url_upload(data_url: str, orig_name: str) -> Optional[str]:
    m = re.match(r"^data:(image/[a-zA-Z0-9.+-]+);base64,(.+)$", (data_url or "").strip(), re.DOTALL)
    if not m:
        return None
    mime_t, b64_payload = m.group(1).lower(), m.group(2)
    ext_map = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "image/gif": ".gif", "image/svg+xml": ".svg"}
    ext = ext_map.get(mime_t, ".png")
    safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", Path(orig_name or "image").stem)[:64].strip("_") or "upload"
    ts_tag = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:20]
    up_dir = pc_agent.DEFAULT_CWD / "scratch" / "_uploads"
    up_dir.mkdir(parents=True, exist_ok=True)
    out_file = up_dir / f"{ts_tag}_{safe_stem}{ext}"
    out_file.write_bytes(base64.b64decode(b64_payload))
    return out_file.relative_to(pc_agent.DEFAULT_CWD).as_posix()




async def get_active_llama_url() -> str:
    """URL base del provider LLM attivo (fix: era usata da /api/media/enhance-prompt ma mai definita)."""
    settings = get_settings()
    provider = str(settings.get("llm_provider") or "local")
    if provider == "strata":
        base = str(settings.get("strata_url") or "").strip()
        if base:
            return base.rstrip("/")
        return LLAMA_SERVER_URL
    if provider == "api":
        base = str(settings.get("api_base_url") or "").strip()
        if not base:
            raise RuntimeError("Nessun api_base_url configurato per il provider API.")
        return base.rstrip("/")
    return LLAMA_SERVER_URL
