"""Router Fase 6: agenti personalizzati (CRUD, esecuzione on-demand, storico)."""
import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

import agent_runner
import database
import personas as personas_mod
from agent_scheduler import VALID_SCHEDULES

router = APIRouter()


class AgentCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    purpose: str = Field("", max_length=2000)
    tasks: List[str] = Field(default_factory=list)
    schedule: str = "off"
    schedule_time: str = "08:00"
    schedule_day: int = 1
    access_level: str = "standard"
    voice: str = Field("", max_length=80)
    auto_approve: bool = False
    local_only: bool = False
    runtime: Optional[Dict[str, Any]] = None


class AgentUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=80)
    purpose: Optional[str] = Field(None, max_length=2000)
    tasks: Optional[List[str]] = None
    schedule: Optional[str] = None
    schedule_time: Optional[str] = None
    schedule_day: Optional[int] = None
    enabled: Optional[bool] = None
    access_level: Optional[str] = None
    voice: Optional[str] = Field(None, max_length=80)
    auto_approve: Optional[bool] = None
    local_only: Optional[bool] = None
    runtime: Optional[Dict[str, Any]] = None


def _validate_voice(voice: str) -> None:
    """Accetta solo voci presenti nel catalogo TTS (o stringa vuota = default globale)."""
    v = (voice or "").strip()
    if not v:
        return
    import voice_engine
    if not voice_engine.is_known_voice_id(v):
        raise HTTPException(400, f"voce sconosciuta: {v}")


def _validate_payload(req: AgentCreateRequest) -> None:
    if req.schedule not in VALID_SCHEDULES:
        raise HTTPException(400, f"schedule non valida: {req.schedule}")
    if req.access_level not in ("sandbox", "standard", "full"):
        raise HTTPException(400, f"access_level non valido: {req.access_level}")
    try:
        h, m = req.schedule_time.split(":")
        if not (0 <= int(h) <= 23 and 0 <= int(m) <= 59):
            raise ValueError()
    except Exception:
        raise HTTPException(400, "schedule_time deve essere HH:MM")
    if not (0 <= int(req.schedule_day) <= 6):
        raise HTTPException(400, "schedule_day deve essere 0-6 (0=lunedì)")


@router.get("/api/agents")
def list_agents() -> List[Dict[str, Any]]:
    return database.list_custom_agents()


@router.post("/api/agents")
def create_agent(req: AgentCreateRequest) -> Dict[str, Any]:
    clean_name = req.name.strip()
    if not clean_name:
        raise HTTPException(400, "il nome dell'agente non può essere vuoto")
    _validate_payload(req)
    _validate_voice(req.voice)
    tasks = [t.strip() for t in req.tasks if t.strip()][:20]
    rt_json = json.dumps(personas_mod.normalize_runtime_config(req.runtime), ensure_ascii=False) if req.runtime is not None else ""
    return database.create_custom_agent(
        name=clean_name,
        purpose=req.purpose.strip(),
        tasks=tasks,
        schedule=req.schedule,
        schedule_time=req.schedule_time,
        schedule_day=req.schedule_day,
        access_level=req.access_level,
        voice=(req.voice or "").strip(),
        auto_approve=bool(req.auto_approve),
        runtime_config=rt_json,
        local_only=bool(req.local_only),
    )


@router.get("/api/agents/runs")
def list_runs(agent_id: Optional[str] = None, limit: int = 30) -> List[Dict[str, Any]]:
    limit = max(1, min(int(limit), 100))
    return database.list_agent_runs(agent_id=agent_id, limit=limit)


@router.delete("/api/agents/runs/{run_id}")
def delete_run(run_id: str) -> Dict[str, Any]:
    if not database.delete_agent_run(run_id):
        raise HTTPException(404, "esecuzione non trovata")
    return {"ok": True}


@router.delete("/api/agents/runs")
def clear_runs(agent_id: Optional[str] = None) -> Dict[str, Any]:
    deleted = database.clear_agent_runs(agent_id=agent_id)
    return {"ok": True, "deleted": deleted}


