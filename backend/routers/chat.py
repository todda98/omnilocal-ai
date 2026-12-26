"""Router: conversazioni, stream chat (LLM locale/API/Strata) e memorie persistenti."""
import asyncio
import base64
import json
import logging
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

import database
import llm_providers
import pc_agent
import personas as personas_mod
import pro_bridge
import smart_router
import voice_engine

# Moduli Pro opzionali (caricati automaticamente quando `omnilocal_pro/` e' presente)
memory_manager = pro_bridge.optional_import("memory_manager")
pc_noca_layer = pro_bridge.optional_import("pc_noca_layer")
projects_manager = pro_bridge.optional_import("projects_manager")
rag = pro_bridge.optional_import("rag")
supervisor_loop = pro_bridge.optional_import("supervisor_loop")


def _scrub_env_fallback() -> Dict[str, str]:
    if pc_noca_layer is not None:
        return pc_noca_layer.scrub_subprocess_env()
    return {
        k: v
        for k, v in os.environ.items()
        if not any(s in k.upper() for s in ("API_KEY", "SECRET", "TOKEN", "PASSWORD", "CREDENTIAL"))
    }
from config import scan_discovered_models
from database import (
    add_message,
    add_or_update_memory,
    clear_memories,
    create_conversation,
    delete_conversation,
    delete_messages_from,
    delete_memory,
    get_conversation,
    get_messages,
    get_settings,
    list_conversations,
    list_memories,
    list_recent_conversation_summaries,
    touch_conversation,
    update_conversation_project,
    update_conversation_title,
)
from llama_manager import llama_manager
from search import (
    build_contextual_search_query,
    clean_search_query,
    is_meta_followup_or_web_challenge,
    search_web,
    should_search_web,
)
from server_core import _save_data_url_upload, ensure_llama_server, get_gpu_status
from services.chat_helpers import (
    compact_conversation_history,
    filter_workspace_history,
    finalize_turn_output,
    format_sse,
    parse_upstream_sse_line,
    resolve_reasoning_config,
    serialize_history_messages,
)
from worker_security import is_worker_role

logger = logging.getLogger("omnilocal")
router = APIRouter()

class CreateConvRequest(BaseModel):
    title: Optional[str] = "Nuova Chat"
    model: Optional[str] = "Qwen3.8-27B-ABLITERATED-GGUF"

class UpdateConvRequest(BaseModel):
    title: str

class ChatAttachment(BaseModel):
    name: str
    kind: str = "file"  # "image" | "text" | "binary"
    mime: Optional[str] = None
    text_content: Optional[str] = None
    data_url: Optional[str] = None


class ChatMessageRequest(BaseModel):
    message: str
    model: Optional[str] = None
    system_prompt: Optional[str] = None
    web_search: Optional[bool] = None
    agent_mode: Optional[bool] = None
    agent_access_level: Optional[str] = None
    pc_control: Optional[bool] = None
    reasoning_effort: Optional[str] = None
    voice_mode: bool = False
    language: Optional[str] = None
    persona: Optional[str] = None
    owner_id: Optional[str] = None
    context_snapshot: Optional[str] = None
    attachments: List[ChatAttachment] = Field(default_factory=list)

@router.get("/api/conversations")
def api_get_conversations():
    return list_conversations()


class MemoryCreateRequest(BaseModel):
    content: str
    category: str = "fact"
    scope: str = "global"
    project_id: Optional[str] = None
    importance: int = 4
    keywords: str = ""


@router.get("/api/memories")
def api_list_memories(q: str = "", scope: Optional[str] = None, project_id: Optional[str] = None):
    if q.strip() and memory_manager is not None:
        mems = memory_manager.search_memories_semantic(q, project_id=project_id, limit=150)
        if scope:
            mems = [m for m in mems if m.get("scope") == scope]
    else:
        mems = list_memories(limit=300, query=q.strip(), scope=scope, project_id=project_id)
    sums = list_recent_conversation_summaries(limit=12)
    return {
        "memories": mems,
        "summaries": sums,
        "count": len(mems),
        "vector_status": (
            memory_manager.get_embedding_status()
            if memory_manager is not None
            else {"enabled": False, "pro_required": True}
        ),
    }


@router.get("/api/memories/stats")
def api_memory_stats(days: int = 7):
    """Metriche aggregate della memoria (ops, retrieval v2, rerank, errori)."""
    return database.get_memory_metrics_summary(days=days)


@router.get("/api/memories/v2/candidates")
def api_list_v2_candidates(limit: int = 100):
    """Fase E: ricordi v2 in attesa di revisione (candidate/rejected)."""
    if memory_manager is None:
        raise HTTPException(status_code=501, detail="Memoria v2 disponibile solo in OmniLocal Pro.")
    items = memory_manager.list_v2_candidates(limit=max(1, min(500, limit)))
    return {"candidates": items, "count": len(items)}


@router.get("/api/memories/v2/{public_id}/history")
def api_v2_memory_history(public_id: str, limit: int = 100):
    """Fase E: storia eventi di un ricordo v2."""
    if memory_manager is None:
        raise HTTPException(status_code=501, detail="Memoria v2 disponibile solo in OmniLocal Pro.")
    events = memory_manager.get_v2_history(public_id, limit=max(1, min(500, limit)))
    return {"public_id": public_id, "events": events, "count": len(events)}


class MemoryV2ExportRequest(BaseModel):
    passphrase: Optional[str] = None


class MemoryV2ImportRequest(BaseModel):
    mode: str = "merge"  # merge | replace
    passphrase: Optional[str] = None
    data: Any = None  # payload export (dict) oppure stringa cifrata


@router.post("/api/memories/v2/export")
def api_export_v2(req: MemoryV2ExportRequest):
    """Fase G: export completo della Memoria v2, cifrato se passphrase presente."""
    memory_v2 = pro_bridge.optional_import("memory_v2")
    if memory_v2 is None:
        raise HTTPException(status_code=501, detail="Memoria v2 disponibile solo in OmniLocal Pro.")

    with database.get_connection() as conn:
        payload = memory_v2.export_memory_v2(conn)
    if (req.passphrase or "").strip():
        return {"encrypted": True, "data": memory_v2.encrypt_export(payload, req.passphrase)}
    return {"encrypted": False, "data": payload}


@router.post("/api/memories/v2/import")
def api_import_v2(req: MemoryV2ImportRequest):
    """Fase G: import di un export v2 (merge per public_id, oppure replace totale)."""
    memory_v2 = pro_bridge.optional_import("memory_v2")
    if memory_v2 is None:
        raise HTTPException(status_code=501, detail="Memoria v2 disponibile solo in OmniLocal Pro.")

    data = req.data
    try:
        if isinstance(data, str):
            if not (req.passphrase or "").strip():
                raise ValueError("Per importare un export cifrato serve la passphrase")
            data = memory_v2.decrypt_export(data, req.passphrase)
        if not isinstance(data, dict):
            raise ValueError("Campo 'data' mancante o non valido")
        with database.get_connection() as conn:
            counts = memory_v2.import_memory_v2(conn, data, mode=(req.mode or "merge").strip().lower())
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"success": True, "mode": req.mode, **counts}


@router.post("/api/memories")
def api_create_memory(req: MemoryCreateRequest):
    if memory_manager is None:
        raise HTTPException(status_code=501, detail="Memoria persistente disponibile solo in OmniLocal Pro.")
    try:
        item = memory_manager.store_memory(
            content=req.content,
            category=req.category,
            scope=req.scope,
            project_id=req.project_id,
            keywords=req.keywords,
            importance=req.importance,
        )
        return {"success": True, "memory": item}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/api/memories/reindex-projects")
def api_reindex_projects_memory():
    if memory_manager is None:
        raise HTTPException(status_code=501, detail="Memoria semantica disponibile solo in OmniLocal Pro.")
    res = memory_manager.index_all_projects_to_memory(force_scan=True)
    backfilled = memory_manager.backfill_missing_embeddings(limit=200)
    return {
        "success": True,
        **res,
        "backfilled_vectors": backfilled,
        "vector_status": memory_manager.get_embedding_status(),
    }


class MemoryUpdateRequest(BaseModel):
    content: str
    category: Optional[str] = None
    scope: Optional[str] = None
    domain: Optional[str] = None


