"""Router: stato server, impostazioni, provider LLM, config di sistema, rete, ricerca web e APK."""
import asyncio
import hashlib
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, Optional

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import database
import llm_providers
import licensing
import net_utils
import personas as personas_mod
import pro_bridge
from llama_manager import llama_manager
from config import load_config, save_config, scan_discovered_models
from database import get_settings, save_settings
from llama_bootstrap import get_llama_engine_status
from media_bootstrap import get_media_engine_status
from migrations import get_migration_status
from qwen_omni_engine import is_model_downloaded as is_omni_model_downloaded
from qwen_omni_engine import qwen_omni_manager
from search import (
    build_contextual_search_query,
    clean_search_query,
    search_web,
    should_search_web,
)
from server_core import (
    ALLOWED_CONFIG_KEYS,
    _sanitize_settings_for_client,
    get_configured_api_token,
    get_gpu_status,
)

router = APIRouter()

@router.get("/api/local-token")
def api_get_local_token(request: Request):
    """Spec Fase 2: al primo avvio la web UI servita dal server stesso recupera
    automaticamente il token API auto-generato. Rispond SOLO a chi si connette
    dal loopback (127.0.0.1/::1): i client LAN/Tailscale non possono vederlo."""
    host = (request.client.host if request.client else "") or ""
    if host not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(status_code=403, detail="Endpoint consentito solo dal loopback del server.")
    # Tutura anti-CSRF: un browser invia l'header Origin nelle fetch cross-origin;
    # le richieste same-origin della web UI locale non lo includono (o includono
    # la propria origine). Qualsiasi altra origine viene rifiutata.
    origin = request.headers.get("origin", "")
    if origin and not re.match(r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$", origin, re.IGNORECASE):
        raise HTTPException(status_code=403, detail="Origine non autorizzata per il token API.")
    token = get_configured_api_token()
    if not token:
        raise HTTPException(status_code=404, detail="Nessun token API configurato sul server.")
    return {"token": token}

@router.get("/api/system/gpu")
async def api_get_gpu_telemetry():
    return llama_manager.get_gpu_telemetry()


@router.get("/api/system/onboarding-check")
async def api_onboarding_check():
    """Fast hardware, storage, runtime, voice & security preflight for first-run setup."""
    import shutil

    gpu = await asyncio.to_thread(get_gpu_status)
    vram_total_mb = float(gpu.get("memory_total_mb") or 0)
    vram_used_mb = float(gpu.get("memory_used_mb") or 0)
    vram_total_gb = round(vram_total_mb / 1024.0, 1) if vram_total_mb > 0 else 0.0
    vram_free_gb = round(max(0.0, vram_total_mb - vram_used_mb) / 1024.0, 1) if vram_total_mb > 0 else 0.0
    gpu_name = str(gpu.get("name") or "").strip()
    gpu_detected = bool(gpu_name and vram_total_gb > 0)

    # Disk space around data directory
    disk_path = database.DB_PATH.parent
    disk_free_gb = 0.0
    disk_total_gb = 0.0
    try:
        usage = shutil.disk_usage(disk_path)
        disk_free_gb = round(usage.free / (1024 ** 3), 1)
        disk_total_gb = round(usage.total / (1024 ** 3), 1)
    except OSError:
        pass

    # Local LLM engine & GGUF models
    llama_status: Dict[str, Any] = {}
    try:
        llama_status = await asyncio.to_thread(get_llama_engine_status)
    except Exception:
        llama_status = {}
    llama_installed = bool(llama_status.get("installed") or llama_status.get("binary_path"))
    llama_healthy = False
    try:
        llama_healthy = bool(await asyncio.to_thread(llama_manager.check_health))
    except Exception:
        llama_healthy = False
    discovered_models = []
    try:
        discovered_models = await asyncio.to_thread(scan_discovered_models)
    except Exception:
        discovered_models = []

    # Voice / TTS local readiness (important when local_only is enabled)
    whisper_ready = False
    piper_ready = False
    qwen3_ready = False
    luxtts_ready = False
    try:
        import voice_engine
        v_list = voice_engine.list_available_voices(include_hidden=False) or []
        piper_ready = any(str(v.get("id") or "").startswith("piper:") for v in v_list)
        whisper_ready = bool(getattr(voice_engine, "is_stt_ready", lambda: True)())
    except Exception:
        pass
    try:
        from qwen3_tts_engine import qwen3_tts_manager
        q3 = qwen3_tts_manager.get_status() or {}
        qwen3_ready = bool(q3.get("installed") or q3.get("ready"))
    except Exception:
        pass
    try:
        from lux_tts_engine import luxtts_manager
        luxtts_ready = bool(luxtts_manager.is_installed())
    except Exception:
        pass

    # Media engine readiness
    media_status: Dict[str, Any] = {}
    try:
        media_status = await asyncio.to_thread(get_media_engine_status)
    except Exception:
        media_status = {}
    media_ready = bool(media_status.get("ready") or media_status.get("installed"))

    cfg = get_settings()
    token_configured = bool(get_configured_api_token())
    local_only_default = str(cfg.get("local_only") or "").strip().lower() in ("1", "true", "yes", "on")

    recommended_tier = (
        "high" if vram_total_gb >= 24 else "mid" if vram_total_gb >= 10 else "entry" if vram_total_gb >= 6 else "cpu"
    )

    checks = [
        {
            "id": "gpu",
            "status": "ok" if gpu_detected else "warn",
            "title_it": "GPU & VRAM",
            "title_en": "GPU & VRAM",
            "detail_it": f"{gpu_name} ({vram_total_gb:.1f} GB VRAM)" if gpu_detected else "Nessuna GPU CUDA rilevata — modalita' CPU o API remota",
            "detail_en": f"{gpu_name} ({vram_total_gb:.1f} GB VRAM)" if gpu_detected else "No CUDA GPU detected — CPU or remote API mode",
            "action_it": "Pronto per modelli locali" if gpu_detected else "Usa un modello 3B leggero o collega un provider API/Strata",
            "action_en": "Ready for local models" if gpu_detected else "Use a fast 3B model or connect an API/Strata provider",
        },
        {
            "id": "disk",
            "status": "ok" if disk_free_gb >= 12 else ("warn" if disk_free_gb >= 4 else "missing"),
            "title_it": "Spazio su disco",
            "title_en": "Free disk space",
            "detail_it": f"{disk_free_gb:.1f} GB liberi su {disk_total_gb:.1f} GB",
            "detail_en": f"{disk_free_gb:.1f} GB free of {disk_total_gb:.1f} GB",
            "action_it": "Sufficiente per modelli GGUF" if disk_free_gb >= 12 else "Libera almeno 12 GB per scaricare modelli 7B–14B",
            "action_en": "Enough space for GGUF models" if disk_free_gb >= 12 else "Free at least 12 GB before downloading 7B–14B models",
        },
        {
            "id": "llm",
            "status": "ok" if (llama_installed and len(discovered_models) > 0) else ("warn" if llama_installed else "missing"),
            "title_it": "Motore LLM locale",
            "title_en": "Local LLM engine",
            "detail_it": (
                f"llama-server pronto · {len(discovered_models)} modelli GGUF trovati"
                if llama_installed
                else "Motore llama-server non ancora installato"
            ),
            "detail_en": (
                f"llama-server ready · {len(discovered_models)} GGUF models found"
                if llama_installed
                else "llama-server runtime not installed yet"
            ),
            "action_it": (
                "Motore online" if llama_healthy else ("Apri Modelli per scaricare il primo GGUF" if not discovered_models else "Carica un modello dalla barra in alto")
            ),
            "action_en": (
                "Engine online" if llama_healthy else ("Open Models to download your first GGUF" if not discovered_models else "Load a model from the top bar")
            ),
        },
        {
            "id": "voice",
            "status": "ok" if (piper_ready or qwen3_ready or luxtts_ready) else "warn",
            "title_it": "Voce & TTS locale",
            "title_en": "Local Voice & TTS",
            "detail_it": (
                "TTS locale pronto (compatibile Privacy Lock)"
                if (piper_ready or qwen3_ready or luxtts_ready)
                else "Solo Edge TTS cloud rilevato — installa Piper/Qwen3 per Privacy Lock"
            ),
            "detail_en": (
                "Local TTS ready (Privacy Lock compatible)"
                if (piper_ready or qwen3_ready or luxtts_ready)
                else "Only cloud Edge TTS detected — install Piper/Qwen3 for Privacy Lock"
            ),
            "action_it": "Voce offline attiva" if (piper_ready or qwen3_ready or luxtts_ready) else "Gestisci voci in Impostazioni → Voce",
            "action_en": "Offline voice ready" if (piper_ready or qwen3_ready or luxtts_ready) else "Manage voices in Settings → Voice",
        },
        {
            "id": "security",
            "status": "ok" if token_configured else "warn",
            "title_it": "Token API & Accesso",
            "title_en": "API Token & Access",
            "detail_it": "Token API attivo" if token_configured else "Nessun token API configurato (accesso aperto in LAN)",
            "detail_en": "API token active" if token_configured else "No API token set (open LAN access)",
            "action_it": "Protetto" if token_configured else "Imposta un token prima di usare accesso remoto o LAN",
            "action_en": "Protected" if token_configured else "Configure an API token before enabling remote or LAN access",
        },
    ]

    return {
        "ok": True,
        "recommended_tier": recommended_tier,
        "gpu": {
            "name": gpu_name,
            "vram_total_gb": vram_total_gb,
            "vram_free_gb": vram_free_gb,
            "detected": gpu_detected,
        },
        "disk": {
            "free_gb": disk_free_gb,
            "total_gb": disk_total_gb,
            "sufficient_for_7b": disk_free_gb >= 8.0,
            "sufficient_for_30b": disk_free_gb >= 24.0,
        },
        "llama_engine": {
            "installed": llama_installed,
            "healthy": llama_healthy,
            "models_found": len(discovered_models),
        },
        "voice_engines": {
            "whisper_ready": whisper_ready,
            "piper_ready": piper_ready,
            "qwen3_ready": qwen3_ready,
            "luxtts_ready": luxtts_ready,
        },
        "media_engine": {
            "ready": media_ready,
        },
        "security": {
            "api_token_configured": token_configured,
            "local_only_default": local_only_default,
        },
        "checks": checks,
    }

class PersonaUpdateRequest(BaseModel):
    label: Optional[str] = Field(None, min_length=1, max_length=60)
    description: Optional[str] = Field(None, max_length=400)
    prompt: Optional[str] = Field(None, max_length=8000)
    local_only: Optional[bool] = None
    color: Optional[str] = Field(None, max_length=24)
    voice: Optional[str] = Field(None, max_length=120)
    avatar_url: Optional[str] = Field(None, max_length=350000)
    voice_style: Optional[Dict[str, Any]] = None
    auto_approve: Optional[bool] = None
    runtime: Optional[Dict[str, Any]] = None


class ImprovePromptRequest(BaseModel):
    persona_id: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=80)
    description: str = Field("", max_length=500)
    raw_prompt: str = Field("", max_length=6000)
    domain: str = "global"
    local_only: bool = False


