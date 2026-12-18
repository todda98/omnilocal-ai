"""Human-in-the-loop: approvazione dei tool mutativi (spec Fase 1.1 — sicurezza).

Prima di eseguire tool mutativi (run_command, delegate_subagent, scrittura o
cancellazione file fuori da `scratch/`) l'agente emette sull'SSE della chat un
evento `tool_approval_required` e attende una decisione su
`POST /api/agent/approve/{call_id}`. Se l'approvazione non arriva entro
APPROVAL_TIMEOUT_SEC la chiamata viene NEGATA (fail-closed).

L'utente può scegliere "Approva per questa sessione": in tal caso lo stesso
tool non richiederà più conferma. Le approvazioni di sessione sono persistenti
(sopravvivono al riavvio del server) e si azzerano con
`clear_session_approvals()`.
"""
import asyncio
import secrets
import time
from typing import Any, Dict, List, Set

import database

APPROVAL_TIMEOUT_SEC = 600

_PENDING: Dict[str, Dict[str, Any]] = {}
_SESSION_APPROVED: Set[str] = set()

_PERSIST_TABLE = "tool_session_approvals"


def _ensure_table(conn) -> None:
    conn.execute(
        f"CREATE TABLE IF NOT EXISTS {_PERSIST_TABLE} ("
        "tool TEXT PRIMARY KEY, approved_at TEXT NOT NULL)"
    )


def _load_persistent_approvals() -> None:
    """Ricarica le approvazioni di sessione survive al riavvio del server."""
    try:
        with database.get_connection() as conn:
            _ensure_table(conn)
            conn.commit()
            rows = conn.execute(f"SELECT tool FROM {_PERSIST_TABLE}").fetchall()
        for row in rows:
            _SESSION_APPROVED.add(str(row[0]))
    except Exception:
        pass


def _persist_session_approval(tool: str) -> None:
    try:
        with database.get_connection() as conn:
            _ensure_table(conn)
            conn.execute(
                f"INSERT OR REPLACE INTO {_PERSIST_TABLE} (tool, approved_at) VALUES (?, ?)",
                (tool, time.strftime("%Y-%m-%dT%H:%M:%S")),
            )
            conn.commit()
    except Exception:
        pass


def session_approved(tool: str) -> bool:
    return tool in _SESSION_APPROVED


def mark_session_approved(tool: str) -> None:
    _SESSION_APPROVED.add(tool)
    _persist_session_approval(tool)


def clear_session_approvals() -> None:
    _SESSION_APPROVED.clear()
    try:
        with database.get_connection() as conn:
            _ensure_table(conn)
            conn.execute(f"DELETE FROM {_PERSIST_TABLE}")
            conn.commit()
    except Exception:
        pass


_load_persistent_approvals()


def create_request(tool: str, args: Dict[str, Any], ref_id: str = "") -> str:
    """Registra una richiesta di approvazione in attesa e restituisce il call_id."""
    call_id = f"apr_{secrets.token_hex(6)}"
    _PENDING[call_id] = {
        "event": asyncio.Event(),
        "decision": None,
        "tool": tool,
        "args": args,
        "ref_id": ref_id,
        "created_at": time.time(),
    }
    return call_id


async def wait_decision(call_id: str, timeout: float = APPROVAL_TIMEOUT_SEC) -> str:
    """Attende la decisione. Restituisce 'approve' | 'deny' | 'timeout'."""
    entry = _PENDING.get(call_id)
    if entry is None:
        return "deny"
    try:
        await asyncio.wait_for(entry["event"].wait(), timeout=timeout)
    except asyncio.TimeoutError:
        # Fail-closed: rimuovi la richiesta scaduta (approvazioni tardive -> 404).
        if _PENDING.get(call_id) is entry and entry.get("decision") is None:
            _PENDING.pop(call_id, None)
        return "timeout"
    decision = entry.get("decision") or "deny"
    # Pulizia: la richiesta risolta esce dalla coda delle pending.
    if _PENDING.get(call_id) is entry:
        _PENDING.pop(call_id, None)
    return decision


def resolve(call_id: str, approve: bool, session: bool = False) -> bool:
    """Applica una decisione. Restituisce False se la richiesta non esiste."""
    entry = _PENDING.get(call_id)
    if entry is None:
        return False
    if approve and session:
        mark_session_approved(entry["tool"])
    entry["decision"] = "approve" if approve else "deny"
    entry["event"].set()
    return True


def pending_requests() -> List[Dict[str, Any]]:
    return [
        {
            "call_id": cid,
            "tool": e["tool"],
            "args": e["args"],
            "ref_id": e["ref_id"],
            "created_at": e["created_at"],
        }
        for cid, e in _PENDING.items()
        if e.get("decision") is None
    ]