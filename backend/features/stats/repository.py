"""Accesso SQLite per metriche di attività e campioni risorse."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import database


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def list_usage(owner_id: str, since_date: str) -> List[Dict[str, Any]]:
    with database.get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM llm_usage WHERE owner_id = ? AND substr(created_at, 1, 10) >= ? ORDER BY created_at",
            (owner_id, since_date),
        ).fetchall()
        return [dict(r) for r in rows]


def insert_usage(owner_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    uid = uuid.uuid4().hex[:12]
    with database.get_connection() as conn:
        conn.execute(
            """INSERT INTO llm_usage
            (id, owner_id, conversation_id, message_id, agent_id, model, prompt_tokens, completion_tokens, duration_ms, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                uid, owner_id, data.get("conversation_id") or "", data.get("message_id") or "",
                data.get("agent_id") or "", data.get("model") or "",
                int(data.get("prompt_tokens") or 0), int(data.get("completion_tokens") or 0),
                int(data.get("duration_ms") or 0), now_iso(),
            ),
        )
        conn.commit()
    return {"id": uid, **data}


def list_assistant_messages(owner_id: str, since_date: str) -> List[Dict[str, Any]]:
    with database.get_connection() as conn:
        rows = conn.execute(
            """SELECT m.id, m.conversation_id, m.model, m.content, m.telemetry, m.tool_events, m.created_at
            FROM messages m JOIN conversations c ON c.id = m.conversation_id
            WHERE m.role = 'assistant' AND COALESCE(c.owner_id, 'default') = ?
              AND substr(m.created_at, 1, 10) >= ?
            ORDER BY m.created_at""",
            (owner_id, since_date),
        ).fetchall()
        return [dict(r) for r in rows]


def list_agent_runs(since_date: str) -> List[Dict[str, Any]]:
    with database.get_connection() as conn:
        rows = conn.execute(
            "SELECT id, agent_id, status, trigger, started_at FROM agent_runs WHERE substr(started_at, 1, 10) >= ?",
            (since_date,),
        ).fetchall()
        return [dict(r) for r in rows]


def insert_resource_sample(sample: Dict[str, Any]) -> None:
    with database.get_connection() as conn:
        conn.execute(
            """INSERT INTO resource_samples
            (id, cpu_pct, ram_used_mb, ram_total_mb, disk_used_gb, disk_total_gb,
             gpu_used_mb, gpu_total_mb, gpu_temp_c, gpu_util_pct, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                uuid.uuid4().hex[:12], float(sample.get("cpu_pct") or 0),
                float(sample.get("ram_used_mb") or 0), float(sample.get("ram_total_mb") or 0),
                float(sample.get("disk_used_gb") or 0), float(sample.get("disk_total_gb") or 0),
                float(sample.get("gpu_used_mb") or 0), float(sample.get("gpu_total_mb") or 0),
                float(sample.get("gpu_temp_c") or 0), float(sample.get("gpu_util_pct") or 0),
                sample.get("created_at") or now_iso(),
            ),
        )
        conn.commit()


def list_resource_samples(since_iso: str) -> List[Dict[str, Any]]:
    with database.get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM resource_samples WHERE created_at >= ? ORDER BY created_at ASC",
            (since_iso,),
        ).fetchall()
        return [dict(r) for r in rows]


def latest_resource_sample() -> Optional[Dict[str, Any]]:
    with database.get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM resource_samples ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None


def prune_resource_samples(older_than_iso: str) -> int:
    with database.get_connection() as conn:
        cur = conn.execute("DELETE FROM resource_samples WHERE created_at < ?", (older_than_iso,))
        conn.commit()
        return cur.rowcount