class SettingsUpdateRequest(BaseModel):
    temperature: float = 0.7
    sampling_preset: str = "auto"
    top_p: str = "auto"
    min_p: str = "auto"
    top_k: str = "auto"
    repeat_penalty: str = "auto"
    presence_penalty: str = "auto"
    auxiliary_model: str = ""
    auxiliary_provider: str = ""
    sandbox_mode: str = "workspace-write"
    max_tokens: int = 4096
    context_window: int = 51200
    reasoning_effort: str = "medium" # "off", "low", "medium", "high"
    web_search: str = "off"          # "on", "off"
    agent_mode: str = "off"           # "on", "off"
    agent_access_level: str = "sandbox"     # "sandbox", "standard", "full"
    pc_control: str = "off"           # "on", "off" - controllo PC sempre disponibile
    memory_enabled: str = "on"       # "on", "off"
    memory_v2_live: str = "on"       # "on", "off" — Memoria v2 ibrida (FTS5 + E5 + supersede)
    mcp_lazy_tools: str = "auto"     # "auto", "on", "off" — Lazy schemas MCP (>6 tool)
    tts_voice: str = "edge:it-IT-IsabellaNeural"
    voice_language: str = "it"
    voice_engine: str = "pipeline"   # "pipeline" | "qwen_omni"
    omni_model: str = "Qwen/Qwen2.5-Omni-3B"
    omni_speaker: str = "edge:it-IT-IsabellaNeural"
    autoload_on_startup: str = "off" # "off" | "on"
    llm_provider: str = "local"      # "local" | "strata" | "api"
    api_provider_preset: str = "openrouter"
    api_base_url: str = "https://openrouter.ai/api/v1"
    api_key: Optional[str] = None
    api_model: str = ""
    strata_url: str = ""
    strata_api_key: Optional[str] = None
    strata_model: str = ""
    restriction_level: str = "uncensored" # "uncensored", "helpful", "coder"
    default_chat_model: Optional[str] = "Qwen3.8-27B-ABLITERATED-GGUF"
    default_image_model: Optional[str] = "unsloth/Qwen-Image-2.1"
    default_device_target: Optional[str] = "server"
    loop_supervisor_mode: str = "openrouter"
    loop_worker_provider: str = "auto"
    loop_max_corrections: int = 2
    smart_router: str = "off"   # Fase 5.1: "on" = instrada ogni richiesta al modello piu' adatto
    persona: str = "default"    # Fase 5.5: prompt di ruolo (vedi backend/personas.py)
    llama_flash_attn: str = "auto"
    llama_kv_cache: str = "auto"
    llama_ple_mtp: str = "auto"
    llama_extra_args: str = ""
    computer_advisor_enabled: str = "on"  # "on" | "off": consulente per autocorrezione computer-use
    computer_advisor_provider: str = "api"  # "api" | "strata" | "local"
    computer_agent_provider: str = "auto"   # "auto" | "local" | "strata" | "api"
    wake_briefing_enabled: str = "on"       # "on" | "off"
    wake_briefing_time: str = "07:30"       # HH:MM
    user_city: str = ""
    active_profile_preset: str = "balanced"

