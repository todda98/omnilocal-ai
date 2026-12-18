"""Accesso SQLite per i Programmi."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import database


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _dicts(rows: Any) -> List[Dict[str, Any]]:
    return [dict(r) for r in rows]


def list_programs(owner_id: str) -> List[Dict[str, Any]]:
    with database.get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM programs WHERE owner_id = ? ORDER BY builtin DESC, name COLLATE NOCASE",
            (owner_id,),
        ).fetchall()
        return _dicts(rows)


def get_program(program_id: str, owner_id: str) -> Optional[Dict[str, Any]]:
    with database.get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM programs WHERE id = ? AND owner_id = ?", (program_id, owner_id)
        ).fetchone()
        return dict(row) if row else None


def find_builtin(owner_id: str, target_tab: str) -> Optional[Dict[str, Any]]:
    with database.get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM programs WHERE owner_id = ? AND builtin = 1 AND target_tab = ? LIMIT 1",
            (owner_id, target_tab),
        ).fetchone()
        return dict(row) if row else None


def insert_program(owner_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    program_id = data.get("id") or uuid.uuid4().hex[:12]
    ts = now_iso()
    with database.get_connection() as conn:
        conn.execute(
            """INSERT INTO programs
            (id, owner_id, name, description, kind, command, args_json, cwd, env_json,
             mcp_server_id, target_tab, target_url, enabled, requires_approval, timeout_sec,
             allowlist_json, icon, builtin, last_run_at, last_status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                program_id, owner_id, data["name"], data.get("description") or "",
                data.get("kind") or "cli", data.get("command") or "",
                data.get("args_json") or "[]", data.get("cwd") or "",
                data.get("env_json") or "{}", data.get("mcp_server_id") or "",
                data.get("target_tab") or "", data.get("target_url") or "",
                1 if data.get("enabled", True) else 0,
                1 if data.get("requires_approval", True) else 0,
                int(data.get("timeout_sec") or 30), data.get("allowlist_json") or "[]",
                data.get("icon") or "", 1 if data.get("builtin") else 0,
                None, data.get("last_status") or "", ts, ts,
            ),
        )
        conn.commit()
    return get_program(program_id, owner_id) or {"id": program_id}


def update_program(program_id: str, owner_id: str, fields: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    allowed = {
        "name", "description", "kind", "command", "args_json", "cwd", "env_json",
        "mcp_server_id", "target_tab", "target_url", "enabled", "requires_approval", "timeout_sec",
        "allowlist_json", "icon", "last_run_at", "last_status",
    }
    patch = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if not patch:
        return get_program(program_id, owner_id)
    for bool_key in ("enabled", "requires_approval"):
        if bool_key in patch:
            patch[bool_key] = 1 if patch[bool_key] else 0
    patch["updated_at"] = now_iso()
    sets = ", ".join(f"{k} = ?" for k in patch)
    with database.get_connection() as conn:
        conn.execute(
            f"UPDATE programs SET {sets} WHERE id = ? AND owner_id = ?",
            (*patch.values(), program_id, owner_id),
        )
        conn.commit()
    return get_program(program_id, owner_id)


def delete_program(program_id: str, owner_id: str) -> bool:
    with database.get_connection() as conn:
        cur = conn.execute(
            "DELETE FROM programs WHERE id = ? AND owner_id = ? AND builtin = 0",
            (program_id, owner_id),
        )
        conn.commit()
        return cur.rowcount > 0


def insert_run(owner_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    run_id = uuid.uuid4().hex[:12]
    with database.get_connection() as conn:
        conn.execute(
            """INSERT INTO program_runs
            (id, program_id, owner_id, status, exit_code, stdout, stderr, duration_ms,
             triggered_by, started_at, finished_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                run_id, data["program_id"], owner_id, data.get("status") or "ok",
                data.get("exit_code"), data.get("stdout") or "", data.get("stderr") or "",
                int(data.get("duration_ms") or 0), data.get("triggered_by") or "manual",
                data.get("started_at") or now_iso(), data.get("finished_at") or now_iso(),
            ),
        )
        conn.commit()
    return {"id": run_id, **data}


def list_runs(program_id: str, owner_id: str, limit: int = 20) -> List[Dict[str, Any]]:
    with database.get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM program_runs WHERE program_id = ? AND owner_id = ? ORDER BY started_at DESC LIMIT ?",
            (program_id, owner_id, max(1, min(limit, 100))),
        ).fetchall()
        return _dicts(rows)


def list_recent_runs(owner_id: str, limit: int = 30) -> List[Dict[str, Any]]:
    with database.get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM program_runs WHERE owner_id = ? ORDER BY started_at DESC LIMIT ?",
            (owner_id, max(1, min(limit, 100))),
        ).fetchall()
        return _dicts(rows)


def list_mcp_servers(owner_id: str) -> List[Dict[str, Any]]:
    with database.get_connection() as conn:
        rows = conn.execute(
            "SELECT id, name, transport, enabled, last_status, last_error, tools_cache_json, allowed_domains_json "
            "FROM mcp_servers WHERE owner_id = ? ORDER BY name COLLATE NOCASE",
            (owner_id,),
        ).fetchall()
        return _dicts(rows)
