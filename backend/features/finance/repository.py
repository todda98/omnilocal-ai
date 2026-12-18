"""Accesso SQLite per Finanze."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import database


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _dicts(rows: Any) -> List[Dict[str, Any]]:
    return [dict(r) for r in rows]


def _rows(sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
    with database.get_connection() as conn:
        return _dicts(conn.execute(sql, params).fetchall())


def _one(sql: str, params: tuple = ()) -> Optional[Dict[str, Any]]:
    with database.get_connection() as conn:
        row = conn.execute(sql, params).fetchone()
        return dict(row) if row else None


def _exec(sql: str, params: tuple = ()) -> int:
    with database.get_connection() as conn:
        cur = conn.execute(sql, params)
        conn.commit()
        return cur.rowcount


# --- Conti ---
def list_accounts(owner_id: str) -> List[Dict[str, Any]]:
    return _rows("SELECT * FROM finance_accounts WHERE owner_id = ? ORDER BY archived, name COLLATE NOCASE", (owner_id,))


def get_account(owner_id: str, account_id: str) -> Optional[Dict[str, Any]]:
    return _one("SELECT * FROM finance_accounts WHERE owner_id = ? AND id = ?", (owner_id, account_id))


def insert_account(owner_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    aid = uuid.uuid4().hex[:12]
    ts = now_iso()
    _exec(
        "INSERT INTO finance_accounts (id, owner_id, name, type, currency, initial_balance, color, archived, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?)",
        (aid, owner_id, data["name"], data.get("type") or "checking", data.get("currency") or "EUR",
         float(data.get("initial_balance") or 0), data.get("color") or "#10b981", ts, ts),
    )
    return get_account(owner_id, aid) or {"id": aid}


def update_account(owner_id: str, account_id: str, patch: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    allowed = ("name", "type", "currency", "initial_balance", "color", "archived")
    fields = {k: v for k, v in patch.items() if k in allowed and v is not None}
    if not fields:
        return get_account(owner_id, account_id)
    if "archived" in fields:
        fields["archived"] = 1 if fields["archived"] else 0
    fields["updated_at"] = now_iso()
    sets = ", ".join(f"{k} = ?" for k in fields)
    _exec(f"UPDATE finance_accounts SET {sets} WHERE owner_id = ? AND id = ?", (*fields.values(), owner_id, account_id))
    return get_account(owner_id, account_id)


def delete_account(owner_id: str, account_id: str) -> bool:
    _exec("DELETE FROM finance_transactions WHERE owner_id = ? AND account_id = ?", (owner_id, account_id))
    _exec("DELETE FROM finance_recurring WHERE owner_id = ? AND account_id = ?", (owner_id, account_id))
    return _exec("DELETE FROM finance_accounts WHERE owner_id = ? AND id = ?", (owner_id, account_id)) > 0


# --- Categorie ---
def list_categories(owner_id: str) -> List[Dict[str, Any]]:
    return _rows("SELECT * FROM finance_categories WHERE owner_id = ? ORDER BY kind DESC, name COLLATE NOCASE", (owner_id,))


def get_category(owner_id: str, category_id: str) -> Optional[Dict[str, Any]]:
    return _one("SELECT * FROM finance_categories WHERE owner_id = ? AND id = ?", (owner_id, category_id))


def insert_category(owner_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    cid = uuid.uuid4().hex[:12]
    keywords = data.get("keywords") or ""
    if isinstance(keywords, (list, tuple)):
        keywords = ", ".join(str(k).strip().lower() for k in keywords if str(k).strip())
    _exec(
        "INSERT INTO finance_categories (id, owner_id, name, kind, color, icon, keywords, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (cid, owner_id, data["name"], data.get("kind") or "expense", data.get("color") or "#71717a",
         data.get("icon") or "", keywords, now_iso()),
    )
    return get_category(owner_id, cid) or {"id": cid}


def update_category(owner_id: str, category_id: str, patch: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    allowed = ("name", "kind", "color", "icon", "keywords")
    fields = {k: v for k, v in patch.items() if k in allowed and v is not None}
    if "keywords" in fields:
        kw = fields["keywords"]
        if isinstance(kw, (list, tuple)):
            kw = ", ".join(str(k).strip().lower() for k in kw if str(k).strip())
        fields["keywords"] = str(kw)
    if not fields:
        return get_category(owner_id, category_id)
    sets = ", ".join(f"{k} = ?" for k in fields)
    _exec(f"UPDATE finance_categories SET {sets} WHERE owner_id = ? AND id = ?", (*fields.values(), owner_id, category_id))
    return get_category(owner_id, category_id)


def delete_category(owner_id: str, category_id: str) -> bool:
    _exec("UPDATE finance_transactions SET category_id = NULL WHERE owner_id = ? AND category_id = ?", (owner_id, category_id))
    _exec("UPDATE finance_recurring SET category_id = NULL WHERE owner_id = ? AND category_id = ?", (owner_id, category_id))
    return _exec("DELETE FROM finance_categories WHERE owner_id = ? AND id = ?", (owner_id, category_id)) > 0


# --- Transazioni ---
def list_transactions(owner_id: str, filters: Dict[str, Any]) -> List[Dict[str, Any]]:
    sql = "SELECT * FROM finance_transactions WHERE owner_id = ?"
    params: List[Any] = [owner_id]
    if filters.get("account_id"):
        sql += " AND account_id = ?"
        params.append(filters["account_id"])
    if filters.get("category_id"):
        sql += " AND category_id = ?"
        params.append(filters["category_id"])
    if filters.get("date_from"):
        sql += " AND date >= ?"
        params.append(filters["date_from"])
    if filters.get("date_to"):
        sql += " AND date <= ?"
        params.append(filters["date_to"])
    if filters.get("search"):
        sql += " AND (description LIKE ? OR merchant LIKE ? OR note LIKE ?)"
        q = f"%{filters['search']}%"
        params += [q, q, q]
    sql += " ORDER BY date DESC, created_at DESC LIMIT ?"
    params.append(int(filters.get("limit") or 500))
    return _rows(sql, tuple(params))


def get_transaction(owner_id: str, tx_id: str) -> Optional[Dict[str, Any]]:
    return _one("SELECT * FROM finance_transactions WHERE owner_id = ? AND id = ?", (owner_id, tx_id))


def insert_transaction(owner_id: str, data: Dict[str, Any], import_hash: str | None = None) -> Optional[Dict[str, Any]]:
    tid = uuid.uuid4().hex[:12]
    ts = now_iso()
    try:
        _exec(
            """INSERT INTO finance_transactions
            (id, owner_id, account_id, category_id, amount, description, merchant, note, date,
             recurring_id, import_hash, category_locked, category_source, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (tid, owner_id, data["account_id"], data.get("category_id") or None,
             float(data.get("amount") or 0), data.get("description") or "", data.get("merchant") or "",
             data.get("note") or "", data.get("date") or now_iso()[:10], data.get("recurring_id") or None,
             import_hash, 1 if data.get("category_locked") else 0, data.get("category_source") or "",
             ts, ts),
        )
    except Exception:
        return None
    return get_transaction(owner_id, tid)