@router.get("/api/agents/interactions")
def list_interactions(agent_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
    """Storico delle consultazioni tra agenti (da_agent -> a_agent)."""
    limit = max(1, min(int(limit), 100))
    return database.list_agent_interactions(agent_id=agent_id, limit=limit)


@router.get("/api/agents/notifications")
def get_agent_notifications() -> Dict[str, Any]:
    """Riepilogo leggero per pallini non letti e notifiche push/locali di fine run."""
    agents = database.list_custom_agents()
    name_by_id = {str(a["id"]): str(a.get("name") or "Agente") for a in agents}
    unread_by_agent = {
        str(a["id"]): int(a.get("unread_count") or 0)
        for a in agents
        if int(a.get("unread_count") or 0) > 0
    }
    runs = database.list_agent_runs(limit=15)
    recent_runs = []
    for r in runs:
        if r.get("status") not in ("ok", "error") or not r.get("finished_at"):
            continue
        raw_out = str(r.get("output") or "").replace("#", "").replace("*", "").strip()
        preview = " ".join(raw_out.split())[:180]
        recent_runs.append({
            "id": r["id"],
            "agent_id": r["agent_id"],
            "agent_name": name_by_id.get(str(r["agent_id"]), "Agente"),
            "status": r["status"],
            "trigger": r.get("trigger") or "manual",
            "finished_at": r["finished_at"],
            "preview": preview,
        })
    return {
        "total_unread": sum(unread_by_agent.values()),
        "unread_by_agent": unread_by_agent,
        "recent_runs": recent_runs,
    }


@router.get("/api/agents/{agent_id}")
def get_agent(agent_id: str) -> Dict[str, Any]:
    agent = database.get_custom_agent(agent_id)
    if not agent:
        raise HTTPException(404, "agente non trovato")
    return agent


@router.put("/api/agents/{agent_id}")
def update_agent(agent_id: str, req: AgentUpdateRequest) -> Dict[str, Any]:
    agent = database.get_custom_agent(agent_id)
    if not agent:
        raise HTTPException(404, "agente non trovato")
    fields: Dict[str, Any] = {}
    data = req.model_dump(exclude_none=True)
    if "schedule" in data and data["schedule"] not in VALID_SCHEDULES:
        raise HTTPException(400, f"schedule non valida: {data['schedule']}")
    if "access_level" in data and data["access_level"] not in ("sandbox", "standard", "full"):
        raise HTTPException(400, f"access_level non valido: {data['access_level']}")
    if "schedule_time" in data:
        try:
            h, m = str(data["schedule_time"]).split(":")
            if not (0 <= int(h) <= 23 and 0 <= int(m) <= 59):
                raise ValueError()
        except Exception:
            raise HTTPException(400, "schedule_time deve essere HH:MM")
    if "schedule_day" in data and not (0 <= int(data["schedule_day"]) <= 6):
        raise HTTPException(400, "schedule_day deve essere 0-6")
    if "voice" in data:
        _validate_voice(str(data["voice"]))
    if "tasks" in data:
        data["tasks"] = [str(t).strip() for t in (data["tasks"] or []) if str(t).strip()][:20]
    if "name" in data:
        clean_name = str(data["name"]).strip()
        if not clean_name:
            raise HTTPException(400, "il nome dell'agente non può essere vuoto")
        data["name"] = clean_name
    if "enabled" in data:
        data["enabled"] = bool(data["enabled"])
    if "local_only" in data:
        data["local_only"] = bool(data["local_only"])
    if "runtime" in data:
        rt_norm = personas_mod.normalize_runtime_config(data.pop("runtime"))
        data["runtime_config"] = json.dumps(rt_norm, ensure_ascii=False)
    if data:
        database.update_custom_agent(agent_id, data)
    updated = database.get_custom_agent(agent_id)
    if not updated:
        raise HTTPException(404, "agente non trovato")
    return updated


@router.delete("/api/agents/{agent_id}")
def delete_agent(agent_id: str) -> Dict[str, Any]:
    if not database.delete_custom_agent(agent_id):
        raise HTTPException(404, "agente non trovato")
    return {"ok": True}


@router.post("/api/agents/{agent_id}/run")
async def run_agent(agent_id: str) -> Dict[str, Any]:
    agent = database.get_custom_agent(agent_id)
    if not agent:
        raise HTTPException(404, "agente non trovato")
    return await agent_runner.run_custom_agent(agent_id, trigger="manual")


# ---------------------------------------------------------------------------
# Fase 6b: chat personale con l'agente
# ---------------------------------------------------------------------------

class AgentChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=8000)


@router.get("/api/agents/{agent_id}/messages")
def list_agent_messages(agent_id: str, limit: int = 100) -> List[Dict[str, Any]]:
    if not database.get_custom_agent(agent_id):
        raise HTTPException(404, "agente non trovato")
    database.mark_agent_read(agent_id)
    return database.list_agent_messages(agent_id, limit=max(1, min(int(limit), 200)))


@router.post("/api/agents/{agent_id}/read")
def mark_agent_read(agent_id: str) -> Dict[str, Any]:
    if not database.get_custom_agent(agent_id):
        raise HTTPException(404, "agente non trovato")
    database.mark_agent_read(agent_id)
    return {"ok": True}


@router.post("/api/agents/{agent_id}/chat")
async def chat_with_agent(agent_id: str, req: AgentChatRequest) -> Dict[str, Any]:
    if not database.get_custom_agent(agent_id):
        raise HTTPException(404, "agente non trovato")
    result = await agent_runner.chat_with_agent(agent_id, req.message)
    if not result.get("ok"):
        raise HTTPException(502, result.get("error") or "errore chat")
    return result


@router.delete("/api/agents/{agent_id}/messages")
def clear_agent_messages(agent_id: str) -> Dict[str, Any]:
    if not database.get_custom_agent(agent_id):
        raise HTTPException(404, "agente non trovato")
    database.clear_agent_messages(agent_id)
    return {"ok": True}