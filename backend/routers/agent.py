"""Router: agente PC (capability, comandi, task in background) e loop supervisore."""
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import pc_agent
import supervisor_loop
import tool_approval
from database import get_settings
from worker_security import is_worker_role

router = APIRouter()

@router.get("/api/agent/capabilities")
def api_get_agent_capabilities():
    settings = get_settings()
    shell_info = pc_agent.get_host_shell_info()
    return {
        "os": shell_info["os"],
        "release": shell_info["release"],
        "arch": shell_info["arch"],
        "shell": shell_info["shell"],
        "workspace_root": str(pc_agent.DEFAULT_CWD),
        "home_dir": str(Path.home()),
        "agent_mode": settings.get("agent_mode", "off"),
        "agent_access_level": settings.get("agent_access_level", "sandbox"),
        "worker_blocked": is_worker_role(),
        "tools": [t["function"]["name"] for t in pc_agent.AGENT_TOOLS],
        "commands": pc_agent.get_slash_commands(),
    }

@router.get("/api/agent/commands")
def api_get_agent_commands():
    return {"commands": pc_agent.get_slash_commands()}


@router.get("/api/agent/tasks")
def api_get_agent_tasks():
    return {"tasks": pc_agent.list_background_tasks()}


@router.post("/api/agent/tasks/{task_id}/kill")
def api_kill_agent_task(task_id: str):
    try:
        return {"success": True, "task": pc_agent.kill_background_task(task_id)}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/api/agent/widget/launch")
def api_launch_pc_widget():
    """Avvia (o riattiva) il widget desktop OmniLocal PC Agent."""
    import pc_agent_widget

    visible = pc_agent_widget.widget_visible_in_current_session()
    started = pc_agent_widget.ensure_widget_running() if visible else False
    running = bool(pc_agent_widget.widget_is_running())
    conv_id = None
    try:
        conv_id, _ = pc_agent_widget.ensure_widget_conversation()
    except Exception:
        conv_id = None
    message = "" if visible else "Widget desktop non visibile in questa sessione: apro la chat Agente PC."
    return {
        "success": True,
        "started": bool(started),
        "running": running,
        "visible": bool(visible),
        "conv_id": conv_id,
        "message": message,
    }


@router.post("/api/agent/computer/stop")
def api_stop_computer_control():
    """Ferma subito il task computer_control attivo (pulsante Stop della chat)."""
    import pc_computer_agent

    pc_computer_agent.request_stop()
    return {"success": True, "task_running": pc_computer_agent.is_task_running()}


class ApprovalDecisionRequest(BaseModel):
    approve: bool = True
    session: bool = False


@router.post("/api/agent/approve/{call_id}")
def api_agent_approve(call_id: str, req: ApprovalDecisionRequest):
    """Human-in-the-loop: approva o nega un tool mutativo in attesa (spec Fase 1.1)."""
    ok = tool_approval.resolve(call_id, approve=req.approve, session=req.session)
    if not ok:
        raise HTTPException(status_code=404, detail="Richiesta di approvazione non trovata o già risolta")
    return {"success": True, "call_id": call_id, "decision": "approve" if req.approve else "deny"}


@router.get("/api/agent/approvals/pending")
def api_agent_pending_approvals():
    return {"pending": tool_approval.pending_requests()}


@router.post("/api/agent/approvals/clear-session")
def api_agent_clear_session_approvals():
    tool_approval.clear_session_approvals()
    return {"success": True}


class LoopReplyRequest(BaseModel):
    help_id: str = "H1"
    reply_text: str
    loop_id: Optional[str] = None


@router.get("/api/loop/latest")
def api_get_latest_loop(loop_id: Optional[str] = None):
    return supervisor_loop.get_latest_loop_snapshot(loop_id=loop_id)


@router.post("/api/loop/reply")
def api_submit_loop_reply(req: LoopReplyRequest):
    try:
        return supervisor_loop.submit_loop_reply(
            help_id=req.help_id,
            reply_text=req.reply_text,
            loop_id=req.loop_id,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