@router.get("/api/status")
async def get_status(request: Request):
    migration_status = get_migration_status()
    maintenance = database.get_maintenance_status()
    if maintenance["active"]:
        return {
            "status": "maintenance",
            "maintenance": maintenance,
            "migrations": migration_status,
            "unavailable_modules": migration_status["unavailable_modules"],
            "auth_required": bool(get_configured_api_token()),
        }
    gpu = await asyncio.to_thread(get_gpu_status)
    cfg = get_settings()
    target = llm_providers.resolve_active_llm_target(cfg, llama_manager)
    engine_online = False
    engine_loading = False
    engine_error = ""
    active_model = "Nessuno carico (GPU a riposo)"
    context_size = 0

    if target["is_local_llama"]:
        try:
            async with httpx.AsyncClient(timeout=1.5) as client:
                resp = await client.get(f"{llama_manager.server_url}/v1/models")
                if resp.status_code == 200:
                    data = resp.json()
                    engine_online = True
                    models = data.get("data", [])
                    if models:
                        active_model = models[0].get("id", "LLM")
                        context_size = models[0].get("meta", {}).get("n_ctx", 0)
        except Exception:
            pass
        if not engine_online and llama_manager.status == "loading" and (llama_manager.proc is None or llama_manager.proc.poll() is None):
            engine_loading = True
            active_model = llama_manager.status_message or "Caricamento modello in corso..."
    elif target["provider"] == "strata":
        instances = llm_providers.detect_strata_instances()
        if instances or target["configured"]:
            probe = await llm_providers.probe_provider_models(
                target["v1_url"],
                target["headers"].get("Authorization", "").replace("Bearer ", ""),
                timeout_s=1.8,
            )
            engine_online = bool(probe.get("online"))
            if engine_online:
                m_list = probe.get("models") or []
                chosen_id = target["model_id"] or (m_list[0]["id"] if m_list else "strata")
                active_model = f"Strata · {chosen_id}"
                context_size = (m_list[0].get("context_length") if m_list else 0) or 262144
            else:
                engine_error = str(probe.get("error") or "").strip()
                if "401" in engine_error or "403" in engine_error or "api key" in engine_error.lower():
                    active_model = f"API key non valida ({target['v1_url']})"
                else:
                    active_model = f"Server API offline ({target['v1_url']})"
    else:
        engine_online = bool(target.get("online_hint"))
        active_model = target["label"] if target["configured"] else "API non configurata"
        if not engine_online:
            engine_error = "API Key cloud mancante — inseriscila in Impostazioni → API e Provider → API Cloud"
        context_size = int(cfg.get("context_window", 51200) or 51200)

    strata_summary = [
        {k: v for k, v in inst.items() if k != "api_key"}
        for inst in llm_providers.detect_strata_instances()
    ]

    adaptive_summary: Dict[str, Any] = {
        "archetype": str(cfg.get("active_profile_preset") or "balanced"),
        "local_only": False,
        "wake_briefing_due": False,
    }
    try:
        from features.profile import service as profile_service
        from features.briefing import service as briefing_service

        status_owner = "default"
        _tm = pro_bridge.optional_import("teams_manager")
        if _tm is not None:
            tok = request.headers.get("X-Omniko-Session", "").strip()
            if tok:
                uid, err = _tm.resolve_request_user(tok)
                if not err and uid:
                    status_owner = uid
        prof = profile_service.get_adaptive_profile(status_owner)["profile"]
        adaptive_summary = {
            "archetype": str(prof.get("archetype") or "balanced"),
            "local_only": bool(prof.get("local_only")),
            "wake_briefing_due": briefing_service.is_wake_briefing_due(status_owner),
        }
    except Exception:
        pass

    return {
        "status": "online",
        "engine_online": engine_online,
        "engine_loading": engine_loading,
        "engine_error": engine_error,
        "active_model": active_model,
        "context_size": context_size,
        "llm_provider": target["provider"],
        "provider_label": target["label"],
        "supports_vision": target.get("supports_vision"),
        "autoload_on_startup": cfg.get("autoload_on_startup", "off"),
        "strata_instances": strata_summary,
        "gpu": gpu,
        "server_host": "0.0.0.0",
        "tailscale_ip": net_utils.detect_tailscale_ip(),
        "tailscale_dns": net_utils.detect_tailscale_dns(),
        "https_configured": bool(net_utils.get_https_cert_paths()),
        "lan_ip": net_utils.detect_lan_ip(),
        "auth_required": bool(get_configured_api_token()),
        "personas": personas_mod.list_personas(),
        "licensing": licensing.get_licensing_status(),
        "pro": pro_bridge.get_pro_capabilities(),
        "llama_engine": get_llama_engine_status(),
        "media_engine": get_media_engine_status(),
        "migrations": migration_status,
        "unavailable_modules": migration_status["unavailable_modules"],
        "maintenance": maintenance,
        "adaptive_profile": adaptive_summary,
    }


