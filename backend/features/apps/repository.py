"""Accesso SQLite allo stato JSON delle app interne."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import database


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_app_state(owner_id: str, app_id: str) -> Optional[Dict[str, Any]]:
    with database.get_connection() as conn:
        row = conn.execute(
            "SELECT state_json, updated_at FROM app_states WHERE owner_id = ? AND app_id = ?",
            (owner_id, app_id),
        ).fetchone()
    if not row:
        return None
    try:
        state = json.loads(row["state_json"] or "{}")
    except (TypeError, ValueError):
        state = {}
    return {"state": state, "updated_at": row["updated_at"]}


def save_app_state(owner_id: str, app_id: str, state: Any) -> Dict[str, Any]:
    ts = now_iso()
    raw = json.dumps(state, ensure_ascii=False)
    with database.get_connection() as conn:
        conn.execute(
            """INSERT INTO app_states (owner_id, app_id, state_json, updated_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(owner_id, app_id) DO UPDATE SET
                 state_json = excluded.state_json, updated_at = excluded.updated_at""",
            (owner_id, app_id, raw, ts),
        )
        conn.commit()
    return {"state": state, "updated_at": ts}
