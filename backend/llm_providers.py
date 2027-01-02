"""
OmniLocal AI - Universal LLM Provider & Auto-Discovery (Local llama.cpp / Strata / OpenRouter & Custom APIs)
Consente di scegliere dinamicamente se usare modelli GGUF locali (caricati solo su richiesta),
istanze locali Strata (auto-rilevate da AppData/Local/Strata + ~/.strata) oppure API OpenAI-compatibili
come OpenRouter, OpenAI, Groq, Together, DeepSeek, Ollama/LM Studio/vLLM o endpoint custom.
"""

import asyncio
import glob
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx

logger = logging.getLogger("omnilocal.providers")

API_PROVIDER_PRESETS: List[Dict[str, str]] = [
    {"id": "openrouter", "name": "OpenRouter", "base_url": "https://openrouter.ai/api/v1", "sample_model": "qwen/qwen3-32b"},
    {"id": "openai", "name": "OpenAI", "base_url": "https://api.openai.com/v1", "sample_model": "gpt-4o-mini"},
    {"id": "groq", "name": "Groq", "base_url": "https://api.groq.com/openai/v1", "sample_model": "llama-3.3-70b-versatile"},
    {"id": "deepseek", "name": "DeepSeek", "base_url": "https://api.deepseek.com/v1", "sample_model": "deepseek-chat"},
    {"id": "together", "name": "Together AI", "base_url": "https://api.together.xyz/v1", "sample_model": "Qwen/Qwen2.5-72B-Instruct-Turbo"},
    {"id": "gemini_openai", "name": "Google Gemini (OpenAI Compat)", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "sample_model": "gemini-2.5-flash"},
    {"id": "ollama", "name": "Ollama Locale", "base_url": "http://127.0.0.1:11434/v1", "sample_model": "qwen2.5:14b"},
    {"id": "lmstudio", "name": "LM Studio Locale", "base_url": "http://127.0.0.1:1234/v1", "sample_model": "local-model"},
    {"id": "magnitude", "name": "Magnitude (GPU+RAM+SSD / :10100)", "base_url": "http://127.0.0.1:10100/v1", "sample_model": "qwen3.8-flash-next"},
    {"id": "ninfer_v100", "name": "ninfer-v100 (CUDA sm_70 / :8080)", "base_url": "http://127.0.0.1:8080/v1", "sample_model": "qwen4-35b-a3b"},
    {"id": "vllm", "name": "vLLM / SGLang Locale (:8001)", "base_url": "http://127.0.0.1:8001/v1", "sample_model": "Qwen/Qwen3-32B"},
    {"id": "custom", "name": "Endpoint Custom (OpenAI API)", "base_url": "", "sample_model": ""},
]


def _normalize_v1_url(url: str) -> str:
    clean = (url or "").strip().rstrip("/")
    if not clean:
        return ""
    if clean.endswith("/chat/completions"):
        clean = clean[: -len("/chat/completions")].rstrip("/")
    if not clean.endswith("/v1") and "/v1beta/openai" not in clean and "/api/v1" not in clean:
        clean = f"{clean}/v1"
    return clean


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        import psutil
        return psutil.pid_exists(pid)
    except Exception:
        return True


def _extract_flag_int(args_list: List[Any], flag_names: Tuple[str, ...]) -> Optional[int]:
    a = [str(x) for x in (args_list or [])]
    for flag in flag_names:
        if flag in a:
            idx = a.index(flag)
            if idx + 1 < len(a):
                try:
                    return int(a[idx + 1])
                except ValueError:
                    pass
    return None