@router.get("/api/personas")
def api_get_personas():
    return {"personas": personas_mod.list_personas(), "licensing": licensing.get_licensing_status()}


@router.get("/api/system/check-cli")
def api_check_cli_binary(preset: str = "codex", custom_cmd: str = ""):
    """Verifica in sola lettura (shutil.which) se il binario CLI scelto è installato nel PATH."""
    import shlex
    import shutil

    preset_map = {
        "agy": ("agy", "Installa Antigravity CLI (`agy`) e accedi una volta da terminale con `agy`."),
        "codex": ("codex", "Installa OpenAI Codex CLI (`npm i -g @openai/codex`) ed esegui `codex login`."),
        "claude": ("claude", "Installa Claude Code CLI (`npm i -g @anthropic-ai/claude-code`) ed esegui `claude`."),
        "gemini": ("gemini", "Installa Gemini CLI (`npm i -g @google/gemini-cli`) ed esegui `gemini`."),
        "aider": ("aider", "Installa Aider (`pip install aider-chat`) e imposta la chiave API nel terminale."),
        "noca": ("noca", "Installa NVIDIA NOCA (Apache 2.0, github.com/NVIDIA/NOCA) con OpenShell + Docker su Linux/WSL2."),
    }
    p = (preset or "codex").strip().lower()
    if p == "custom":
        raw = (custom_cmd or "").strip()
        if not raw:
            return {"installed": False, "binary": "", "path": None, "hint": "Inserisci un comando CLI (es. `agy -p {prompt}`)."}
        try:
            binary = shlex.split(raw)[0]
        except Exception:
            binary = raw.split()[0]
        hint = f"Assicurati che `{binary}` sia installato e presente nel PATH di sistema."
    else:
        binary, hint = preset_map.get(p, (p, f"Installa `{p}` nel PATH di sistema."))
    found_path = shutil.which(binary)
    return {
        "installed": bool(found_path),
        "binary": binary,
        "path": found_path,
        "hint": "" if found_path else hint,
    }


@router.put("/api/personas/{persona_id}")
def api_update_persona(persona_id: str, req: PersonaUpdateRequest):
    pid = (persona_id or "").strip().lower()
    if pid not in personas_mod.PERSONAS:
        raise HTTPException(status_code=404, detail="Profilo agente non trovato.")
    color = req.color.strip().lower() if req.color is not None else None
    if color is not None and color not in personas_mod.VALID_COLORS:
        raise HTTPException(status_code=400, detail="Colore non valido.")
    voice_clean = req.voice.strip() if req.voice is not None else None
    if voice_clean:
        import voice_engine
        if not voice_engine.is_known_voice_id(voice_clean):
            raise HTTPException(status_code=400, detail=f"Voce sconosciuta: {voice_clean}")
    avatar_clean = req.avatar_url.strip() if req.avatar_url is not None else None
    if avatar_clean and not (avatar_clean.startswith("data:image/") or avatar_clean.startswith("/") or avatar_clean.startswith("http://") or avatar_clean.startswith("https://")):
        raise HTTPException(status_code=400, detail="Avatar non valido (usa immagine data:image o URL).")
    vstyle_json: Optional[str] = None
    if req.voice_style is not None:
        import json as _json
        import voice_engine
        vstyle_json = _json.dumps(voice_engine.normalize_voice_style(req.voice_style), ensure_ascii=False)
    runtime_json: Optional[str] = None
    if req.runtime is not None:
        import json as _json
        runtime_json = _json.dumps(personas_mod.normalize_runtime_config(req.runtime), ensure_ascii=False)
    database.upsert_persona_override(
        pid,
        label=req.label.strip() if req.label is not None else None,
        description=req.description.strip() if req.description is not None else None,
        prompt=req.prompt.strip() if req.prompt is not None else None,
        local_only=req.local_only,
        color=color,
        voice=voice_clean,
        avatar_url=avatar_clean,
        voice_style=vstyle_json,
        auto_approve=req.auto_approve,
        runtime_config=runtime_json,
    )
    return {
        "persona": personas_mod.get_persona_profile(pid),
        "personas": personas_mod.list_personas(),
    }