def update_transaction(owner_id: str, tx_id: str, patch: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    allowed = ("account_id", "category_id", "amount", "description", "merchant", "note", "date",
               "category_locked", "category_source")
    fields = {k: v for k, v in patch.items() if k in allowed and v is not None}
    if not fields:
        return get_transaction(owner_id, tx_id)
    if "category_locked" in fields:
        fields["category_locked"] = 1 if fields["category_locked"] else 0
    fields["updated_at"] = now_iso()
    sets = ", ".join(f"{k} = ?" for k in fields)
    _exec(f"UPDATE finance_transactions SET {sets} WHERE owner_id = ? AND id = ?", (*fields.values(), owner_id, tx_id))
    return get_transaction(owner_id, tx_id)


def delete_transaction(owner_id: str, tx_id: str) -> bool:
    return _exec("DELETE FROM finance_transactions WHERE owner_id = ? AND id = ?", (owner_id, tx_id)) > 0


# --- Budget ---
def list_budgets(owner_id: str, period: Optional[str] = None) -> List[Dict[str, Any]]:
    if period:
        return _rows("SELECT * FROM finance_budgets WHERE owner_id = ? AND period = ?", (owner_id, period))
    return _rows("SELECT * FROM finance_budgets WHERE owner_id = ? ORDER BY period DESC, created_at", (owner_id,))


def get_budget(owner_id: str, budget_id: str) -> Optional[Dict[str, Any]]:
    return _one("SELECT * FROM finance_budgets WHERE owner_id = ? AND id = ?", (owner_id, budget_id))


def upsert_budget(owner_id: str, category_id: str, period: str, amount_limit: float) -> Dict[str, Any]:
    existing = _one(
        "SELECT * FROM finance_budgets WHERE owner_id = ? AND IFNULL(category_id, '') = ? AND period = ?",
        (owner_id, category_id or "", period),
    )
    ts = now_iso()
    if existing:
        _exec("UPDATE finance_budgets SET amount_limit = ?, updated_at = ? WHERE id = ?",
              (float(amount_limit), ts, existing["id"]))
        return get_budget(owner_id, existing["id"]) or existing
    bid = uuid.uuid4().hex[:12]
    _exec(
        "INSERT INTO finance_budgets (id, owner_id, category_id, period, amount_limit, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (bid, owner_id, category_id or None, period, float(amount_limit), ts, ts),
    )
    return get_budget(owner_id, bid) or {"id": bid}


def delete_budget(owner_id: str, budget_id: str) -> bool:
    return _exec("DELETE FROM finance_budgets WHERE owner_id = ? AND id = ?", (owner_id, budget_id)) > 0


def spent_by_category(owner_id: str, period: str) -> Dict[str, float]:
    rows = _rows(
        """SELECT COALESCE(category_id, '') AS category_id, SUM(amount) AS total
        FROM finance_transactions
        WHERE owner_id = ? AND substr(date, 1, 7) = ? AND amount < 0
        GROUP BY COALESCE(category_id, '')""",
        (owner_id, period),
    )
    return {r["category_id"]: -float(r["total"] or 0) for r in rows}


# --- Ricorrenti ---
def list_recurring(owner_id: str) -> List[Dict[str, Any]]:
    return _rows("SELECT * FROM finance_recurring WHERE owner_id = ? ORDER BY active DESC, next_date, name COLLATE NOCASE", (owner_id,))


def get_recurring(owner_id: str, rid: str) -> Optional[Dict[str, Any]]:
    return _one("SELECT * FROM finance_recurring WHERE owner_id = ? AND id = ?", (owner_id, rid))


def insert_recurring(owner_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    rid = uuid.uuid4().hex[:12]
    ts = now_iso()
    _exec(
        """INSERT INTO finance_recurring
        (id, owner_id, name, account_id, category_id, amount, frequency, day_of_month, next_date, active, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (rid, owner_id, data["name"], data["account_id"], data.get("category_id") or None,
         float(data.get("amount") or 0), data.get("frequency") or "monthly",
         int(data.get("day_of_month") or 1), data.get("next_date") or "", 1 if data.get("active", True) else 0, ts, ts),
    )
    return get_recurring(owner_id, rid) or {"id": rid}


def update_recurring(owner_id: str, rid: str, patch: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    allowed = ("name", "account_id", "category_id", "amount", "frequency", "day_of_month", "next_date", "active")
    fields = {k: v for k, v in patch.items() if k in allowed and v is not None}
    if not fields:
        return get_recurring(owner_id, rid)
    if "active" in fields:
        fields["active"] = 1 if fields["active"] else 0
    fields["updated_at"] = now_iso()
    sets = ", ".join(f"{k} = ?" for k in fields)
    _exec(f"UPDATE finance_recurring SET {sets} WHERE owner_id = ? AND id = ?", (*fields.values(), owner_id, rid))
    return get_recurring(owner_id, rid)


def delete_recurring(owner_id: str, rid: str) -> bool:
    return _exec("DELETE FROM finance_recurring WHERE owner_id = ? AND id = ?", (owner_id, rid)) > 0


# --- Portafoglio ---
def list_holdings(owner_id: str) -> List[Dict[str, Any]]:
    return _rows("SELECT * FROM finance_holdings WHERE owner_id = ? ORDER BY name COLLATE NOCASE", (owner_id,))


def get_holding(owner_id: str, hid: str) -> Optional[Dict[str, Any]]:
    return _one("SELECT * FROM finance_holdings WHERE owner_id = ? AND id = ?", (owner_id, hid))


def insert_holding(owner_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    hid = uuid.uuid4().hex[:12]
    ts = now_iso()
    _exec(
        """INSERT INTO finance_holdings
        (id, owner_id, name, ticker, asset_type, quantity, avg_price, current_price, currency, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (hid, owner_id, data["name"], data.get("ticker") or "", data.get("asset_type") or "etf",
         float(data.get("quantity") or 0), float(data.get("avg_price") or 0),
         float(data.get("current_price") or 0), data.get("currency") or "EUR", ts, ts),
    )
    return get_holding(owner_id, hid) or {"id": hid}


def update_holding(owner_id: str, hid: str, patch: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    allowed = ("name", "ticker", "asset_type", "quantity", "avg_price", "current_price", "currency")
    fields = {k: v for k, v in patch.items() if k in allowed and v is not None}
    if not fields:
        return get_holding(owner_id, hid)
    fields["updated_at"] = now_iso()
    sets = ", ".join(f"{k} = ?" for k in fields)
    _exec(f"UPDATE finance_holdings SET {sets} WHERE owner_id = ? AND id = ?", (*fields.values(), owner_id, hid))
    return get_holding(owner_id, hid)


def delete_holding(owner_id: str, hid: str) -> bool:
    return _exec("DELETE FROM finance_holdings WHERE owner_id = ? AND id = ?", (owner_id, hid)) > 0
