"""Accesso SQLite allo stato JSON delle app interne."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import database


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class RevisionConflictError(Exception):
    """Sollevata quando expected_revision non coincide con la revisione corrente."""

    def __init__(
        self,
        *,
        expected_revision: int,
        current_revision: int,
        current_state: Any,
        updated_at: Optional[str],
    ) -> None:
        super().__init__(
            f"Conflitto di revisione: attesa {expected_revision}, corrente {current_revision}"
        )
        self.expected_revision = expected_revision
        self.current_revision = current_revision
        self.current_state = current_state
        self.updated_at = updated_at


def _parse_state(raw: Optional[str]) -> Any:
    try:
        return json.loads(raw or "{}")
    except (TypeError, ValueError):
        return {}


def get_app_state(owner_id: str, app_id: str) -> Optional[Dict[str, Any]]:
    with database.get_connection() as conn:
        row = conn.execute(
            "SELECT state_json, updated_at, revision FROM app_states WHERE owner_id = ? AND app_id = ?",
            (owner_id, app_id),
        ).fetchone()
    if not row:
        return None
    return {
        "state": _parse_state(row["state_json"]),
        "updated_at": row["updated_at"],
        "revision": int(row["revision"]),
    }


def save_app_state(
    owner_id: str,
    app_id: str,
    state: Any,
    *,
    expected_revision: Optional[int] = None,
    raw_json: Optional[str] = None,
) -> Dict[str, Any]:
    ts = now_iso()
    raw = raw_json if raw_json is not None else json.dumps(state, ensure_ascii=False)
    with database.get_connection() as conn:
        if expected_revision is None:
            # Compatibilità con client precedenti che non inviano expected_revision:
            # incrementa comunque la revisione in modo monotono.
            conn.execute(
                """INSERT INTO app_states (owner_id, app_id, state_json, updated_at, revision)
                   VALUES (?, ?, ?, ?, 1)
                   ON CONFLICT(owner_id, app_id) DO UPDATE SET
                     state_json = excluded.state_json,
                     updated_at = excluded.updated_at,
                     revision = app_states.revision + 1""",
                (owner_id, app_id, raw, ts),
            )
            row = conn.execute(
                "SELECT revision FROM app_states WHERE owner_id = ? AND app_id = ?",
                (owner_id, app_id),
            ).fetchone()
            conn.commit()
            new_rev = int(row["revision"]) if row else 1
            return {"state": state, "updated_at": ts, "revision": new_rev}

        if expected_revision == 0:
            cur = conn.execute(
                """INSERT OR IGNORE INTO app_states (owner_id, app_id, state_json, updated_at, revision)
                   VALUES (?, ?, ?, ?, 1)""",
                (owner_id, app_id, raw, ts),
            )
            if cur.rowcount == 1:
                conn.commit()
                return {"state": state, "updated_at": ts, "revision": 1}
        else:
            cur = conn.execute(
                """UPDATE app_states
                      SET state_json = ?, updated_at = ?, revision = revision + 1
                    WHERE owner_id = ? AND app_id = ? AND revision = ?""",
                (raw, ts, owner_id, app_id, expected_revision),
            )
            if cur.rowcount == 1:
                conn.commit()
                return {"state": state, "updated_at": ts, "revision": expected_revision + 1}

        existing = conn.execute(
            "SELECT state_json, updated_at, revision FROM app_states WHERE owner_id = ? AND app_id = ?",
            (owner_id, app_id),
        ).fetchone()
        conn.rollback()
        if existing:
            raise RevisionConflictError(
                expected_revision=expected_revision,
                current_revision=int(existing["revision"]),
                current_state=_parse_state(existing["state_json"]),
                updated_at=existing["updated_at"],
            )
        raise RevisionConflictError(
            expected_revision=expected_revision,
            current_revision=0,
            current_state=None,
            updated_at=None,
        )