@router.delete("/api/personas/{persona_id}")
def api_reset_persona(persona_id: str):
    pid = (persona_id or "").strip().lower()
    if pid not in personas_mod.PERSONAS:
        raise HTTPException(status_code=404, detail="Profilo agente non trovato.")
    database.delete_persona_override(pid)
    return {
        "persona": personas_mod.get_persona_profile(pid),
        "personas": personas_mod.list_personas(),
    }


@router.get("/api/personas/{persona_id}/memories")
def api_get_persona_memories(persona_id: str, limit: int = 80):
    pid = (persona_id or "").strip().lower()
    if pid not in personas_mod.PERSONAS:
        raise HTTPException(status_code=404, detail="Profilo agente non trovato.")
    profile = personas_mod.get_persona_profile(pid)
    dom = str(profile.get("domain") or "global")
    safe_limit = max(1, min(int(limit), 200))
    items = []
    try:
        memory_v2 = pro_bridge.optional_import("memory_v2")
        if memory_v2 is not None:
            with database.get_connection() as conn:
                memory_v2.ensure_memory_v2_schema(conn)
                rows = conn.execute(
                    """
                    SELECT public_id, domain, category, content, importance, confidence, status, updated_at
                    FROM memory_items
                    WHERE status IN ('active', 'candidate') AND domain = ?
                    ORDER BY updated_at DESC
                    LIMIT ?
                    """,
                    (dom, safe_limit),
                ).fetchall()
                items = [
                    {
                        "id": str(r["public_id"]),
                        "domain": str(r["domain"]),
                        "category": str(r["category"]),
                        "content": str(r["content"]),
                        "importance": int(r["importance"] or 3),
                        "confidence": float(r["confidence"] or 0.8),
                        "status": str(r["status"]),
                        "updated_at": str(r["updated_at"]),
                    }
                    for r in rows
                ]
    except Exception:
        items = []
    if not items and dom in ("global", "profile"):
        items = [
            {
                "id": str(m["id"]),
                "domain": dom,
                "category": str(m.get("category") or "fact"),
                "content": str(m.get("content") or ""),
                "importance": int(m.get("importance") or 3),
                "confidence": 0.85,
                "status": "active",
                "updated_at": str(m.get("updated_at") or ""),
            }
            for m in database.list_memories(limit=safe_limit)
        ]
    return {"persona_id": pid, "domain": dom, "memories": items}


@router.delete("/api/personas/{persona_id}/memories/{memory_id}")
def api_delete_persona_memory(persona_id: str, memory_id: str):
    pid = (persona_id or "").strip().lower()
    if pid not in personas_mod.PERSONAS:
        raise HTTPException(status_code=404, detail="Profilo agente non trovato.")
    deleted = False
    try:
        memory_v2 = pro_bridge.optional_import("memory_v2")
        if memory_v2 is not None:
            with database.get_connection() as conn:
                memory_v2.ensure_memory_v2_schema(conn)
                deleted = memory_v2.delete_memory_v2(conn, memory_id, hard=True, actor="user")
                conn.commit()
    except Exception:
        deleted = False
    v1_deleted = False
    try:
        v1_deleted = database.delete_memory(memory_id)
    except Exception:
        v1_deleted = False
    return {"deleted": bool(deleted or v1_deleted), "id": memory_id}


