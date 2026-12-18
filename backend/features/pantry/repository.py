"""Accesso SQLite per Dispensa e lista spesa."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import database


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _dicts(rows: Any) -> List[Dict[str, Any]]:
    return [dict(r) for r in rows]


def list_items(owner_id: str) -> List[Dict[str, Any]]:
    with database.get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM pantry_items WHERE owner_id = ? ORDER BY category COLLATE NOCASE, name COLLATE NOCASE",
            (owner_id,),
        ).fetchall()
        return _dicts(rows)


def get_item(item_id: str, owner_id: str) -> Optional[Dict[str, Any]]:
    with database.get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM pantry_items WHERE id = ? AND owner_id = ?", (item_id, owner_id)
        ).fetchone()
        return dict(row) if row else None


def find_item_by_name(name: str, owner_id: str) -> Optional[Dict[str, Any]]:
    with database.get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM pantry_items WHERE owner_id = ? AND lower(name) = lower(?) ORDER BY updated_at DESC LIMIT 1",
            (owner_id, name.strip()),
        ).fetchone()
        return dict(row) if row else None


def insert_item(owner_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    item_id = uuid.uuid4().hex[:12]
    ts = now_iso()
    with database.get_connection() as conn:
        conn.execute(
            """INSERT INTO pantry_items
            (id, owner_id, name, category, quantity, unit, min_threshold, expires_on, note, location, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                item_id, owner_id, data["name"], data.get("category") or "Altro",
                float(data.get("quantity") or 0), data.get("unit") or "pz",
                float(data.get("min_threshold") or 0), data.get("expires_on") or "",
                data.get("note") or "", data.get("location") or "", ts, ts,
            ),
        )
        conn.commit()
    return get_item(item_id, owner_id) or {"id": item_id}


def update_item(item_id: str, owner_id: str, fields: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    allowed = {
        "name", "category", "quantity", "unit", "min_threshold",
        "expires_on", "note", "location",
    }
    patch = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if not patch:
        return get_item(item_id, owner_id)
    patch["updated_at"] = now_iso()
    sets = ", ".join(f"{k} = ?" for k in patch)
    with database.get_connection() as conn:
        conn.execute(
            f"UPDATE pantry_items SET {sets} WHERE id = ? AND owner_id = ?",
            (*patch.values(), item_id, owner_id),
        )
        conn.commit()
    return get_item(item_id, owner_id)


def delete_item(item_id: str, owner_id: str) -> bool:
    with database.get_connection() as conn:
        cur = conn.execute(
            "DELETE FROM pantry_items WHERE id = ? AND owner_id = ?", (item_id, owner_id)
        )
        conn.commit()
        return cur.rowcount > 0


def add_movement(
    owner_id: str, item_id: Optional[str], item_name: str, kind: str,
    delta: float, unit: str, note: str = "",
) -> None:
    with database.get_connection() as conn:
        conn.execute(
            """INSERT INTO pantry_movements (id, owner_id, item_id, item_name, kind, delta, unit, note, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (uuid.uuid4().hex[:12], owner_id, item_id, item_name, kind, float(delta), unit, note, now_iso()),
        )
        conn.commit()


def list_movements(owner_id: str, limit: int = 30) -> List[Dict[str, Any]]:
    with database.get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM pantry_movements WHERE owner_id = ? ORDER BY created_at DESC LIMIT ?",
            (owner_id, max(1, min(limit, 200))),
        ).fetchall()
        return _dicts(rows)


# --- Lista spesa -------------------------------------------------------------

def list_shopping(owner_id: str) -> List[Dict[str, Any]]:
    with database.get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM shopping_list WHERE owner_id = ? ORDER BY checked ASC, category COLLATE NOCASE, name COLLATE NOCASE",
            (owner_id,),
        ).fetchall()
        return [_shopping_dict(r) for r in rows]


def _shopping_dict(row: Any) -> Dict[str, Any]:
    d = dict(row)
    d["checked"] = bool(d.get("checked"))
    return d


def get_shopping(item_id: str, owner_id: str) -> Optional[Dict[str, Any]]:
    with database.get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM shopping_list WHERE id = ? AND owner_id = ?", (item_id, owner_id)
        ).fetchone()
        return _shopping_dict(row) if row else None


def insert_shopping(owner_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    item_id = uuid.uuid4().hex[:12]
    ts = now_iso()
    with database.get_connection() as conn:
        conn.execute(
            """INSERT INTO shopping_list (id, owner_id, name, quantity, unit, category, note, checked, source, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)""",
            (
                item_id, owner_id, data["name"], float(data.get("quantity") or 1),
                data.get("unit") or "pz", data.get("category") or "Altro",
                data.get("note") or "", data.get("source") or "manual", ts, ts,
            ),
        )
        conn.commit()
    return get_shopping(item_id, owner_id) or {"id": item_id}


def update_shopping(item_id: str, owner_id: str, fields: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    allowed = {"name", "quantity", "unit", "category", "note", "checked"}
    patch = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if "checked" in patch:
        patch["checked"] = 1 if patch["checked"] else 0
    if not patch:
        return get_shopping(item_id, owner_id)
    patch["updated_at"] = now_iso()
    sets = ", ".join(f"{k} = ?" for k in patch)
    with database.get_connection() as conn:
        conn.execute(
            f"UPDATE shopping_list SET {sets} WHERE id = ? AND owner_id = ?",
            (*patch.values(), item_id, owner_id),
        )
        conn.commit()
    return get_shopping(item_id, owner_id)


def delete_shopping(item_id: str, owner_id: str) -> bool:
    with database.get_connection() as conn:
        cur = conn.execute(
            "DELETE FROM shopping_list WHERE id = ? AND owner_id = ?", (item_id, owner_id)
        )
        conn.commit()
        return cur.rowcount > 0


def clear_checked_shopping(owner_id: str) -> int:
    with database.get_connection() as conn:
        cur = conn.execute(
            "DELETE FROM shopping_list WHERE owner_id = ? AND checked = 1", (owner_id,)
        )
        conn.commit()
        return cur.rowcount