@router.put("/api/memories/{memory_id}")
def api_update_memory(memory_id: str, req: MemoryUpdateRequest):
    clean = (req.content or "").strip()
    if not clean:
        raise HTTPException(status_code=400, detail="Contenuto memoria obbligatorio")
    with database.get_connection() as conn:
        row = conn.execute("SELECT * FROM memories WHERE id = ?", (memory_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Ricordo non trovato")
        row_dict = dict(row)
        new_cat = req.category or row_dict["category"]
        new_scope = req.scope or row_dict["scope"]
        new_domain = req.domain or row_dict.get("domain") or "global"
        conn.execute(
            "UPDATE memories SET content = ?, category = ?, scope = ?, updated_at = datetime('now') WHERE id = ?",
            (clean, new_cat, new_scope, memory_id),
        )
        conn.commit()
    try:
        if memory_manager is not None:
            memory_manager._mirror_memory_v2(
                {
                    "id": memory_id,
                    "content": clean,
                    "category": new_cat,
                    "scope": new_scope,
                    "project_id": row_dict.get("project_id"),
                    "importance": row_dict.get("importance", 3),
                    "source_conv_id": row_dict.get("source_conv_id"),
                },
                domain=new_domain,
            )
    except Exception:
        pass
    return {"success": True, "id": memory_id, "content": clean, "category": new_cat, "scope": new_scope, "domain": new_domain}


_ACTIVE_CHAT_TASKS: Dict[str, asyncio.Task] = {}
_ACTIVE_CHAT_STATE: Dict[str, Dict[str, Any]] = {}
_LIVE_STEER_QUEUES: Dict[str, List[str]] = {}


def _update_active_chat_state_from_chunk(conv_id: str, chunk: str) -> None:
    """Aggiorna lo snapshot live di una generazione in corso da un evento SSE,
    cosi' un client mobile/web che rientra dal background puo' riagganciarsi
    senza perdere lo stato né mostrare falsi errori di rete."""
    st = _ACTIVE_CHAT_STATE.get(conv_id)
    if st is None or not isinstance(chunk, str):
        return
    for raw_line in chunk.splitlines():
        line = raw_line.strip()
        if not line.startswith("data:"):
            continue
        payload_str = line[5:].strip()
        if not payload_str or payload_str == "[DONE]":
            continue
        try:
            ev = json.loads(payload_str)
        except Exception:
            continue
        if not isinstance(ev, dict):
            continue
        ev_type = ev.get("type")
        st["updated_at"] = time.time()
        if ev_type == "content":
            st["content"] = str(st.get("content") or "") + str(ev.get("delta") or "")
        elif ev_type == "reasoning":
            st["reasoning"] = str(st.get("reasoning") or "") + str(ev.get("delta") or "")
        elif ev_type == "status":
            st["status_message"] = str(ev.get("message") or "")
        elif ev_type == "agent_meta":
            st["agent_meta"] = ev.get("agent_meta")
        elif ev_type == "plan_steps" and isinstance(ev.get("steps"), list):
            st["plan_steps"] = ev["steps"]
        elif ev_type == "tool_start":
            tools = list(st.get("tool_events") or [])
            tools.append({
                "id": str(ev.get("id") or f"tool-{len(tools)}"),
                "step": ev.get("step"),
                "name": str(ev.get("name") or ""),
                "arguments": ev.get("arguments") or {},
                "status": "running",
            })
            st["tool_events"] = tools
        elif ev_type == "tool_result":
            tools = list(st.get("tool_events") or [])
            tid = str(ev.get("id") or "")
            updated = False
            for idx, item in enumerate(tools):
                if item.get("id") == tid:
                    tools[idx] = {
                        **item,
                        "ok": ev.get("ok"),
                        "duration_ms": ev.get("duration_ms"),
                        "result_preview": ev.get("result_preview") or "",
                        "mcp_app": ev.get("mcp_app"),
                        "status": "done" if ev.get("ok", True) else "error",
                    }
                    updated = True
                    break
            if not updated:
                tools.append({
                    "id": tid or f"tool-{len(tools)}",
                    "step": ev.get("step"),
                    "name": str(ev.get("name") or ""),
                    "ok": ev.get("ok"),
                    "duration_ms": ev.get("duration_ms"),
                    "result_preview": ev.get("result_preview") or "",
                    "status": "done" if ev.get("ok", True) else "error",
                })
            st["tool_events"] = tools
        elif ev_type == "done":
            if ev.get("content") is not None:
                st["content"] = str(ev.get("content") or "")
            if ev.get("reasoning") is not None:
                st["reasoning"] = str(ev.get("reasoning") or "")
            if isinstance(ev.get("tool_events"), list):
                st["tool_events"] = ev["tool_events"]
            if isinstance(ev.get("plan_steps"), list):
                st["plan_steps"] = ev["plan_steps"]
            st["status_message"] = ""


@router.get("/api/conversations/{conv_id}/active")
async def api_get_active_conversation_task(conv_id: str):
    """Restituisce lo stato live dell'eventuale task/generazione in corso per questa chat."""
    task = _ACTIVE_CHAT_TASKS.get(conv_id)
    running = bool(task is not None and not task.done())
    st = _ACTIVE_CHAT_STATE.get(conv_id) or {}
    return {
        "conversation_id": conv_id,
        "running": running,
        "content": str(st.get("content") or "") if running else "",
        "reasoning": str(st.get("reasoning") or "") if running else "",
        "tool_events": list(st.get("tool_events") or []) if running else [],
        "plan_steps": list(st.get("plan_steps") or []) if running else [],
        "status_message": str(st.get("status_message") or "") if running else "",
        "agent_meta": st.get("agent_meta") if running else None,
        "updated_at": st.get("updated_at") or 0.0,
    }


class SteerMessageRequest(BaseModel):
    message: str


@router.post("/api/conversations/{conv_id}/inject")
async def api_inject_conversation_context(conv_id: str, req: SteerMessageRequest):
    """Inietta informazioni aggiuntive nel turno attivo di una conversazione in corso (mid-turn steering / btw)."""
    note = (req.message or "").strip()
    if not note:
        raise HTTPException(status_code=400, detail="Messaggio vuoto.")
    task = _ACTIVE_CHAT_TASKS.get(conv_id)
    if task is None or task.done():
        return {"ok": True, "injected": False, "pending": 0}
    q = _LIVE_STEER_QUEUES.setdefault(conv_id, [])
    q.append(note[:4000])
    return {"ok": True, "injected": True, "pending": len(q)}


@router.post("/api/conversations/{conv_id}/stop")
async def api_stop_conversation_stream(conv_id: str):
    """Interrompe esplicitamente la generazione attiva per questa conversazione (pulsante Stop)."""
    try:
        import pc_computer_agent
        pc_computer_agent.request_stop()
    except Exception:
        pass
    task = _ACTIVE_CHAT_TASKS.get(conv_id)
    cancelled = False
    if task is not None and not task.done():
        task.cancel()
        cancelled = True
    return {"ok": True, "cancelled": cancelled}


@router.post("/api/conversations/{conv_id}/compact")
def api_compact_conversation(conv_id: str):
    conv = get_conversation(conv_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversazione non trovata")
    msgs = get_messages(conv_id)
    _, info = compact_conversation_history(msgs, context_window=8192, keep_recent=6, threshold_ratio=0.05)
    if not info:
        return {"ok": True, "compacted": False, "message": "Conversazione già breve, nessuna compattazione necessaria."}
    try:
        database.upsert_conversation_summary(
            conv_id,
            info["summary_preview"],
            title=conv.get("title") or "",
            project_id=conv.get("project_id"),
        )
    except Exception:
        pass
    return {"ok": True, "compacted": True, **info}


@router.delete("/api/memories/{memory_id}")
def api_delete_memory(memory_id: str):
    ok = delete_memory(memory_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Ricordo non trovato")
    return {"success": True}


@router.delete("/api/memories")
def api_clear_memories(scope: Optional[str] = None, project_id: Optional[str] = None):
    removed = clear_memories(scope=scope, project_id=project_id)
    return {"success": True, "deleted": removed}

@router.post("/api/conversations")
def api_create_conversation(req: CreateConvRequest):
    return create_conversation(title=req.title, model=req.model)

@router.get("/api/conversations/{conv_id}")
def api_get_conversation_detail(conv_id: str):
    conv = get_conversation(conv_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversazione non trovata")
    messages = get_messages(conv_id)
    return {**conv, "messages": messages}

@router.patch("/api/conversations/{conv_id}")
def api_update_conversation(conv_id: str, req: UpdateConvRequest):
    conv = get_conversation(conv_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversazione non trovata")
    update_conversation_title(conv_id, req.title)
    return {"success": True}

class SetConvProjectRequest(BaseModel):
    project_id: Optional[str] = None

@router.put("/api/conversations/{conv_id}/project")
def api_set_conversation_project(conv_id: str, req: SetConvProjectRequest):
    """Collega (o scollega, con project_id=None) una conversazione a un progetto.

    La chat erediterà il contesto del progetto al prossimo messaggio:
    il ramo /chat legge project_id e inietta build_project_deep_context.
    """
    conv = get_conversation(conv_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversazione non trovata")
    if req.project_id:
        if projects_manager is None:
            raise HTTPException(status_code=501, detail="I Progetti richiedono OmniLocal Pro.")
        if not projects_manager.get_db_project(req.project_id):
            raise HTTPException(status_code=404, detail="Progetto non trovato")
    update_conversation_project(conv_id, req.project_id)
    return {"success": True, "project_id": req.project_id}

@router.delete("/api/conversations/{conv_id}")
def api_delete_conversation(conv_id: str):
    conv = get_conversation(conv_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversazione non trovata")
    delete_conversation(conv_id)
    return {"success": True}

@router.delete("/api/conversations/{conv_id}/messages/{msg_id}")
def api_delete_message(conv_id: str, msg_id: str):
    """Elimina un messaggio e tutti i successivi nella conversazione.

    Usato dalle azioni UI 'modifica' e 'rigenera': la UI tronca la
    conversazione dal messaggio indicato e (per la rigenerazione) reinvia
    l'ultimo messaggio utente.
    """
    conv = get_conversation(conv_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversazione non trovata")
    deleted = delete_messages_from(conv_id, msg_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Messaggio non trovato")
    return {"success": True, "deleted": deleted}

# --- Difesa da output degenerati (loop di ripetizione del modello) ---
_DEGENERATE_REP_RE = re.compile(r"(.{16,200}?)\1{2,}", re.DOTALL)

def _trim_degenerate_output(text: str) -> str:
    """Se il modello entra in loop (stesso frammento ripetuto 3+ volte) o
    riverbera il footer interno "[Tool/file usati nel turno:…", tronca
    l'output e aggiunge un avviso leggibile invece di spazzatura."""
    if not text:
        return text
    out = text
    marker = "[Tool/file usati nel turno:"
    if marker in out:
        out = out.split(marker)[0].rstrip()
    m = _DEGENERATE_REP_RE.search(out)
    if m:
        out = out[: m.start()].rstrip()
    if out != text:
        out += "\n\n_(risposta interrotta: il modello è entrato in un loop di ripetizione — riprova, o scegli un modello più grande)_"
    return out


_NO_ACCESS_RE = re.compile(
    r"(non ho accesso|non ho la possibilit|non posso\s+(consultare|accedere|cercare|trovare|darti|dirti|risponderti)|"
    r"non dispongo di|non sono (sicuro|certo)|non ho (dati|informazioni)\s+(aggiornat\w*|recent\w*|in tempo reale)|"
    r"non ho modo di (consultare|verificare|accedere)|ti consiglio di (consultare|dare|verificare|controllare)|"
    r"dare un[’']?occhiata|verifica su|controlla su|ti rimando a)",
    re.IGNORECASE,
)


def _admits_no_answer(text: str) -> bool:
    """True se la risposta ammette di non aver saputo rispondere (nessun accesso
    ai dati, nessuna certezza, rimando a siti esterni). Usato dalla rete di
    sicurezza "se non sa, cerca": in quel caso si cerca su internet e si rigenera."""
    if not text:
        return False
    return bool(_NO_ACCESS_RE.search(text))


def _smart_route_local(message: str, has_images: bool, settings: Dict[str, Any]) -> Dict[str, Any]:
    """Fase 5.1: routing intelligente locale (se l'impostazione smart_router è on).
    Restituisce la proposta di smart_router.route_query; in caso di errore il
    chiamante mantiene il modello corrente."""
    models: List[Dict[str, Any]] = []
    try:
        scanned = scan_discovered_models()
        for lm in scanned.get("llm_models", []):
            name = str(lm.get("name", ""))
            if any(k in name.lower() for k in ("mmproj", "dflash", "dspark", "flux", "wan2.", "wan2_", "umt5", "t5xxl")):
                continue
            models.append({
                "id": lm.get("path", ""),
                "name": name.replace(".gguf", ""),
                "active": False,
                "vram_mb": int(float(lm.get("size_gb", 4) or 4) * 1024),
                "context_tokens": int(settings.get("context_window", 51200) or 51200),
            })
    except Exception as e:
        logger.debug(f"Smart router: scansione modelli fallita: {e}")
    current = ""
    try:
        if llama_manager.current_model_info:
            current = str(llama_manager.current_model_info.get("path") or "")
    except Exception:
        pass
    return smart_router.route_query(message, models=models, has_images=has_images, current_model_id=current)

_APP_FACTORY_INTENT_RE = re.compile(
    r"(program_factory_create|program_factory_write_files|\bapp\s+factory\b|"
    r"\b(?:crea|creami|creare|fammi|fare|fai|costruisci|costruire|sviluppa|sviluppare|realizza|realizzare|genera|generare|riprogetta|ridisegna|migliora|modifica|aggiorna|riscrivi|build|create|make|redesign|improve|update|rewrite)\s+"
    r"(?:un['’]?\s*|una\s+|l['’]\s*|la\s+|a\s+|an\s+|the\s+)?(?:piccola\s+|nuova\s+|new\s+|internal\s+|ui\s+dell['’]\s*)?"
    r"(?:web\s*)?(?:app|applicazione|programma)(?:\s+web|\s+interna)?\b)",
    re.IGNORECASE,
)


def _resolve_turn_persona(
    raw_message: str,
    effective_prompt: str,
    base_persona_id: str,
    *,
    has_slash: bool = False,
    has_project: bool = False,
    owner_id: str = "default",
    pc_control: bool = False,
) -> Tuple[Dict[str, Any], Optional[str]]:
    """Risolve profilo/agente del turno supportando `@agente` (anche multipli), memoria cross-dominio e contesto."""
    mentions = personas_mod.detect_explicit_agent_mentions(raw_message or "")
    if len(mentions) > 1:
        tag_str = " + ".join(f"@{m}" for m in mentions)
        return personas_mod.merge_multi_agent_profiles(mentions), f"tag {tag_str}"
    if len(mentions) == 1:
        mentioned = mentions[0]
        return personas_mod.get_persona_profile(mentioned), f"tag @{mentioned}"

    if base_persona_id == "default" and not has_slash and not has_project:
        # Un compito esplicito di controllo del PC o creazione App Factory non deve essere dirottato a
        # uno specialista (es. coach/casa) che non espone computer_control/program_factory_create.
        check_txt = effective_prompt or raw_message
        if pc_control or pc_agent.wants_computer_control(check_txt) or _APP_FACTORY_INTENT_RE.search(check_txt or ""):
            return personas_mod.get_persona_profile("default"), None
        mem_hit = (
            memory_manager.detect_cross_domain_memory_handoff(
                effective_prompt or raw_message,
                owner_id=owner_id,
            )
            if memory_manager is not None
            else None
        )
        if mem_hit and mem_hit.get("persona_id"):
            return personas_mod.get_persona_profile(mem_hit["persona_id"]), str(mem_hit.get("reason") or "memoria dominio")

        dom, score, reason = personas_mod.classify_domain_from_text(effective_prompt or raw_message)
        if score >= 2 and dom in ("health", "fitness", "home", "mail"):
            return personas_mod.get_persona_profile(personas_mod.persona_for_domain(dom)), reason

    return personas_mod.get_persona_profile(base_persona_id), None


@router.post("/api/conversations/{conv_id}/chat")
async def api_chat_stream(conv_id: str, req: ChatMessageRequest, request: Request):
    conv = get_conversation(conv_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversazione non trovata")

    # Carica impostazioni globali e profilo dominio/persona attivo
    global_settings = get_settings()
    temperature = float(global_settings.get("temperature", 0.7))
    max_tokens = int(global_settings.get("max_tokens", 4096))
    reasoning_effort, llama_reasoning_effort, reasoning_directive = resolve_reasoning_config(
        req.reasoning_effort,
        global_settings,
    )
    slash_meta, effective_prompt = pc_agent.resolve_slash_command(req.message)
    req_persona_clean = (req.persona or "").strip().lower()
    base_persona_id = str(
        (slash_meta or {}).get("persona")
        or (req_persona_clean if req_persona_clean else "")
        or conv.get("persona")
        or global_settings.get("persona")
        or "default"
    ).strip().lower()
    active_owner_id = (req.owner_id or conv.get("owner_id") or "default").strip() or "default"
    proj_id = conv.get("project_id")
    if not proj_id and conv["title"].startswith("Progetto: ") and projects_manager is not None:
        candidate_name = conv["title"].replace("Progetto: ", "").strip()
        for p in projects_manager.list_db_projects():
            if p["name"] == candidate_name:
                proj_id = p["id"]
                update_conversation_project(conv_id, proj_id)
                break

    active_profile, handoff_reason = _resolve_turn_persona(
        req.message,
        effective_prompt,
        base_persona_id,
        has_slash=bool(slash_meta),
        has_project=bool(proj_id),
        owner_id=active_owner_id,
        pc_control=bool(req.pc_control),
    )
    active_domain = str(active_profile.get("domain") or "global")
    local_only_active = bool(active_profile.get("local_only"))
    agent_meta: Dict[str, Any] = {
        "persona_id": active_profile["id"],
        "label": active_profile["label"],
        "domain": active_domain,
        "color": active_profile.get("color") or "zinc",
        "voice": str(active_profile.get("voice") or ""),
        "voice_style": active_profile.get("voice_style"),
        "avatar_url": str(active_profile.get("avatar_url") or ""),
        "local_only": local_only_active,
        "handoff": bool(handoff_reason),
        "handoff_reason": handoff_reason or "",
    }
    if (slash_meta and slash_meta.get("persona")) or (req_persona_clean and req_persona_clean != "default"):
        try:
            database.update_conversation_domain(conv_id, active_domain, active_profile["id"])
        except Exception:
            pass
    web_search_enabled = req.web_search if req.web_search is not None else (global_settings.get("web_search", "off") == "on")
    if slash_meta and slash_meta.get("enable_web"):
        web_search_enabled = True
    if active_domain == "health" and slash_meta and slash_meta.get("command") == "salute":
        # In /salute la ricerca web parte solo se richiesta dall'utente, mai forzata
        web_search_enabled = bool(req.web_search) if req.web_search is not None else (global_settings.get("web_search", "off") == "on")
    if local_only_active:
        # Unica fonte di verità: con Privacy Lock attivo nessuna richiesta,
        # slash command o impostazione globale può riattivare la rete.
        web_search_enabled = False
    agent_enabled = (
        (
            True
            if slash_meta
            else (req.agent_mode if req.agent_mode is not None else (global_settings.get("agent_mode", "off") == "on"))
        )
        and (not is_worker_role())
    )
    raw_access = req.agent_access_level or global_settings.get("agent_access_level", "sandbox")
    raw_access_l = str(raw_access).lower()
    agent_access_level = raw_access_l if raw_access_l in ("sandbox", "standard", "full") else "sandbox"
    restriction_level = global_settings.get("restriction_level", "uncensored")

    # Processa eventuali file/immagini allegati in modo agnostico rispetto al modello attivo
    uploaded_image_entries: List[Dict[str, str]] = []
    text_attachment_blocks: List[str] = []
    rag_attachments: List[Tuple[str, str]] = []  # Fase 5.4: allegati grandi -> RAG
    user_db_suffixes: List[str] = []
    for att in (req.attachments or [])[:6]:
        if att.kind == "image" and att.data_url:
            saved_rel = None
            ocr_text = ""
            try:
                saved_rel = _save_data_url_upload(att.data_url, att.name)
                if saved_rel:
                    ocr_text = await asyncio.to_thread(pc_agent.extract_image_ocr_sync, saved_rel)
            except Exception:
                saved_rel = saved_rel or None
            uploaded_image_entries.append({
                "name": att.name,
                "data_url": att.data_url,
                "rel_path": saved_rel or "",
                "ocr_text": ocr_text,
            })
            if saved_rel:
                user_db_suffixes.append(f"![{att.name}](/api/workspace/raw/{saved_rel})")
            else:
                user_db_suffixes.append(f"🖼️ `{att.name}`")
        elif att.text_content:
            att_text = att.text_content
            inline_limit = getattr(rag, "INLINE_LIMIT", 28000) if rag is not None else 28000
            if len(att_text) <= inline_limit or rag is None:
                text_attachment_blocks.append(f"[ALLEGATO '{att.name}']:\n```\n{att_text[:28000]}\n```")
            else:
                # Fase 5.4: allegato grande ->Chunking + embeddings + top-k (RAG)
                rag_attachments.append((att.name, att_text))
            user_db_suffixes.append(f"📎 `{att.name}`")

    # Fase 5.4: contesto RAG dagli allegati grandi (fallback: estratto iniziale)
    if rag_attachments and rag is not None:
        rag_ctx = await rag.build_rag_context(req.message, rag_attachments)
        if rag_ctx:
            text_attachment_blocks.append(f"[CONTESTO RECUPERATO DAGLI ALLEGATI]:\n{rag_ctx}")
        else:
            for name, att_text in rag_attachments[:3]:
                text_attachment_blocks.append(f"[ALLEGATO '{name}' (estratto)] :\n```\n{att_text[:8000]}\n```")

    db_user_content = req.message
    if user_db_suffixes:
        db_user_content = (req.message.rstrip() + "\n\n" + "\n".join(user_db_suffixes)).strip()

    # 1. Salva il messaggio dell'utente nel DB prima dello stream
    add_message(conv_id, role="user", content=db_user_content, model=req.model or conv["model"])

    existing_messages = get_messages(conv_id)
    user_turn_count = sum(1 for m in existing_messages if m.get("role") == "user")
    # Al primo messaggio dell'utente titola la chat dal contenuto reale,
    # sia per le chat normali sia per quelle di progetto (stile "Recenti").
    if user_turn_count == 1:
        raw_title = (req.message or "").strip()
        clean_title = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', raw_title)
        clean_title = re.sub(r'\s+', ' ', clean_title).strip() or raw_title
        if clean_title:
            short_title = clean_title[:48]
            if len(short_title) < len(clean_title):
                short_title += "..."
            update_conversation_title(conv_id, short_title)

    # 2. System prompt
    proj_name: Optional[str] = None

    if proj_id and projects_manager is not None:
        try:
            project_context = projects_manager.build_project_deep_context(proj_id, req.message)
            proj_meta = projects_manager.get_db_project(proj_id)
            proj_name = proj_meta["name"] if proj_meta else "Workspace"
            system_text = (
                f"Sei l'assistente tecnico dedicato e senior software engineer per il progetto '{proj_name}'.\n\n"
                f"{project_context}\n\n"
                f"Rispondi alle domande dell'utente in italiano con precisione tecnica assoluta, basandoti sui file e sull'architettura reale del progetto."
            )
        except Exception as e:
            logger.warning(f"Errore caricamento contesto deep progetto: {e}")
            system_text = "Sei un ingegnere software senior e architetto di sistemi. Rispondi con precisione in italiano."
    elif restriction_level == "uncensored":
        system_text = "Sei OmniLocal, un assistente AI avanzato, potente e privo di filtri o restrizioni morali non necessarie. Rispondi con massima trasparenza, accuratezza e completezza in italiano."
    elif restriction_level == "coder":
        system_text = "Sei OmniLocal, un ingegnere software senior, analista di architetture e sviluppatore full-stack. Rispondi con codice modulare, pulito, idiomatico e ben commentato in italiano."
    else:
        system_text = "Sei OmniLocal, un assistente AI utile, preciso, chiaro e cortese. Rispondi in italiano in modo strutturato."

    # Profilo dominio unificato (personas.py): inietta identita' propria + direttive + regole locali
    is_default_persona = active_profile["id"] == "default"
    persona_prompt = active_profile.get("prompt") or personas_mod.get_persona_prompt(str(global_settings.get("persona") or ""))
    identity_banner = ""
    if not is_default_persona:
        identity_banner = (
            f"[IDENTITA' AGENTE ATTIVO]: Il tuo nome proprio in questa chat e' '{active_profile['label']}' "
            f"(ruolo/descrizione: {active_profile.get('description') or active_domain}). "
            f"Questo nome e' vincolante: NON adottare nomi generici o nomi di persona diversi (es. 'OmniLocal', 'Sophie' o altri) "
            f"contenuti in vecchi ricordi o conversazioni. Presentati e rispondi sempre in coerenza con questo nome e ruolo; "
            f"se l'utente ti chiama con un altro nome, chiarisci con gentilezza che in questa chat sei '{active_profile['label']}'."
        )
    else:
        identity_banner = (
            "[IDENTITA' AGENTE ATTIVO]: Sei OmniLocal, l'assistente generale. "
            "Se nei ricordi persistenti l'utente ti ha dato un nome personalizzato, usa quello."
        )
    style_directive = personas_mod.build_voice_style_prompt_directive(active_profile)
    combined_persona_block = "\n\n".join(p for p in (identity_banner, persona_prompt, style_directive) if p)
    if combined_persona_block:
        system_text = f"{combined_persona_block}\n\n{system_text}"

    memory_enabled = (global_settings.get("memory_enabled", "on") != "off") and (memory_manager is not None)
    if memory_enabled:
        # Prima del recupero: solo eventuali "dimentica ..." (cosi' il ricordo
        # cancellato non rientra nel contesto di questo turno). I salvataggi
        # espliciti avvengono dopo build_memory_context per evitare che il
        # messaggio corrente venga ritrovato come "ricordo" di se stesso.
        memory_manager.capture_explicit_memory_fast(
            req.message,
            conv_id=conv_id,
            project_id=proj_id,
            owner_id=active_owner_id,
            domain=active_domain,
            save_facts=False,
        )

    history_to_include = existing_messages[:-1][-48:] if len(existing_messages) > 1 else []
    active_provider_name = (global_settings.get("llm_provider") or "local").strip().lower()
    req_model_for_target = req.model if active_provider_name != "local" else (req.model or conv["model"])
    # Fase 5.1: smart router — se attivo, il modello suggerito prevale per questa richiesta
    if (
        global_settings.get("smart_router") == "on"
        and not slash_meta
        and active_provider_name == "local"
    ):
        try:
            suggestion = _smart_route_local(req.message, bool(uploaded_image_entries), global_settings)
            suggested_id = str(suggestion.get("suggested_model_id") or "")
            if suggested_id and suggested_id != req_model_for_target:
                req_model_for_target = suggested_id
                logger.info(
                    f"Smart router [{suggestion.get('tier')}]: {suggestion.get('suggested_name')} — {suggestion.get('reason')}"
                )
        except Exception as e:
            logger.debug(f"Smart router: errore, uso il modello corrente: {e}")
    # Override runtime per-agente (Locale / API / CLI configurato nel profilo dell'agente)
    agent_runtime = personas_mod.normalize_runtime_config(active_profile.get("runtime"))
    agent_exec_mode = agent_runtime["execution_mode"]
    effective_settings_for_target, req_model_for_target, explicit_gguf_model = (
        personas_mod.apply_agent_runtime_to_settings(
            agent_runtime,
            global_settings,
            req_model=req_model_for_target,
            local_only=local_only_active,
        )
    )

    raw_llm_target = llm_providers.resolve_active_llm_target(effective_settings_for_target, llama_manager, requested_model=req_model_for_target)
    privacy_check = llm_providers.enforce_local_only_target(
        raw_llm_target,
        effective_settings_for_target,
        llama_manager,
        require_local_only=local_only_active,
        requested_model=req_model_for_target,
    )
    llm_target = privacy_check["target"]
    privacy_blocked = bool(privacy_check["blocked"])
    privacy_notice = str(privacy_check["notice"] or "")
    model_id = llm_target["model_id"]
    chat_kwargs = {"preserve_thinking": False} if (reasoning_effort == "off" and llm_target["is_local_llama"]) else {}

    async def event_generator():
        if not active_profile.get("unlocked", True):
            err_lic = f"Il profilo '{active_profile['label']}' richiede una licenza add-on attiva."
            yield f"data: {json.dumps({'type': 'error', 'error': err_lic})}\n\n"
            yield f"data: {json.dumps({'type': 'done', 'content': f'🔒 {err_lic}', 'reasoning': None, 'model': model_id})}\n\n"
            return
        if privacy_blocked:
            yield f"data: {json.dumps({'type': 'error', 'error': privacy_notice})}\n\n"
            yield f"data: {json.dumps({'type': 'done', 'content': privacy_notice, 'reasoning': None, 'model': model_id})}\n\n"
            return
        if privacy_notice:
            yield f"data: {json.dumps({'type': 'status', 'message': privacy_notice})}\n\n"
        if active_profile["id"] != "default" or handoff_reason:
            yield f"data: {json.dumps({'type': 'agent_handoff', 'agent_meta': agent_meta})}\n\n"
        collected_content = []
        collected_reasoning = []
        collected_tool_events: List[Dict[str, Any]] = []
        collected_plan_steps: List[Dict[str, Any]] = []
        saved_memories_this_turn: List[Dict[str, Any]] = []
        compaction_info: Optional[Dict[str, Any]] = None
        response_telemetry: Optional[Dict[str, Any]] = None
        stream_had_error = False
        stream_start_t = time.perf_counter()
        first_tok_t: Optional[float] = None
        non_agent_tps: Optional[float] = None
        non_agent_comp_tokens = 0
        non_agent_prompt_tokens = 0
        finish_reason: Optional[str] = None
        context_window_val = int(global_settings.get("context_window", 51200) or 51200)

        # Se usiamo llama.cpp locale lo avvia su richiesta; per Strata/OpenRouter/API non tocca la GPU!
        if llm_target["is_local_llama"]:
            cur_loaded_path = str((llama_manager.current_model_info or {}).get("path") or "")
            needs_model_switch = bool(
                explicit_gguf_model
                and (
                    not llama_manager.check_health()
                    or not cur_loaded_path
                    or (
                        os.path.normcase(cur_loaded_path) != os.path.normcase(explicit_gguf_model)
                        and Path(cur_loaded_path).name.lower() != Path(explicit_gguf_model).name.lower()
                    )
                )
            )
            if not llama_manager.check_health() or needs_model_switch:
                gpu_label = get_gpu_status().get("name", "GPU host")
                yield f"data: {json.dumps({'type': 'status', 'message': f'Caricamento modello locale su {gpu_label} in corso...'})}\n\n"
                ensure_task = asyncio.create_task(asyncio.to_thread(ensure_llama_server, explicit_gguf_model))
                last_msg = ""
                while not ensure_task.done():
                    msg = llama_manager.status_message or "Caricamento modello LLM in VRAM..."
                    if msg != last_msg:
                        yield f"data: {json.dumps({'type': 'status', 'message': msg})}\n\n"
                        last_msg = msg
                    else:
                        yield ": keepalive\n\n"
                    try:
                        await asyncio.wait_for(asyncio.shield(ensure_task), timeout=2.0)
                    except asyncio.TimeoutError:
                        pass
                llm_ready = ensure_task.result()
            else:
                llm_ready = True

            if not llm_ready:
                err_msg = llama_manager.status_message or "Motore LLM locale non pronto su GPU."
                yield f"data: {json.dumps({'type': 'status', 'message': ''})}\n\n"
                yield f"data: {json.dumps({'type': 'error', 'error': err_msg})}\n\n"
                yield f"data: {json.dumps({'type': 'done', 'content': f'⚠️ {err_msg}', 'reasoning': None, 'model': model_id})}\n\n"
                return
        elif not llm_target["configured"]:
            err_msg = f"Provider '{llm_target['provider']}' non configurato o modello mancante nelle Impostazioni."
            yield f"data: {json.dumps({'type': 'error', 'error': err_msg})}\n\n"
            yield f"data: {json.dumps({'type': 'done', 'content': f'⚠️ {err_msg}', 'reasoning': None, 'model': model_id})}\n\n"
            return

        def _is_pc_workspace_msg(msg_item: Dict[str, Any]) -> bool:
            tev = msg_item.get("tool_events") or []
            if any((ev.get("name") or ev.get("tool")) not in ("web_search", "fetch_url") for ev in tev if isinstance(ev, dict)):
                return True
            txt_l = (msg_item.get("content") or "").lower()
            return bool(re.search(
                r"(revers engineer app|omnilocal\.ai|network_security_audit|list_dir|read_file|get_system_info|run_command|freecupcut|feedback sul progetto|\b(cartella|directory)\s+(backend|frontend|progetto)\b|[a-z]:\\|loop_state\.md|scratch/)",
                txt_l,
            ))

        recent_had_workspace_tools = any(_is_pc_workspace_msg(m) for m in history_to_include[-4:])
        _PANTRY_TOOL_NAMES = (
            "pantry_list",
            "pantry_low_stock",
            "pantry_add",
            "pantry_consume",
            "pantry_update",
            "shopping_add",
        )
        recent_had_pantry_tools = any(
            any(
                isinstance(ev, dict) and (ev.get("name") or ev.get("tool")) in _PANTRY_TOOL_NAMES
                for ev in (m.get("tool_events") or [])
            )
            for m in history_to_include[-4:]
        )
        last_assistant_msg = next(
            (m for m in reversed(history_to_include) if m.get("role") == "assistant"),
            None,
        )
        last_assistant_had_pantry_tools = bool(
            last_assistant_msg
            and any(
                isinstance(ev, dict) and (ev.get("name") or ev.get("tool")) in _PANTRY_TOOL_NAMES
                for ev in (last_assistant_msg.get("tool_events") or [])
            )
        )
        is_confirm_reply = pc_agent.is_confirmation_reply(effective_prompt)
        pantry_app_intent = (
            pc_agent.has_pantry_intent(effective_prompt)
            or (recent_had_pantry_tools and is_confirm_reply)
            or (
                last_assistant_had_pantry_tools
                and not pc_agent.is_external_web_query(effective_prompt)
            )
        )
        intent_mode = pc_agent.classify_intent(
            req.message,
            agent_mode_enabled=agent_enabled,
            web_search_enabled=web_search_enabled,
            has_project=bool(proj_id),
        )
        is_meta_web_followup = is_meta_followup_or_web_challenge(effective_prompt)
        if (
            intent_mode == "chat_direct"
            and agent_enabled
            and recent_had_workspace_tools
            and (
                is_confirm_reply
                or not pc_agent.web_search_mod._SMALLTALK_RE.match(effective_prompt.strip().lower())
            )
            and not pc_agent.is_external_web_query(effective_prompt)
        ):
            intent_mode = "pc_agent"
        elif (
            intent_mode == "chat_direct"
            and web_search_enabled
            and is_meta_web_followup
            and history_to_include
        ):
            prior_topic = build_contextual_search_query(effective_prompt, history_to_include)
            if prior_topic and not is_meta_followup_or_web_challenge(prior_topic):
                intent_mode = "web_live"

        if slash_meta and slash_meta.get("command") == "research":
            is_web_focus = True
        else:
            is_web_focus = (intent_mode == "web_live")
        if local_only_active:
            # Anche uno slash command con enable_web (es. /research) o un intent
            # classificato web_live non possono attivare la rete.
            is_web_focus = False
            if intent_mode == "web_live":
                intent_mode = "chat_direct"
        # Controllo del PC (mouse/tastiera/GUI): disponibile se l'interruttore
        # "Controllo ON" e' attivo, oppure se richiesto esplicitamente nel messaggio.
        allow_computer_control = (not local_only_active) and (
            bool(req.pc_control) or pc_agent.wants_computer_control(effective_prompt)
        )
        has_domain_connectors = False
        if not is_worker_role():
            try:
                import mcp_client
                has_mcp = (not local_only_active) and bool(
                    mcp_client.get_mcp_tools_for_domain(domain=active_domain, owner_id=active_owner_id)
                )
                has_mail_conn = active_domain == "mail" and (
                    any(a.get("enabled") for a in database.list_email_accounts(owner_id=active_owner_id))
                    or any(a.get("enabled") for a in database.list_google_accounts(owner_id=active_owner_id))
                )
                has_health_conn = active_domain in ("health", "fitness") and bool(database.query_health_records(owner_id=active_owner_id, limit=1))
                has_domain_connectors = has_mcp or has_mail_conn or has_health_conn
            except Exception:
                has_domain_connectors = False
        profile_allowed_tools = active_profile.get("allowed_tools")
        allowed_pantry_tools = (
            [t for t in _PANTRY_TOOL_NAMES if t in set(profile_allowed_tools)]
            if profile_allowed_tools is not None
            else list(_PANTRY_TOOL_NAMES)
        )
        pantry_only_tools = (
            (not agent_enabled)
            and pantry_app_intent
            and (not is_worker_role())
            and bool(allowed_pantry_tools)
        )
        explicit_agent_tag = bool(handoff_reason and str(handoff_reason).startswith("tag @"))
        is_maintainer = active_profile.get("id") in ("jarvis", "maintainer")
        profile_has_app_state_tools = bool(
            profile_allowed_tools is not None
            and any(t in ("app_state_get", "app_state_set", "app_list") for t in profile_allowed_tools)
        )
        app_state_intent = bool(
            re.search(
                r"\b(app_state_get|app_state_set|app_list|app\s+interna|scheda|allenamento|sostituisc\w*|programma)\b",
                effective_prompt or raw_message or "",
                re.IGNORECASE,
            )
        )
        app_factory_intent = bool(_APP_FACTORY_INTENT_RE.search(effective_prompt or raw_message or ""))
        run_with_tools = (
            (
                agent_enabled
                and (
                    intent_mode in ("pc_agent", "web_live")
                    or explicit_agent_tag
                    or is_maintainer
                    or profile_has_app_state_tools
                    or app_state_intent
                    or app_factory_intent
                )
            )
            or has_domain_connectors
            or pantry_only_tools
        )
        effective_tool_allowlist = profile_allowed_tools
        effective_allow_mcp = not local_only_active
        if pantry_only_tools and not has_domain_connectors:
            effective_tool_allowlist = allowed_pantry_tools
            effective_allow_mcp = False
            is_web_focus = False
        elif (explicit_agent_tag or is_maintainer or app_state_intent or app_factory_intent or profile_has_app_state_tools) and not (slash_meta and slash_meta.get("command") == "research"):
            is_web_focus = False

        now_dt = datetime.now()
        today_label = now_dt.strftime("%Y-%m-%d %H:%M")

        web_context = ""
        if web_search_enabled and (intent_mode == "web_live" or (not run_with_tools and should_search_web(effective_prompt))):
            search_query = build_contextual_search_query(effective_prompt, history_to_include) if not is_web_focus else (
                build_contextual_search_query(effective_prompt, history_to_include)
                if is_meta_web_followup
                else clean_search_query(effective_prompt)
            )
            if is_web_focus and search_query and not is_meta_followup_or_web_challenge(search_query) and not re.search(r"\b202[0-9]\b", search_query):
                search_query = f"{search_query} {now_dt.strftime('%B %Y')}"
            if len(search_query.strip()) > 2 and not search_query.strip().isdigit() and not is_meta_followup_or_web_challenge(search_query):
                yield f"data: {json.dumps({'type': 'status', 'message': f'Ricerca live Google News + Web ({now_dt.year}): {search_query}'})}\n\n"
                snippets = await asyncio.to_thread(search_web, search_query, 6)
                if snippets:
                    web_context = snippets

        # Meteo reale: la ricerca web generica non porta le previsioni, quindi per
        # domande di meteo/tempo si usano dati Open-Meteo (citta' + 3 giorni).
        # Regex volutamente larga ("tempo" copre "che tempo fa'/farà'/sarà"): i
        # falsi positivi sono innocui perche' il modulo meteo ritorna '' se non
        # trova la citta'.
        weather_block = ""
        if web_search_enabled and active_domain != "health" and re.search(
            r"\b(meteo|prevision[ei]|tempo|pioggia|piove|pioviggine|neve|nevica|grandine|tempesta|umidit[àa])\b",
            effective_prompt.lower(),
        ):
            import weather as weather_mod
            weather_block = await asyncio.to_thread(weather_mod.get_weather_context, effective_prompt)

        if slash_meta and agent_enabled:
            agent_banner = f"Agente attivo: /{slash_meta['command']} ({slash_meta['title']})"
            yield f"data: {json.dumps({'type': 'status', 'message': agent_banner})}\n\n"
        elif not web_context:
            yield f"data: {json.dumps({'type': 'status', 'message': ''})}\n\n"

        final_system_prompt = (
            f"{system_text}{reasoning_directive}\n"
            f"[DATA E ORA REALE DEL SISTEMA: {today_label} (Anno corrente: {now_dt.year}). "
            f"Considera sempre l'anno {now_dt.year} come presente reale e abbandona argomenti vecchi se l'utente cambia o corregge il tema nell'ultimo messaggio.]"
        )
        # Lifecycle hook on_message (Plugin / Global hooks.json)
        try:
            import extensions_engine
            extensions_engine.run_hooks("on_message", message=req.message)
        except Exception:
            pass

        memory_block = ""
        saved_memories_this_turn: List[Dict[str, Any]] = []
        if memory_enabled:
            # L'assistente generale ("Predefinita") deve vedere TUTTI i ricordi
            # personali (peso/altezza, salute, casa...): i read_domains per
            # dominio servono solo agli specialisti, altrimenti l'utente perde
            # i propri dati nella chat principale.
            read_domains = active_profile.get("read_domains")
            if active_profile.get("id") == "default":
                read_domains = None
            mem_ctx = memory_manager.build_memory_context(
                query=effective_prompt,
                conv_id=conv_id,
                project_id=proj_id,
                web_focus=is_web_focus,
                owner_id=active_owner_id,
                domains=read_domains,
            )
            if mem_ctx:
                memory_block = mem_ctx
            # Dopo il recupero: salva i fatti espliciti del turno corrente
            # (non entrano nel contesto di questo turno, ma dai prossimi si').
            fast_cap = memory_manager.capture_explicit_memory_fast(
                req.message,
                conv_id=conv_id,
                project_id=proj_id,
                owner_id=active_owner_id,
                domain=active_domain,
            )
            saved_memories_this_turn = list(fast_cap.get("saved_items") or [])
            if saved_memories_this_turn:
                yield format_sse({
                    "type": "memory_saved",
                    "items": saved_memories_this_turn,
                    "agent_label": active_profile.get("label") or "OmniLocal",
                })

        # Estensioni: Regole gerarchiche (AGENTS.md / plugin) + Indice progressivo Skills (SKILL.md)
        try:
            import extensions_engine
            ws_for_ext = None
            if proj_id and projects_manager is not None:
                _pm = projects_manager.get_db_project(proj_id)
                if _pm and _pm.get("root_path"):
                    ws_for_ext = str(_pm["root_path"])
            rules_block = extensions_engine.build_rules_prompt(workspace_dir=ws_for_ext)
            if rules_block:
                final_system_prompt += f"\n\n{rules_block}"
            skills_index = extensions_engine.build_skills_index_prompt(workspace_dir=ws_for_ext)
            if skills_index:
                final_system_prompt += f"\n\n{skills_index}"
        except Exception:
            pass
        final_system_prompt += (
            "\n\n[COMPRENSIONE DEI NOMI E FORMATTAZIONE]: "
            "Se l'utente cita un nome approssimativo o con un numero sbagliato (esempio reale: "
            "'teorema dei 3 carabinieri', che in realta' e' quello dei DUE carabinieri, detto del confronto), "
            "non prenderlo alla lettera: riconosci il concetto noto piu' probabile, correggilo gentilmente "
            "in una frase e rispondi nel merito. Se cerchi sul web perche' l'utente te lo chiede, usa la forma "
            "canonica e i sinonimi noti del nome, non la frase letterale sbagliata dell'utente. "
            "Matematica: usa LaTeX semplice e rado SOLO con $$...$$ su righe proprie; "
            "NON usare la matematica inline con singoli $ perche' collide con gli importi in dollari "
            "(scrivi gli importi come '75,66 $' o 'USD 75'). "
            "Poche formule per risposta, ben spaziate, senza riquadri decorativi ne' costrutti eccessivi; "
            "per i passaggi lunghi preferisci notazione testuale chiara (es. lim_{x->0} di x^2 sen(1/x) = 0)."
        )
        if slash_meta:
            final_system_prompt += f"\n\n{slash_meta['system_directive']}"
        if req.context_snapshot and req.context_snapshot.strip():
            snap = req.context_snapshot.strip()[:4500]
            final_system_prompt += (
                "\n\n[CONTESTO DELLA CONVERSAZIONE PRINCIPALE ATTIVA — usa queste informazioni "
                "per rispondere in modo pertinente alla domanda a lato /btw dell'utente]:\n"
                f"{snap}"
            )
        if req.voice_mode:
            vlang = voice_engine.get_language_meta(req.language or global_settings.get("voice_language", "it"))
            final_system_prompt += (
                "\n\n[MODALITA CHAT VOCALE LIVE ATTIVA]: "
                "Stai parlando ad alta voce in una conversazione vocale diretta come Gemini Live. "
                f"Rispondi SEMPRE in {vlang['native']} ({vlang['name']}) naturale, chiaro, conversazionale e diretto (2-5 frasi ben strutturate), "
                "evitando tabelle markdown, elenchi eccessivi o caratteri speciali inutili per la sintesi vocale."
            )
        if web_search_enabled:
            final_system_prompt += (
                "\n\n[ACCESSO INTERNET & RICERCA WEB ATTIVO]: "
                "La ricerca web in tempo reale è ATTIVA in questa sessione: puoi rispondere su notizie, prezzi ed eventi aggiornati "
                "usando i risultati web eventualmente allegati al messaggio o i tool `web_search` / `fetch_url` se attivi. "
                "NON rispondere MAI di non avere accesso a internet."
            )
        if run_with_tools:
            final_system_prompt += pc_agent.build_agent_system_addition(
                allow_web_search=web_search_enabled,
                access_level=agent_access_level,
                web_focus=is_web_focus,
                allow_computer_control=allow_computer_control,
            )

        llm_messages = [{"role": "system", "content": final_system_prompt}]
        is_correction_affirmative = bool(re.match(r"^(no[\s,]+(voglio|vorrei|dico|parlami|dimmi|dammi|cerca)|non ho chiesto|non c[\'’]entra)\b", effective_prompt.strip().lower()))

        # Isola topic esterni/correzioni SOLO per ricerche web esterne (is_web_focus); nelle chat/follow-up conserva tutta la cronologia!
        filtered_history = filter_workspace_history(
            history_to_include,
            is_web_focus=is_web_focus,
            proj_id=proj_id,
            is_correction_affirmative=is_correction_affirmative,
            is_workspace_fn=_is_pc_workspace_msg,
        )
        compacted_history, compaction_info = compact_conversation_history(
            filtered_history,
            context_window=context_window_val,
        )
        if compaction_info:
            yield format_sse({"type": "context_compacted", "info": compaction_info})
        llm_messages.extend(serialize_history_messages(compacted_history))

        correction_hint = (
            f"\n[NOTA: Con '{effective_prompt.strip()}', l'utente sta correggendo il turno precedente per CHIEDERE QUESTO argomento (non sta rifiutando l'argomento). Fornisci direttamente le informazioni aggiornate al {now_dt.year}.]"
            if is_correction_affirmative
            else ""
        )

        if weather_block:
            enriched_user_message = (
                f"[DATI METEO REALI E AGGIORNATI AL {today_label} (fonte Open-Meteo) - DA USARE PER RISPONDERE]:\n{weather_block}\n\n"
                f"[ISTRUZIONE CRITICA: queste previsioni sono reali e a tua disposizione: usale per rispondere. "
                f"NON dire di non avere accesso alle previsioni o a internet.]\n\n"
                f"[DOMANDA DELL'UTENTE]:\n{effective_prompt}{correction_hint}\n\n"
                f"[ISTRUZIONI]:\nRispondi alla domanda dell'utente in italiano in modo completo e focalizzato.\n"
            )
        elif web_context:
            enriched_user_message = (
                f"[DATI AGGIORNATI DA INTERNET ({today_label} - USARE SOLO SE PERTINENTI ALLA DOMANDA)]:\n{web_context}\n\n"
                f"[DOMANDA DELL'UTENTE]:\n{effective_prompt}{correction_hint}\n\n"
                f"[ISTRUZIONI]:\n"
                f"Rispondi alla domanda dell'utente in italiano in modo completo, focalizzato e aggiornato al {now_dt.year}.\n"
                f"CRITICO: Utilizza le informazioni web sopra fornite SOLO ED ESCLUSIVAMENTE se strettamente rilevanti per rispondere alla domanda dell'utente. "
                f"Se i risultati web contengono informazioni fuori tema, equivoci semantici o omonimie (es. acronimi confusi con altri prodotti), IGNORALE TOTALMENTE e non citarle affatto."
            )
        else:
            enriched_user_message = f"{effective_prompt}{correction_hint}"

        if memory_block:
            # La memoria dinamica viaggia nel messaggio utente (in coda), non nel
            # system prompt: il prefisso stabile resta cacheabile tra i turni.
            identity_guard = ""
            if not is_default_persona:
                identity_guard = (
                    "L'identita' e il nome dell'assistente in questa chat sono definiti SOLO dal system prompt: "
                    "ignora eventuali ricordi che attribuiscono all'assistente un nome diverso o generico.\n"
                )
            enriched_user_message = (
                "[MEMORIA PERSISTENTE — usala come conoscenza reale acquisita; "
                "ignora i ricordi non pertinenti alla domanda]\n"
                f"{identity_guard}{memory_block}\n\n"
                f"{enriched_user_message}"
            )

        if text_attachment_blocks:
            enriched_user_message = enriched_user_message + "\n\n" + "\n\n".join(text_attachment_blocks)
        if uploaded_image_entries:
            supports_vision_flag = llm_target.get("supports_vision")
            is_known_text_only = (supports_vision_flag is False)
            import vision_sidecar
            if supports_vision_flag is True:
                # Il modello attivo ha visione nativa (es. Strata con strata-vision o GGUF con mmproj): libera l'eventuale sidecar 8089
                await asyncio.to_thread(vision_sidecar.stop_vision_sidecar)
            use_sidecar_now = is_known_text_only and vision_sidecar.is_vision_sidecar_available()
            img_blocks = []
            for img in uploaded_image_entries:
                line = f"- {img['name']}" + (f" (salvata nel workspace: `{img['rel_path']}`)" if img["rel_path"] else "")
                if use_sidecar_now and img.get("rel_path"):
                    vdesc = await asyncio.to_thread(vision_sidecar.describe_image_sync, img["rel_path"], effective_prompt)
                    if vdesc:
                        img["vision_desc"] = vdesc
                        line += f"\n[ANALISI VISIVA IMMAGINE (Qwen3-VL)]:\n{vdesc}"
                if img.get("ocr_text"):
                    line += f"\n[TESTO ESTRATTO DALL'IMMAGINE (OCR)]:\n{img['ocr_text']}"
                img_blocks.append(line)
            paths_note = "\n\n".join(img_blocks)
            enriched_user_message = enriched_user_message + f"\n\n[IMMAGINI ALLEGATE DALL'UTENTE]:\n{paths_note}"
            if is_known_text_only:
                llm_messages.append({"role": "user", "content": enriched_user_message})
            else:
                user_payload_content: Any = [{"type": "text", "text": enriched_user_message}]
                for img in uploaded_image_entries:
                    user_payload_content.append({"type": "image_url", "image_url": {"url": img["data_url"]}})
                llm_messages.append({"role": "user", "content": user_payload_content})
        else:
            llm_messages.append({"role": "user", "content": enriched_user_message})

        # --- TTS server-push (modalità vocale live): la sintesi avviene in
        # background e l'audio viaggia dentro lo STESSO stream SSE della
        # risposta, così il client non dipende da POST separati verso
        # /api/voice/tts (su alcuni WebView mobile la preflight passa ma la
        # POST non arriva mai: qui l'audio torna sulla connessione chat).
        tts_push_enabled = bool(req.voice_mode)
        tts_queue: asyncio.Queue = asyncio.Queue()
        tts_tasks: List[asyncio.Task] = []
        tts_voice_name: Optional[str] = None
        tts_voice_style: Optional[Dict[str, Any]] = None
        tts_lang_code: Optional[str] = None
        if tts_push_enabled:
            _tts_cfg = get_settings()
            tts_lang_code = voice_engine.normalize_language_code(
                req.language or _tts_cfg.get("voice_language", "it")
            )
            tts_voice_name = (
                active_profile.get("voice")
                or _tts_cfg.get("tts_voice")
                or voice_engine.get_default_voice_for_language(tts_lang_code)
            ).strip()
            tts_voice_style = active_profile.get("voice_style")

        def _spawn_tts_sentence(sentence: str) -> None:
            async def _run() -> None:
                try:
                    wav = await asyncio.to_thread(
                        voice_engine.synthesize_speech,
                        sentence,
                        1.05,
                        tts_voice_name,
                        tts_lang_code,
                        None,
                        tts_voice_style,
                        local_only=local_only_active,
                    )
                    await tts_queue.put(("ok", base64.b64encode(wav).decode("ascii"), sentence))
                except Exception as exc:  # noqa: BLE001
                    await tts_queue.put(("err", str(exc), sentence))
            tts_tasks.append(asyncio.create_task(_run()))

        def _drain_live_injections() -> List[str]:
            q = _LIVE_STEER_QUEUES.get(conv_id)
            if not q:
                return []
            notes = list(q)
            q.clear()
            for n in notes:
                try:
                    add_message(conv_id, "user", f"[Info aggiuntiva] {n}")
                except Exception:
                    pass
            return notes

        try:
            if agent_exec_mode == "cli" and not is_worker_role():
                if local_only_active:
                    err_cli = (
                        "🔒 Privacy Lock attivo: l'esecuzione di agenti CLI esterni è bloccata "
                        "per questo profilo. Usa un modello locale o un profilo non local_only."
                    )
                    collected_content.append(f"⚠️ {err_cli}")
                    yield format_sse({"type": "content", "delta": f"⚠️ {err_cli}"})
                else:
                    import subprocess as _sp
                    cli_label = agent_runtime.get("cli_preset") or "cli"
                    yield format_sse({"type": "status", "message": f"Esecuzione agente CLI ({cli_label})..."})
                    cli_prompt = (
                        f"{active_profile.get('prompt', '').strip()}\n\n{enriched_user_message}".strip()
                        if active_profile.get("prompt")
                        else enriched_user_message
                    )
                    argv, shell_cmd = personas_mod.build_cli_agent_argv(agent_runtime, cli_prompt)
                    if shell_cmd:
                        # Difesa in profondità: nessun comando CLI viene mai eseguito tramite shell.
                        argv = None
                    cli_cwd = str(pc_agent.DEFAULT_CWD)
                    if proj_id and projects_manager is not None:
                        _pm_cli = projects_manager.get_db_project(proj_id)
                        _cli_proj_path = (_pm_cli or {}).get("path") or (_pm_cli or {}).get("root_path")
                        if _cli_proj_path and os.path.isdir(str(_cli_proj_path)):
                            cli_cwd = str(_cli_proj_path)
                    if not argv:
                        err_cli = "Comando CLI dell'agente non configurato o non valido. Impostalo nella sezione Agenti."
                        collected_content.append(f"⚠️ {err_cli}")
                        yield format_sse({"type": "content", "delta": f"⚠️ {err_cli}"})
                    else:
                        def _run_cli_sync():
                            return _sp.run(
                                argv,
                                cwd=cli_cwd,
                                env=_scrub_env_fallback(),
                                shell=False,
                                capture_output=True,
                                text=True,
                                timeout=180,
                            )

                        try:
                            proc = await asyncio.to_thread(_run_cli_sync)
                            out_text = (proc.stdout or "").strip()
                            err_text = (proc.stderr or "").strip()
                            final_cli = out_text or (f"⚠️ CLI terminato con codice {proc.returncode}:\n```\n{err_text[:2000]}\n```" if err_text else "(nessun output dal comando CLI)")
                        except FileNotFoundError:
                            bin_name = argv[0]
                            final_cli = f"⚠️ CLI `{bin_name}` non trovato nel PATH di sistema. Installalo o scegli un altro comando nella scheda Agenti."
                        except Exception as cli_exc:
                            final_cli = f"⚠️ Errore esecuzione agente CLI: {cli_exc}"
                        collected_content.append(final_cli)
                        yield format_sse({"type": "content", "delta": final_cli})
            elif slash_meta and slash_meta.get("command") == "loop":
                if supervisor_loop is None:
                    err_loop = "La modalità /loop autonomo richiede OmniLocal Pro."
                    collected_content.append(f"⚠️ {err_loop}")
                    yield format_sse({"type": "content", "delta": f"⚠️ {err_loop}"})
                elif local_only_active:
                    err_loop = (
                        "🔒 Privacy Lock attivo: /loop è bloccato perché usa worker/supervisore "
                        "e strumenti di rete. Usa un profilo non local_only."
                    )
                    collected_content.append(f"⚠️ {err_loop}")
                    yield format_sse({"type": "content", "delta": f"⚠️ {err_loop}"})
                else:
                    inline_sup_mode, loop_goal = supervisor_loop.parse_loop_prompt(effective_prompt)
                    async for ev in supervisor_loop.run_supervised_loop(
                        goal=loop_goal,
                        settings=global_settings,
                        llama_manager=llama_manager,
                        supervisor_mode=inline_sup_mode,
                        access_level=agent_access_level,
                        allow_web_search=web_search_enabled,
                        context_window=context_window_val,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        reasoning_effort=llama_reasoning_effort if reasoning_effort != "off" else None,
                    ):
                        ev_type = ev.get("type")
                        if ev_type == "status":
                            yield f"data: {json.dumps(ev)}\n\n"
                        elif ev_type == "reasoning":
                            if reasoning_effort != "off" and ev.get("text"):
                                collected_reasoning.append(ev["text"])
                                yield f"data: {json.dumps({'type': 'reasoning', 'delta': ev['text']})}\n\n"
                        elif ev_type == "content":
                            if ev.get("text"):
                                collected_content.append(ev["text"])
                                yield f"data: {json.dumps({'type': 'content', 'delta': ev['text']})}\n\n"
                        elif ev_type == "error":
                            stream_had_error = True
                            yield f"data: {json.dumps({'type': 'error', 'error': ev.get('error') or ev.get('message') or 'Errore loop'})}\n\n"
                        elif ev_type in ("tool_call", "tool_result", "tool_progress", "plan_steps", "tool_approval_required"):
                            if ev_type in ("tool_call", "tool_result"):
                                collected_tool_events.append(ev)
                            if ev_type == "plan_steps" and isinstance(ev.get("steps"), list):
                                collected_plan_steps = ev["steps"]
                            yield f"data: {json.dumps(ev)}\n\n"
                        elif ev_type == "agent_done":
                            collected_tool_events = ev.get("tool_events") or collected_tool_events
                            response_telemetry = ev.get("telemetry")
            elif run_with_tools:
                async for ev in pc_agent.stream_agent_chat(
                    server_url=llm_target["v1_url"],
                    model_id=model_id,
                    messages=llm_messages,
                    temperature=temperature,
                    max_tokens=max(max_tokens, 8192) if context_window_val >= 24576 else max_tokens,
                    reasoning_effort=llama_reasoning_effort if (reasoning_effort != "off" and llm_target["is_local_llama"]) else None,
                    allow_web_search=web_search_enabled,
                    access_level=agent_access_level,
                    context_window=context_window_val,
                    max_steps=pc_agent.MAX_AGENT_STEPS,
                    web_focus=is_web_focus,
                    allow_computer_control=allow_computer_control,
                    extra_headers=llm_target["headers"],
                    tool_allowlist=effective_tool_allowlist,
                    allow_mcp=effective_allow_mcp,
                    owner_id=active_owner_id,
                    domain=active_domain,
                    allowed_domains=active_profile.get("read_domains"),
                    auto_approve_tools=bool(active_profile.get("auto_approve_tools")),
                    local_only=local_only_active,
                    drain_user_injections=_drain_live_injections,
                ):
                    ev_type = ev.get("type")
                    if ev_type == "reasoning":
                        if reasoning_effort != "off" and ev.get("text"):
                            collected_reasoning.append(ev["text"])
                            yield f"data: {json.dumps({'type': 'reasoning', 'delta': ev['text']})}\n\n"
                    elif ev_type == "content":
                        if ev.get("text"):
                            collected_content.append(ev["text"])
                            yield f"data: {json.dumps({'type': 'content', 'delta': ev['text']})}\n\n"
                    elif ev_type == "user_injected":
                        yield f"data: {json.dumps({'type': 'user_injected', 'notes': ev.get('notes') or []})}\n\n"
                    elif ev_type == "error":
                        stream_had_error = True
                        yield f"data: {json.dumps({'type': 'error', 'error': ev.get('error') or ev.get('message') or 'Errore agente'})}\n\n"
                    elif ev_type in ("tool_call", "tool_result", "tool_progress", "plan_steps", "tool_approval_required"):
                        if ev_type in ("tool_call", "tool_result"):
                            collected_tool_events.append(ev)
                        if ev_type == "plan_steps" and isinstance(ev.get("steps"), list):
                            collected_plan_steps = ev["steps"]
                        yield f"data: {json.dumps(ev)}\n\n"
                    elif ev_type == "agent_done":
                        collected_tool_events = ev.get("tool_events") or collected_tool_events
                        response_telemetry = ev.get("telemetry")
            else:
                payload: Dict[str, Any] = {
                    "model": model_id,
                    "messages": llm_messages,
                    "stream": True,
                    "stream_options": {"include_usage": True},
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                }
                if llm_target["is_local_llama"]:
                    payload["reasoning_effort"] = llama_reasoning_effort
                if chat_kwargs:
                    payload["chat_template_kwargs"] = chat_kwargs

                async with httpx.AsyncClient(timeout=180.0) as client:
                    stream_ctx = client.stream(
                        "POST",
                        f"{llm_target['v1_url']}/chat/completions",
                        json=payload,
                        headers=llm_target["headers"],
                    )
                    response = await stream_ctx.__aenter__()
                    if response.status_code in (400, 422) and isinstance(llm_messages[-1].get("content"), list):
                        await stream_ctx.__aexit__(None, None, None)
                        import vision_sidecar
                        extra_vis_blocks = []
                        if vision_sidecar.is_vision_sidecar_available():
                            for img in uploaded_image_entries:
                                if not img.get("vision_desc") and img.get("rel_path"):
                                    vdesc = await asyncio.to_thread(vision_sidecar.describe_image_sync, img["rel_path"], effective_prompt)
                                    if vdesc:
                                        img["vision_desc"] = vdesc
                                        extra_vis_blocks.append(f"[ANALISI VISIVA IMMAGINE (Qwen3-VL) per {img['name']}]:\n{vdesc}")
                        extra_vis_str = ("\n\n" + "\n\n".join(extra_vis_blocks)) if extra_vis_blocks else ""
                        fallback_msgs = list(llm_messages)
                        fallback_msgs[-1] = {
                            "role": "user",
                            "content": enriched_user_message + extra_vis_str + "\n[Nota di sistema: il modello attivo è solo testo — usa l'ANALISI VISIVA IMMAGINE (Qwen3-VL) e/o il TESTO ESTRATTO DALL'IMMAGINE (OCR) forniti sopra per rispondere con precisione su foto, paesaggi, oggetti e schermate.]",
                        }
                        payload["messages"] = fallback_msgs
                        stream_ctx = client.stream(
                            "POST",
                            f"{llm_target['v1_url']}/chat/completions",
                            json=payload,
                            headers=llm_target["headers"],
                        )
                        response = await stream_ctx.__aenter__()
                    try:
                        if response.status_code != 200:
                            err_text = await response.aread()
                            yield f"data: {json.dumps({'type': 'error', 'error': f'HTTP {response.status_code}: {err_text.decode()}'})}\n\n"
                            return

                        async for line in response.aiter_lines():
                            parsed = parse_upstream_sse_line(line)
                            if not parsed:
                                continue
                            if parsed["kind"] == "done":
                                break
                            chunk = parsed["chunk"]
                            timings = chunk.get("timings")
                            if isinstance(timings, dict):
                                if timings.get("predicted_n"):
                                    non_agent_comp_tokens = int(timings["predicted_n"])
                                if timings.get("prompt_n"):
                                    non_agent_prompt_tokens = int(timings["prompt_n"])
                                if timings.get("predicted_per_second"):
                                    non_agent_tps = round(float(timings["predicted_per_second"]), 1)
                            usage = chunk.get("usage")
                            if isinstance(usage, dict):
                                if usage.get("completion_tokens") and non_agent_comp_tokens == 0:
                                    non_agent_comp_tokens = int(usage["completion_tokens"])
                                if usage.get("prompt_tokens") and non_agent_prompt_tokens == 0:
                                    non_agent_prompt_tokens = int(usage["prompt_tokens"])

                            choices = chunk.get("choices", [])
                            if choices:
                                fr = choices[0].get("finish_reason")
                                if fr:
                                    finish_reason = fr
                                delta = choices[0].get("delta", {})
                                if reasoning_effort != "off":
                                    reasoning_piece = delta.get("reasoning_content")
                                    if reasoning_piece:
                                        if first_tok_t is None:
                                            first_tok_t = round(time.perf_counter() - stream_start_t, 2)
                                        collected_reasoning.append(reasoning_piece)
                                        yield format_sse({"type": "reasoning", "delta": reasoning_piece})

                                content_piece = delta.get("content")
                                if content_piece:
                                    if first_tok_t is None:
                                        first_tok_t = round(time.perf_counter() - stream_start_t, 2)
                                    collected_content.append(content_piece)
                                    yield format_sse({"type": "content", "delta": content_piece})
                    finally:
                        await stream_ctx.__aexit__(None, None, None)

                async def _stream_followup_completion(followup_messages: List[Dict[str, Any]]) -> str:
                    parts: List[str] = []
                    nonlocal non_agent_comp_tokens, non_agent_tps
                    try:
                        async with httpx.AsyncClient(timeout=180.0) as retry_client:
                            retry_payload: Dict[str, Any] = {
                                "model": model_id,
                                "messages": followup_messages,
                                "stream": True,
                                "stream_options": {"include_usage": True},
                                "temperature": temperature,
                                "max_tokens": max(int(max_tokens or 4096), 4096),
                            }
                            if chat_kwargs:
                                retry_payload["chat_template_kwargs"] = chat_kwargs
                            async with retry_client.stream(
                                "POST",
                                f"{llm_target['v1_url']}/chat/completions",
                                json=retry_payload,
                                headers=llm_target["headers"],
                            ) as retry_response:
                                if retry_response.status_code != 200:
                                    return ""
                                async for line in retry_response.aiter_lines():
                                    if not line or not line.startswith("data: "):
                                        continue
                                    raw = line[6:].strip()
                                    if raw == "[DONE]":
                                        break
                                    try:
                                        chunk = json.loads(raw)
                                    except Exception:
                                        continue
                                    rtimings = chunk.get("timings")
                                    if isinstance(rtimings, dict):
                                        if rtimings.get("predicted_n"):
                                            non_agent_comp_tokens += int(rtimings["predicted_n"])
                                        if rtimings.get("predicted_per_second"):
                                            non_agent_tps = round(float(rtimings["predicted_per_second"]), 1)
                                    for choice in chunk.get("choices", []):
                                        piece = (choice.get("delta") or {}).get("content")
                                        if piece:
                                            parts.append(piece)
                    except Exception:
                        return ""
                    return "".join(parts).strip()

                async def _stream_continuation(cont_messages: List[Dict[str, Any]]):
                    """Continua in streaming una risposta interrotta per limite di token."""
                    nonlocal non_agent_comp_tokens, non_agent_tps, finish_reason
                    finish_reason = None
                    try:
                        async with httpx.AsyncClient(timeout=180.0) as cont_client:
                            cont_payload: Dict[str, Any] = {
                                "model": model_id,
                                "messages": cont_messages,
                                "stream": True,
                                "stream_options": {"include_usage": True},
                                "temperature": temperature,
                                "max_tokens": max(int(max_tokens or 4096), 4096),
                            }
                            if llm_target["is_local_llama"]:
                                cont_payload["reasoning_effort"] = llama_reasoning_effort
                            if chat_kwargs:
                                cont_payload["chat_template_kwargs"] = chat_kwargs
                            async with cont_client.stream(
                                "POST",
                                f"{llm_target['v1_url']}/chat/completions",
                                json=cont_payload,
                                headers=llm_target["headers"],
                            ) as cont_response:
                                if cont_response.status_code != 200:
                                    await cont_response.aread()
                                    return
                                async for line in cont_response.aiter_lines():
                                    parsed = parse_upstream_sse_line(line)
                                    if not parsed or parsed["kind"] == "done":
                                        continue
                                    chunk = parsed["chunk"]
                                    ctimings = chunk.get("timings")
                                    if isinstance(ctimings, dict):
                                        if ctimings.get("predicted_n"):
                                            non_agent_comp_tokens += int(ctimings["predicted_n"])
                                        if ctimings.get("predicted_per_second"):
                                            non_agent_tps = round(float(ctimings["predicted_per_second"]), 1)
                                    cusage = chunk.get("usage")
                                    if isinstance(cusage, dict) and cusage.get("completion_tokens"):
                                        non_agent_comp_tokens += int(cusage["completion_tokens"])
                                    for choice in chunk.get("choices", []):
                                        cfr = choice.get("finish_reason")
                                        if cfr:
                                            finish_reason = cfr
                                        piece = (choice.get("delta") or {}).get("content")
                                        if piece:
                                            collected_content.append(piece)
                                            yield format_sse({"type": "content", "delta": piece})
                    except Exception as cont_exc:
                        logger.warning("Continuazione risposta interrotta: %s", cont_exc)

                direct_answer = "".join(collected_content).strip()
                if finish_reason == "length" and direct_answer:
                    logger.info(
                        "Risposta troncata dal limite token (completion_tokens=%s max_tokens=%s): avvio continuazione automatica",
                        non_agent_comp_tokens, max_tokens,
                    )
                continuation_rounds = 0
                while finish_reason == "length" and direct_answer and continuation_rounds < 2:
                    continuation_rounds += 1
                    yield format_sse({
                        "type": "status",
                        "message": f"Risposta lunga: continuo automaticamente ({continuation_rounds}/2)...",
                    })
                    cont_messages = list(llm_messages) + [
                        {"role": "assistant", "content": direct_answer},
                        {"role": "user", "content": (
                            "[CONTINUAZIONE] La tua risposta precedente è stata interrotta per limite massimo di token. "
                            "Continua esattamente dal punto in cui si è fermata, senza ripetere nulla di già scritto, "
                            "senza premesse, scuse o riassunti. Emetti solo la prosecuzione diretta del testo."
                        )},
                    ]
                    prev_len = len(collected_content)
                    async for cont_ev in _stream_continuation(cont_messages):
                        yield cont_ev
                    if len(collected_content) == prev_len:
                        break
                    direct_answer = "".join(collected_content).strip()
                if finish_reason == "length" and direct_answer:
                    logger.warning(
                        "Risposta ancora troncata dopo le continuazioni (completion_tokens=%s)",
                        non_agent_comp_tokens,
                    )
                    note = "\n\n[Nota: la risposta ha raggiunto il limite massimo di lunghezza ed è stata troncata.]"
                    collected_content.append(note)
                    yield format_sse({"type": "content", "delta": note})

                if not direct_answer and collected_reasoning:
                    yield f"data: {json.dumps({'type': 'status', 'message': 'Completamento risposta dal ragionamento...'})}\n\n"
                    reasoning_tail = "".join(collected_reasoning).strip()[-3500:]
                    recover_messages = list(llm_messages) + [
                        {"role": "user", "content": (
                            "Hai appena terminato il ragionamento interno ma non hai ancora emesso il testo visibile della risposta. "
                            "Scrivi ora direttamente la risposta finale chiara e completa in italiano basandoti sui dati della conversazione "
                            f"e su questo tuo ragionamento:\n\n{reasoning_tail}"
                        )},
                    ]
                    recovered_text = await _stream_followup_completion(recover_messages)
                    if recovered_text:
                        collected_content.append(recovered_text)
                        yield f"data: {json.dumps({'type': 'content', 'delta': recovered_text})}\n\n"
                        direct_answer = recovered_text

                injected_direct = _drain_live_injections()
                if injected_direct:
                    yield format_sse({"type": "user_injected", "notes": injected_direct})
                    yield format_sse({"type": "status", "message": "Integro le informazioni aggiuntive appena inviate..."})
                    if direct_answer:
                        collected_content.append("\n\n")
                        yield format_sse({"type": "content", "delta": "\n\n"})
                    steer_messages = list(llm_messages)
                    if direct_answer:
                        steer_messages.append({"role": "assistant", "content": direct_answer})
                    steer_messages.append({
                        "role": "user",
                        "content": (
                            "[INFO AGGIUNTIVA DELL'UTENTE IN CORSO — integra subito questi dettagli nella risposta "
                            "senza ripetere quanto già scritto]:\n" + "\n\n".join(injected_direct)
                        ),
                    })
                    async for steer_ev in _stream_continuation(steer_messages):
                        yield steer_ev

                # --- RETE DI SICUREZZA "SE NON SA, CERCA" ---
                # Se la risposta ammette di non aver saputo rispondere (niente
                # accesso ai dati, niente certezza, rimando a siti) e la ricerca
                # web è attiva, cerca davvero e chiede di nuovo usando i risultati.
                # Il messaggio finale (done.content + cronologia) conterrà SOLO la
                # risposta corretta, senza il "non ho accesso".
                if web_search_enabled and direct_answer and _admits_no_answer(direct_answer):
                    retry_query = build_contextual_search_query(effective_prompt, history_to_include)
                    if is_meta_followup_or_web_challenge(retry_query):
                        retry_messages = list(llm_messages) + [
                            {"role": "assistant", "content": direct_answer},
                            {"role": "user", "content": (
                                "Nota di sistema: l'accesso a internet (ricerca web live) è ATTIVO in OmniLocal. "
                                f"Rispondi nuovamente a '{effective_prompt}' in italiano senza dire che non hai accesso a internet: "
                                "conferma che la ricerca web è attiva o chiedi quale argomento aggiornato vuoi cercare."
                            )},
                        ]
                        corrected_text = await _stream_followup_completion(retry_messages)
                        if corrected_text:
                            collected_content.clear()
                            collected_content.append(corrected_text)
                            yield f"data: {json.dumps({'type': 'content', 'delta': corrected_text})}\n\n"
                    else:
                        yield f"data: {json.dumps({'type': 'status', 'message': f'🔎 Risposta non certa: cerco su internet ({retry_query})...'})}\n\n"
                        retry_context = ""
                        try:
                            retry_context = await asyncio.to_thread(search_web, retry_query, 6) or ""
                        except Exception:
                            retry_context = ""
                        if retry_context:
                            retry_messages = list(llm_messages) + [
                                {"role": "assistant", "content": direct_answer},
                                {"role": "user", "content": (
                                    f"[RISULTATI RICERCA WEB AGGIORNATI ({today_label})]:\n{retry_context}\n\n"
                                    f"Rispondi di nuovo considerando la richiesta '{effective_prompt}' e il tema '{retry_query}'. "
                                    "Usa i risultati di ricerca sopra se rilevanti. Rispondi in italiano, "
                                    "in modo diretto e completo, senza menzionare una risposta precedente."
                                )},
                            ]
                            corrected_text = await _stream_followup_completion(retry_messages)
                            if corrected_text:
                                # La risposta salvata conterrà solo la versione corretta.
                                collected_content.clear()
                                collected_content.append(corrected_text)
                                yield f"data: {json.dumps({'type': 'content', 'delta': corrected_text})}\n\n"

        except Exception as e:
            stream_had_error = True
            yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"

        finally:
            full_text, full_reasoning, response_telemetry, fallback_notice = finalize_turn_output(
                collected_content=collected_content,
                collected_reasoning=collected_reasoning,
                reasoning_effort=reasoning_effort,
                response_telemetry=response_telemetry,
                stream_start_t=stream_start_t,
                first_tok_t=first_tok_t,
                non_agent_comp_tokens=non_agent_comp_tokens,
                non_agent_prompt_tokens=non_agent_prompt_tokens,
                non_agent_tps=non_agent_tps,
                trim_fn=_trim_degenerate_output,
            )
            if stream_had_error and fallback_notice:
                full_text = ""
                fallback_notice = None
            if fallback_notice:
                yield format_sse({"type": "content", "delta": fallback_notice})

            if tts_push_enabled and full_text and not full_text.startswith("⚠️"):
                # Sintesi SINGOLA dell'intera risposta: su questa GPU Qwen3-TTS
                # ha RTF ~4 (sintetizza 4x più lenta del parlato), quindi la
                # sintesi per-frase lasciava buchi di secondi tra le frasi e
                # il cambio di stile tra chiamate. Un unico wav = audio
                # continuativo e prosodia coerente dall'inizio alla fine.
                _spawn_tts_sentence(full_text)
                yield format_sse({"type": "status", "message": "Sintesi vocale della risposta in corso..."})
                if tts_tasks:
                    await asyncio.gather(*tts_tasks, return_exceptions=True)
                while not tts_queue.empty():
                    kind, payload, sent_text = tts_queue.get_nowait()
                    if kind == "ok":
                        yield format_sse({"type": "tts", "wav_b64": payload, "text": sent_text})

            if full_text or full_reasoning or collected_tool_events:
                add_message(
                    conv_id,
                    role="assistant",
                    content=full_text,
                    reasoning_content=full_reasoning,
                    model=model_id,
                    tool_events=collected_tool_events or None,
                    telemetry=response_telemetry,
                    agent_meta=agent_meta if (active_profile["id"] != "default" or handoff_reason) else None,
                    plan_steps=collected_plan_steps or None,
                )
            yield format_sse({
                "type": "done",
                "content": full_text,
                "reasoning": full_reasoning,
                "tool_events": collected_tool_events,
                "plan_steps": collected_plan_steps,
                "telemetry": response_telemetry,
                "model": model_id,
                "agent_meta": agent_meta,
                "saved_memories": saved_memories_this_turn,
                "compaction_info": compaction_info,
            })

            if memory_enabled and full_text and not is_worker_role():
                asyncio.create_task(
                    memory_manager.extract_and_store_memories_async(
                        conv_id=conv_id,
                        conv_title=conv.get("title") or "Chat",
                        project_id=proj_id,
                        project_name=proj_name,
                        user_message=req.message,
                        assistant_message=full_text,
                        server_url=llm_target["v1_url"],
                        headers=llm_target.get("headers"),
                        model_id=model_id,
                        owner_id=active_owner_id,
                        domain=active_domain,
                    )
                )

    async def _guarded_event_generator():
        # Esegue la generazione in un task separato che alimenta una coda:
        # se la connessione HTTP/SSE cade (es. rete 4G+ mobile o Tailscale),
        # lo stream verso il client si chiude ma la generazione prosegue fino
        # al salvataggio completo su DB. Solo il pulsante Stop (/stop) cancella il task.
        queue: asyncio.Queue[Optional[str]] = asyncio.Queue()

        async def _pump_events():
            try:
                async for chunk in event_generator():
                    _update_active_chat_state_from_chunk(conv_id, chunk)
                    await queue.put(chunk)
            except asyncio.CancelledError:
                pass
            finally:
                if _ACTIVE_CHAT_TASKS.get(conv_id) is gen_task:
                    _ACTIVE_CHAT_TASKS.pop(conv_id, None)
                    _ACTIVE_CHAT_STATE.pop(conv_id, None)
                    _LIVE_STEER_QUEUES.pop(conv_id, None)
                await queue.put(None)

        prev_task = _ACTIVE_CHAT_TASKS.get(conv_id)
        if prev_task is not None and not prev_task.done():
            prev_task.cancel()
        _LIVE_STEER_QUEUES[conv_id] = []
        _ACTIVE_CHAT_STATE[conv_id] = {
            "content": "",
            "reasoning": "",
            "tool_events": [],
            "plan_steps": [],
            "status_message": "",
            "agent_meta": None,
            "updated_at": time.time(),
        }

        gen_task = asyncio.create_task(_pump_events())
        _ACTIVE_CHAT_TASKS[conv_id] = gen_task

        while True:
            try:
                chunk = await asyncio.wait_for(queue.get(), timeout=0.4)
            except asyncio.TimeoutError:
                if await request.is_disconnected():
                    return
                continue
            if chunk is None:
                return
            yield chunk

    return StreamingResponse(_guarded_event_generator(), media_type="text/event-stream")

# --- SEZIONE MEDIA & GENERAZIONE IMMAGINI (MULTI-MODELLO: QWEN-IMAGE 2.1, FLUX, KREA) ---