@router.post("/api/personas/improve-prompt")
async def api_improve_persona_prompt(req: ImprovePromptRequest):
    """Migliora un prompt di agente usando il modello LLM attivo (o fallback strutturato)."""
    cfg = get_settings()
    raw_target = llm_providers.resolve_active_llm_target(cfg, llama_manager)
    privacy = llm_providers.enforce_local_only_target(
        raw_target,
        cfg,
        llama_manager,
        require_local_only=bool(req.local_only),
    )
    target = privacy["target"]
    base_fallback = personas_mod.fallback_improve_prompt(
        name=req.name,
        description=req.description,
        raw_prompt=req.raw_prompt,
        domain=req.domain,
        local_only=req.local_only,
    )
    if privacy["blocked"] or not target.get("configured"):
        return {
            "improved_prompt": base_fallback,
            "source": "template",
            "notice": privacy.get("notice") or "Modello LLM offline: usato schema strutturato.",
        }

    if target["is_local_llama"] and not llama_manager.check_health():
        return {
            "improved_prompt": base_fallback,
            "source": "template",
            "notice": "Motore locale non avviato: usato schema strutturato.",
        }

    meta_system = (
        "Sei un esperto prompt engineer per agenti AI operativi locali. "
        "Trasforma la richiesta semplice dell'utente in un prompt breve, chiaro e subito eseguibile nella stessa lingua dell'utente.\n"
        "Regole:\n"
        "- Mantieni intatto l'obiettivo pratico dell'utente senza burocrazia inutile (massimo 10-15 righe).\n"
        "- Istruisci l'agente a usare proattivamente i propri tool per trovare e leggere i dati reali sul PC/progetti prima di rispondere, senza bloccare il report chiedendo elenchi o prerequisiti che puo' scoprire da solo.\n"
        "- Chiedi un output concreto e ben formattato (riepilogo breve, tabella numeri reali se pertinente, eventuali note critiche) senza inventare cifre.\n"
        "- Restituisci SOLO il testo del prompt migliorato, senza preamboli o virgolette."
    )
    user_brief = (
        f"Nome agente: {req.name}\n"
        f"Dominio: {req.domain} | Privacy solo locale: {'SI' if req.local_only else 'NO'}\n"
        f"Descrizione breve: {req.description or '(non specificata)'}\n"
        f"Bozza / istruzioni utente:\n{req.raw_prompt or '(vuoto — genera un ottimo prompt iniziale dal ruolo e dalla descrizione)'}"
    )
    try:
        payload: Dict[str, Any] = {
            "model": target["model_id"],
            "messages": [
                {"role": "system", "content": meta_system},
                {"role": "user", "content": user_brief},
            ],
            "temperature": 0.4,
            "max_tokens": 900,
        }
        if target["is_local_llama"] or target["provider"] == "strata":
            payload["chat_template_kwargs"] = {"preserve_thinking": False}
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(
                f"{target['v1_url']}/chat/completions",
                json=payload,
                headers=target.get("headers") or {},
            )
        if resp.status_code == 200:
            raw_out = str(resp.json()["choices"][0]["message"].get("content") or "")
            cleaned = re.sub(r"<think>.*?</think>", "", raw_out, flags=re.DOTALL).strip()
            if len(cleaned) >= 20:
                return {"improved_prompt": cleaned, "source": "llm", "model": target["model_id"]}
    except Exception:
        pass
    return {"improved_prompt": base_fallback, "source": "template"}


@router.get("/api/licensing/status")
def api_get_licensing_status():
    return licensing.get_licensing_status()


class LicenseActivateRequest(BaseModel):
    key: str = Field(..., min_length=10, max_length=2048)


@router.post("/api/licensing/activate")
def api_activate_license(req: LicenseActivateRequest):
    """Validates and persists an offline Ed25519 Pro license key (`OMNI1.<payload>.<sig>`)."""
    import json as _json
    token = (req.key or "").strip()
    verified = licensing.verify_offline_license_key(token)
    if not verified.get("valid"):
        raise HTTPException(
            status_code=400,
            detail=verified.get("reason") or "Invalid license key.",
        )
    licensing.LICENSE_FILE.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "key": token,
        "holder": verified.get("holder") or "",
        "tier": verified.get("tier") or "pro",
        "features": verified.get("features") or [],
        "activated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    licensing.LICENSE_FILE.write_text(_json.dumps(record, indent=2), encoding="utf-8")
    return {"success": True, "verified": verified, "status": licensing.get_licensing_status()}


@router.delete("/api/licensing/key")
def api_remove_license():
    """Removes the stored offline license key from disk."""
    try:
        if licensing.LICENSE_FILE.is_file():
            licensing.LICENSE_FILE.unlink()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return {"success": True, "status": licensing.get_licensing_status()}

@router.get("/api/settings")
def api_get_settings():
    return _sanitize_settings_for_client(get_settings())


@router.post("/api/settings")
async def api_save_settings(req: SettingsUpdateRequest):
    prev = get_settings()
    prev_ctx = int(prev.get("context_window", 51200) or 51200)
    payload = req.dict()
    if payload.get("api_key") in (None, "__KEEP__"):
        payload["api_key"] = prev.get("api_key", "")
    if payload.get("strata_api_key") in (None, "__KEEP__"):
        payload["strata_api_key"] = prev.get("strata_api_key", "")
    save_settings(payload)
    new_ctx = int(req.context_window or 51200)
    llama_flags_changed = any(
        str(prev.get(k, d) or d).strip() != str(payload.get(k, d) or d).strip()
        for k, d in (
            ("llama_flash_attn", "auto"),
            ("llama_kv_cache", "auto"),
            ("llama_ple_mtp", "auto"),
            ("llama_extra_args", ""),
        )
    )
    ctx_changed = (
        llama_manager.current_model_info
        and abs(int(llama_manager.current_model_info.get("ctx_size") or 0) - new_ctx) > 256
    )
    if (
        (req.llm_provider or "local") == "local"
        and llama_manager.current_model_info
        and (ctx_changed or llama_flags_changed)
    ):
        cur_path = llama_manager.current_model_info.get("path")
        cur_mmproj = llama_manager.current_model_info.get("mmproj")
        if cur_path and os.path.isfile(cur_path):
            asyncio.create_task(
                asyncio.to_thread(
                    llama_manager.start_model,
                    cur_path,
                    cur_mmproj,
                    new_ctx,
                    99,
                )
            )
    return {"success": True, "settings": _sanitize_settings_for_client(get_settings())}


class ProviderTestRequest(BaseModel):
    provider: str = "api"
    base_url: Optional[str] = None
    api_key: Optional[str] = None


class ProviderSelectRequest(BaseModel):
    llm_provider: str
    model_id: Optional[str] = None
    api_provider_preset: Optional[str] = None
    api_base_url: Optional[str] = None
    api_key: Optional[str] = None
    strata_url: Optional[str] = None
    strata_api_key: Optional[str] = None
    unload_gpu: bool = False