def detect_strata_instances() -> List[Dict[str, Any]]:
    """Rileva automaticamente le istanze Strata attive e le configurazioni native locali su Windows."""
    home = Path.home()
    local_app_data = Path(os.environ.get("LOCALAPPDATA") or (home / "AppData" / "Local"))
    ready_dir = local_app_data / "Strata" / "runtime"
    procs_dir = local_app_data / "Strata" / "procs"
    instances_dir = home / ".strata" / "data" / "native-instances"

    vision_parent_pids = set()
    engine_cmds_by_parent: Dict[int, List[str]] = {}
    if procs_dir.is_dir():
        for pf in glob.glob(str(procs_dir / "*.json")):
            try:
                pdata = json.loads(Path(pf).read_text(encoding="utf-8", errors="ignore"))
                ppid = int(pdata.get("pid") or 0)
                if not _pid_alive(ppid):
                    continue
                role = str(pdata.get("role") or "").strip().lower()
                parent_pid = int((pdata.get("parent") or {}).get("pid") or 0)
                if role == "vision" and parent_pid > 0:
                    vision_parent_pids.add(parent_pid)
                elif role == "engine" and parent_pid > 0:
                    engine_cmds_by_parent[parent_pid] = [str(x) for x in (pdata.get("cmd") or [])]
            except Exception:
                pass

    native_by_port: Dict[int, Dict[str, Any]] = {}
    native_by_model: Dict[str, Dict[str, Any]] = {}
    if instances_dir.is_dir():
        # Ordine cronologico: il file più recente (chiave rigenerata da Strata)
        # vince su quelli più vecchi, altrimenti una chiave stantia causa 401.
        for jf in sorted(glob.glob(str(instances_dir / "*.json")), key=os.path.getmtime):
            try:
                data = json.loads(Path(jf).read_text(encoding="utf-8", errors="ignore"))
                port = int(data.get("port") or 0)
                mname = str(data.get("model_name") or "").strip()
                if port > 0:
                    native_by_port[port] = data
                if mname:
                    native_by_model[mname] = data
            except Exception:
                pass

    discovered: List[Dict[str, Any]] = []
    seen_urls = set()

    if ready_dir.is_dir():
        for rf in sorted(glob.glob(str(ready_dir / "*.ready.json")), key=os.path.getmtime, reverse=True):
            try:
                rdata = json.loads(Path(rf).read_text(encoding="utf-8", errors="ignore"))
                api_url = str(rdata.get("api_url") or "").strip().rstrip("/")
                port = int(rdata.get("bound_port") or 0)
                pid = int(rdata.get("pid") or 0)
                model_id = str(rdata.get("model_id") or "").strip()
                api_state = str(rdata.get("api_state") or "").strip()
                if not api_url and port > 0:
                    api_url = f"http://127.0.0.1:{port}"
                if not api_url or api_url in seen_urls:
                    continue
                alive = _pid_alive(pid) if pid else False
                if not alive:
                    continue
                seen_urls.add(api_url)
                cfg = native_by_port.get(port) or native_by_model.get(model_id) or {}
                eng_cmd = engine_cmds_by_parent.get(pid) or []
                cfg_args = [str(x) for x in (cfg.get("args") or [])]
                parsed_ctx = (
                    _extract_flag_int(eng_cmd, ("--max-context", "--max-ctx"))
                    or _extract_flag_int(cfg_args, ("--max-context", "--max-ctx"))
                    or (262144 if "--max-ctx" in cfg_args else 65536)
                )
                has_native_vision = (
                    (pid in vision_parent_pids)
                    or ("--vision" in eng_cmd)
                    or ("--vision" in cfg_args and bool(cfg.get("vision")))
                )
                discovered.append({
                    "api_url": api_url,
                    "v1_url": _normalize_v1_url(api_url),
                    "port": port,
                    "pid": pid,
                    "model_id": model_id or str(cfg.get("model_name") or "strata"),
                    "title": str(cfg.get("shape_title") or model_id or "Strata Local"),
                    "api_state": api_state or "ready",
                    "model_state": str(rdata.get("model_state") or "ready"),
                    "api_key": str(cfg.get("api_key") or "").strip(),
                    "max_ctx": parsed_ctx,
                    "supports_vision": bool(has_native_vision),
                    "alive": True,
                })
            except Exception:
                pass

    return discovered


def _build_api_headers(base_url: str, api_key: str) -> Dict[str, str]:
    headers: Dict[str, str] = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    if "openrouter.ai" in (base_url or "").lower():
        headers["HTTP-Referer"] = "https://omnilocal.ai"
        headers["X-Title"] = "OmniLocal AI"
    return headers


def _is_local_gguf_id(model_name: str) -> bool:
    """Riconosce ID o percorsi di modelli GGUF locali da non inoltrare a Strata/API."""
    low = (model_name or "").strip().lower()
    if not low:
        return False
    return (
        ".gguf" in low
        or "\\" in model_name
        or "models--" in low
        or "-gguf" in low
        or "-ud-q" in low
        or low.startswith("lfm2.5-")
    )