def _active_llama_port() -> int:
    proc = getattr(llama_manager, "proc", None)
    if proc is not None and proc.poll() is None:
        return int(getattr(llama_manager, "port", 0) or 0)
    return 0


@router.get("/api/providers/status")
async def api_providers_status():
    cfg = get_settings()
    strata_raw = llm_providers.detect_strata_instances()
    strata_safe = [{k: v for k, v in inst.items() if k != "api_key"} for inst in strata_raw]
    local_engines = await llm_providers.detect_local_llm_servers(active_llama_port=_active_llama_port())
    target = llm_providers.resolve_active_llm_target(cfg, llama_manager)
    return {
        "presets": llm_providers.API_PROVIDER_PRESETS,
        "strata_instances": strata_safe,
        "local_engines": local_engines,
        "active_provider": target["provider"],
        "active_label": target["label"],
        "autoload_on_startup": cfg.get("autoload_on_startup", "off"),
        "settings": _sanitize_settings_for_client(cfg),
    }


@router.get("/api/providers/discover")
async def api_providers_discover():
    engines = await llm_providers.detect_local_llm_servers(active_llama_port=_active_llama_port())
    return {"local_engines": engines}


@router.post("/api/providers/test")
async def api_providers_test(req: ProviderTestRequest):
    cfg = get_settings()
    prov = (req.provider or "api").strip().lower()
    if prov == "strata":
        instances = llm_providers.detect_strata_instances()
        inst = instances[0] if instances else None
        url = (req.base_url or cfg.get("strata_url") or (inst["v1_url"] if inst else "http://127.0.0.1:18500/v1")).strip()
        key = (req.api_key if req.api_key not in (None, "", "__KEEP__") else (cfg.get("strata_api_key") or (inst["api_key"] if inst else ""))).strip()
    else:
        url = (req.base_url or cfg.get("api_base_url") or "https://openrouter.ai/api/v1").strip()
        key = (req.api_key if req.api_key not in (None, "", "__KEEP__") else (cfg.get("api_key") or "")).strip()
    return await llm_providers.probe_provider_models(url, key, timeout_s=8.0)


@router.post("/api/providers/select")
async def api_providers_select(req: ProviderSelectRequest):
    prov = (req.llm_provider or "local").strip().lower()
    if prov not in ("local", "strata", "api"):
        raise HTTPException(status_code=400, detail="Provider non valido")

    updates: Dict[str, Any] = {"llm_provider": prov}
    if prov == "api":
        if req.api_provider_preset is not None:
            updates["api_provider_preset"] = req.api_provider_preset
        if req.api_base_url is not None:
            updates["api_base_url"] = req.api_base_url
        if req.api_key is not None and req.api_key != "__KEEP__":
            updates["api_key"] = req.api_key
        if req.model_id:
            updates["api_model"] = req.model_id
    elif prov == "strata":
        if req.strata_url is not None:
            updates["strata_url"] = req.strata_url
        if req.strata_api_key is not None and req.strata_api_key != "__KEEP__":
            updates["strata_api_key"] = req.strata_api_key
        if req.model_id:
            updates["strata_model"] = req.model_id
    elif req.model_id:
        updates["default_chat_model"] = req.model_id

    save_settings(updates)
    if req.unload_gpu or prov in ("strata", "api"):
        llama_manager.stop_model()
        qwen_omni_manager.unload_if_active()
        try:
            from qwen3_tts_engine import qwen3_tts_manager
            qwen3_tts_manager.unload()
        except Exception:
            pass

    target = llm_providers.resolve_active_llm_target(get_settings(), llama_manager)
    return {
        "success": True,
        "active_provider": target["provider"],
        "active_label": target["label"],
        "settings": _sanitize_settings_for_client(get_settings()),
    }

@router.get("/api/system/config")
def api_get_system_config():
    """Restituisce la configurazione di sistema e i percorsi modelli (redigendo eventuali secret)."""
    cfg = dict(load_config())
    if "api_token" in cfg and cfg["api_token"]:
        cfg["api_token"] = "***"
    return cfg

@router.post("/api/system/config")
def api_save_system_config(req: Dict[str, Any]):
    """Aggiorna esclusivamente le impostazioni sicure (cartelle modelli, device, search)."""
    cur = load_config()
    filtered = {k: v for k, v in req.items() if k in ALLOWED_CONFIG_KEYS}
    if not filtered:
        raise HTTPException(status_code=400, detail="Nessun campo modificabile valido specificato.")
    cur.update(filtered)
    save_config(cur)
    safe_cfg = dict(cur)
    if safe_cfg.get("api_token"):
        safe_cfg["api_token"] = "***"
    return {"success": True, "config": safe_cfg}

@router.get("/api/system/models-scan")
def api_scan_system_models():
    """Scansiona tutti i percorsi e restituisce i modelli trovati sul computer."""
    return scan_discovered_models()

@router.get("/api/search")
def api_search_web(q: str):
    """Esegue una ricerca web in tempo reale e restituisce i risultati formattati."""
    snippets = search_web(q, max_results=5)
    return {"query": q, "results": snippets}

# --- SEZIONE PROGETTI & WORKSPACE MULTI-DISPOSITIVO ---

@router.get("/api/system/network")
def api_get_system_network():
    """Restituisce le coordinate di rete per connettere altri dispositivi (LAN / Tailscale)."""
    return net_utils.get_network_device_status()


@router.get("/api/system/tunnel/status")
def api_get_tunnel_status():
    """Stato del tunnel HTTPS Cloudflare Quick Tunnel (zero VPN)."""
    import tunnel_manager

    return tunnel_manager.get_status()