def resolve_active_llm_target(
    settings_dict: Dict[str, Any],
    llama_manager,
    requested_model: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Risolve il target OpenAI-compatibile attivo in base al provider configurato:
      - `local`: llama-server.exe su localhost
      - `strata`: istanza Strata locale (auto-rilevata o manuale)
      - `api`: fornitore API esterno/locale (OpenRouter, OpenAI, Groq, custom...)
    """
    provider = (settings_dict.get("llm_provider") or "local").strip().lower()
    if provider not in ("local", "strata", "api"):
        provider = "local"

    req_clean = (requested_model or "").strip()
    req_non_local = "" if _is_local_gguf_id(req_clean) else req_clean

    if provider == "strata":
        manual_url = (settings_dict.get("strata_url") or "").strip()
        manual_key = (settings_dict.get("strata_api_key") or "").strip()
        manual_model = (settings_dict.get("strata_model") or "").strip()
        instances = detect_strata_instances()
        inst = instances[0] if instances else None

        raw_url = manual_url or (inst["api_url"] if inst else "http://127.0.0.1:18500")
        v1_url = _normalize_v1_url(raw_url)
        api_key = manual_key or (inst["api_key"] if inst else "")
        discovered_models = set(inst.get("models") or []) if inst else set()
        valid_req = (
            req_non_local
            if (req_non_local and (req_non_local in discovered_models or not discovered_models))
            else ""
        )
        model_id = (
            valid_req
            if (valid_req and valid_req in discovered_models)
            else (manual_model or (inst["model_id"] if inst else "") or valid_req or "qwen4-35b-a3b-balanced")
        )
        return {
            "provider": "strata",
            "is_local_llama": False,
            "v1_url": v1_url,
            "headers": _build_api_headers(v1_url, api_key),
            "model_id": model_id,
            "label": f"Strata · {model_id}",
            "supports_vision": bool(inst and inst.get("supports_vision")),
            "configured": bool(v1_url and (inst or manual_url)),
            "online_hint": bool(inst and inst.get("alive")),
        }

    if provider == "api":
        raw_url = (settings_dict.get("api_base_url") or "https://openrouter.ai/api/v1").strip()
        v1_url = _normalize_v1_url(raw_url)
        api_key = (settings_dict.get("api_key") or "").strip()
        preset_name = (settings_dict.get("api_provider_preset") or "openrouter").strip()
        model_id = (
            req_non_local
            or (settings_dict.get("api_model") or "").strip()
            or "qwen/qwen3-32b"
        )
        return {
            "provider": "api",
            "is_local_llama": False,
            "v1_url": v1_url,
            "headers": _build_api_headers(v1_url, api_key),
            "model_id": model_id,
            "label": f"{preset_name.capitalize()} · {model_id}",
            "supports_vision": None,
            "configured": bool(v1_url and model_id),
            "online_hint": bool(v1_url and model_id and (api_key or "127.0.0.1" in v1_url or "localhost" in v1_url)),
        }

    # Default: motore locale llama.cpp
    base_url = _normalize_v1_url(llama_manager.server_url)
    return {
        "provider": "local",
        "is_local_llama": True,
        "v1_url": base_url,
        "headers": {"Content-Type": "application/json"},
        "model_id": (requested_model or settings_dict.get("default_chat_model") or "local-model").strip(),
        "label": "Locale GPU (llama.cpp)",
        "supports_vision": bool((llama_manager.current_model_info or {}).get("mmproj")) if llama_manager.check_health() else None,
        "configured": True,
        "online_hint": False,
    }


def _is_loopback_v1_url(url: str) -> bool:
    low = (url or "").strip().lower()
    return (
        low.startswith("http://127.0.0.1")
        or low.startswith("http://localhost")
        or low.startswith("http://[::1]")
    )


def is_local_v1_url(url: str) -> bool:
    """Public helper returning True only for loopback / local HTTP endpoints."""
    return _is_loopback_v1_url(url)


def enforce_local_only_target(
    llm_target: Dict[str, Any],
    settings_dict: Dict[str, Any],
    llama_manager,
    *,
    require_local_only: bool,
    requested_model: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Garantisce che i domini sensibili (`local_only=True`, es. /salute o /mail)
    non inviino mai dati personali verso API cloud esterne. Se il provider attivo
    e' esterno (es. OpenRouter/OpenAI), tenta fallback automatico su Strata attivo
    o llama.cpp locale; altrimenti segnala `blocked=True`.
    """
    if not require_local_only:
        return {"target": llm_target, "blocked": False, "notice": ""}
    if llm_target.get("is_local_llama") or llm_target.get("provider") == "strata":
        return {"target": llm_target, "blocked": False, "notice": ""}
    if _is_loopback_v1_url(str(llm_target.get("v1_url") or "")):
        return {"target": llm_target, "blocked": False, "notice": ""}

    # Tenta dirottamento sicuro verso Strata locale attivo
    instances = detect_strata_instances()
    if instances:
        strata_cfg = dict(settings_dict or {})
        strata_cfg["llm_provider"] = "strata"
        safe_target = resolve_active_llm_target(strata_cfg, llama_manager, requested_model=None)
        return {
            "target": safe_target,
            "blocked": False,
            "notice": f"🔒 Privacy Lock: profilo solo-locale dirottato su {safe_target['label']} (API cloud bloccata).",
        }

    # Oppure verso llama.cpp locale se gia' pronto su GPU
    if llama_manager.check_health():
        local_cfg = dict(settings_dict or {})
        local_cfg["llm_provider"] = "local"
        safe_target = resolve_active_llm_target(local_cfg, llama_manager, requested_model=requested_model)
        return {
            "target": safe_target,
            "blocked": False,
            "notice": "🔒 Privacy Lock: profilo solo-locale dirottato su Locale GPU (API cloud bloccata).",
        }

    return {
        "target": llm_target,
        "blocked": True,
        "notice": (
            f"🔒 Privacy Lock attivo: questo dominio richiede inferenza 100% locale e blocca "
            f"l'invio di dati verso {llm_target.get('v1_url') or 'API esterne'}. "
            "Attiva Strata oppure carica un modello GGUF locale."
        ),
    }


async def probe_provider_models(v1_url: str, api_key: str = "", timeout_s: float = 6.0) -> Dict[str, Any]:
    """Interroga `GET {v1_url}/models` per verificare connettività e leggere i modelli reali disponibili."""
    norm = _normalize_v1_url(v1_url)
    if not norm:
        return {"online": False, "error": "URL provider mancante", "models": []}
    headers = _build_api_headers(norm, api_key)
    try:
        async with httpx.AsyncClient(timeout=timeout_s) as client:
            resp = await client.get(f"{norm}/models", headers=headers)
            if resp.status_code != 200:
                return {"online": False, "error": f"HTTP {resp.status_code}: {resp.text[:220]}", "models": []}
            data = resp.json()
            raw_list = data.get("data") if isinstance(data, dict) else None
            if raw_list is None and isinstance(data, list):
                raw_list = data
            models: List[Dict[str, Any]] = []
            for item in (raw_list or [])[:500]:
                if isinstance(item, dict) and item.get("id"):
                    models.append({
                        "id": str(item["id"]),
                        "name": str(item.get("name") or item["id"]),
                        "context_length": item.get("context_length") or (item.get("meta") or {}).get("n_ctx") or 0,
                    })
            return {"online": True, "models": models, "error": None}
    except Exception as e:
        return {"online": False, "error": str(e), "models": []}


_LOCAL_ENGINE_CANDIDATES: List[Tuple[str, str, str, str, int, str]] = [
    ("ollama", "Ollama Locale", "ollama", "http://127.0.0.1:11434/v1", 11434, "Server Ollama locale (:11434)"),
    ("lmstudio", "LM Studio Locale", "lmstudio", "http://127.0.0.1:1234/v1", 1234, "Server LM Studio locale (:1234)"),
    ("magnitude", "Magnitude (:10100)", "magnitude", "http://127.0.0.1:10100/v1", 10100, "Motore locale GPU+RAM+SSD Magnitude (:10100)"),
    ("ninfer_v100", "ninfer-v100 / Server (:8080)", "ninfer_v100", "http://127.0.0.1:8080/v1", 8080, "Motore CUDA V100 (ninfer) o server OpenAI su :8080"),
    ("vllm", "vLLM / SGLang (:8001)", "vllm", "http://127.0.0.1:8001/v1", 8001, "Server OpenAI-compatibile su :8001"),
]


async def detect_local_llm_servers(own_port: int = 8000, active_llama_port: int = 0) -> List[Dict[str, Any]]:
    """Scopre motori LLM locali attivi (Strata, Ollama, LM Studio, ninfer-v100, vLLM) in parallelo."""
    engines: List[Dict[str, Any]] = []
    used_ports = {int(own_port or 0), int(active_llama_port or 0)}

    for idx, inst in enumerate(detect_strata_instances()):
        port = int(inst.get("port") or 0)
        if port:
            used_ports.add(port)
        model_id = str(inst.get("model") or "").strip()
        gpu_label = str(inst.get("gpu") or "").strip()
        engines.append({
            "id": f"strata_{idx}" if idx > 0 else "strata",
            "name": str(inst.get("name") or f"Strata (:{port})"),
            "provider_type": "strata",
            "preset_id": "strata",
            "base_url": str(inst.get("v1_url") or ""),
            "port": port,
            "online": True,
            "models": [model_id] if model_id else [],
            "note": f"Strata rilevato ({gpu_label})" if gpu_label else "Istanza Strata locale attiva",
        })

    async def _probe_candidate(cand: Tuple[str, str, str, str, int, str]) -> Optional[Dict[str, Any]]:
        eng_id, name, preset_id, base_url, port, note = cand
        if port in used_ports:
            return None
        res = await probe_provider_models(base_url, "", timeout_s=0.45)
        if not res.get("online"):
            return None
        model_ids = [str(m.get("id")) for m in (res.get("models") or []) if m.get("id")]
        return {
            "id": eng_id,
            "name": name,
            "provider_type": "api",
            "preset_id": preset_id,
            "base_url": base_url,
            "port": port,
            "online": True,
            "models": model_ids[:20],
            "note": note,
        }

    probed = await asyncio.gather(*[_probe_candidate(c) for c in _LOCAL_ENGINE_CANDIDATES], return_exceptions=True)
    for item in probed:
        if isinstance(item, dict):
            engines.append(item)
    return engines