@router.post("/api/system/tunnel/start")
def api_start_tunnel(payload: Optional[Dict[str, Any]] = None):
    """Avvia un Cloudflare Quick Tunnel HTTPS verso il server locale."""
    import tunnel_manager

    body = payload or {}
    port = int(body.get("port") or 8000)
    status = tunnel_manager.get_status()
    if not status["token_configured"] and not bool(body.get("allow_without_token")):
        raise HTTPException(
            status_code=400,
            detail="Configura prima un Token API (OMNILOCAL_API_TOKEN o config.json) prima di esporre il server su HTTPS pubblico.",
        )
    return tunnel_manager.start_tunnel(port=port)


@router.post("/api/system/tunnel/stop")
def api_stop_tunnel():
    """Arresta il Cloudflare Quick Tunnel attivo."""
    import tunnel_manager

    return tunnel_manager.stop_tunnel()


# --- OMNIKO RELAY (PRO FIXED-URL HTTPS REVERSE TUNNEL) ---

@router.get("/api/system/relay/status")
def api_relay_status():
    """Stato di Omniko Relay (URL fisso Pro senza VPN/Tailscale)."""
    relay_mod = pro_bridge.optional_import("relay_client")
    if relay_mod is None:
        return {
            "available": False,
            "running": False,
            "connected": False,
            "url": "",
            "token_configured": bool(get_configured_api_token()),
            "local_only_blocked": str((get_settings() or {}).get("local_only") or "").strip().lower() in ("1", "true", "yes", "on"),
            "error": "Omniko Relay (fixed HTTPS URL) requires Omniko Pro.",
        }
    return relay_mod.get_relay_status()


@router.post("/api/system/relay/start")
def api_relay_start(body: Optional[Dict[str, Any]] = None):
    """Avvia Omniko Relay Pro verso il proprio URL HTTPS fisso."""
    relay_mod = pro_bridge.optional_import("relay_client")
    if relay_mod is None:
        raise HTTPException(status_code=402, detail="Omniko Relay richiede Omniko Pro.")
    port = 8000
    relay_domain = None
    if isinstance(body, dict):
        if "port" in body:
            try:
                port = int(body["port"])
            except Exception:
                port = 8000
        if body.get("relay_domain"):
            relay_domain = str(body["relay_domain"]).strip()
    try:
        return relay_mod.start_relay(port=port, relay_domain=relay_domain)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/system/relay/stop")
def api_relay_stop():
    """Disconnette Omniko Relay Pro."""
    relay_mod = pro_bridge.optional_import("relay_client")
    if relay_mod is None:
        raise HTTPException(status_code=402, detail="Omniko Relay richiede Omniko Pro.")
    return relay_mod.stop_relay()


@router.post("/api/system/relay/revoke")
def api_relay_revoke(body: Optional[Dict[str, Any]] = None):
    """Revoca e ruota immediatamente URL fisso e segreto di Omniko Relay."""
    relay_mod = pro_bridge.optional_import("relay_client")
    if relay_mod is None:
        raise HTTPException(status_code=402, detail="Omniko Relay richiede Omniko Pro.")
    notify_remote = True
    if isinstance(body, dict) and "notify_remote" in body:
        notify_remote = bool(body["notify_remote"])
    return relay_mod.revoke_and_rotate_relay(notify_remote=notify_remote)

# --- SEZIONE COMMUNITY MESH RELAY, WORKER ISOLATO & COMPUTE POINTS (PHASE 6 STEP 1) ---

def _resolve_apk_file_path() -> Path:
    backend_dir = Path(__file__).parent.parent
    repo_root = backend_dir.parent
    primary = [p for p in (repo_root / "omnilocal-ai.apk", backend_dir / "omnilocal-ai.apk") if p.is_file()]
    if primary:
        return max(primary, key=lambda p: p.stat().st_mtime)
    legacy = [p for p in (repo_root / "unsloth-phone.apk", backend_dir / "unsloth-phone.apk") if p.is_file()]
    if legacy:
        return max(legacy, key=lambda p: p.stat().st_mtime)
    return repo_root / "omnilocal-ai.apk"


APK_FILE_PATH = _resolve_apk_file_path()

@router.get("/api/download-apk")
@router.get("/omnilocal-ai.apk")
def api_download_apk():
    apk_path = _resolve_apk_file_path()
    if apk_path.is_file():
        from version import PRODUCT_VERSION
        return FileResponse(
            str(apk_path),
            filename=f"omnilocal-ai-v{PRODUCT_VERSION}.apk",
            media_type="application/vnd.android.package-archive",
            headers={
                "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
                "Pragma": "no-cache",
                "Expires": "0",
            },
        )
    raise HTTPException(status_code=404, detail="File APK non trovato.")

@router.get("/api/version")
def api_version():
    """Metadati del pacchetto APK e hash della build frontend servita (`ui_hash`):
    permette sia all'APK sia all'app desktop (.exe) di rilevare e applicare
    automaticamente una nuova build UI appena viene compilata."""
    apk_path = _resolve_apk_file_path()
    ui_index = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist" / "index.html"
    ui_hash = ""
    if ui_index.is_file():
        try:
            ui_hash = hashlib.sha1(ui_index.read_bytes()).hexdigest()[:12]
        except Exception:
            ui_hash = str(int(os.path.getmtime(ui_index)))
    if not apk_path.is_file():
        return {"apk_mtime": 0, "apk_size": 0, "ui_hash": ui_hash, "server_time": int(time.time())}
    return {
        "apk_mtime": int(os.path.getmtime(apk_path)),
        "apk_size": os.path.getsize(apk_path),
        "ui_hash": ui_hash,
        "server_time": int(time.time()),
    }

# Monta la cartella frontend se compilata
