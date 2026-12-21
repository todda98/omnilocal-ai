"""Stato app interne e riepiloghi finanziari per l'agente.

L'app "Spese — Expense Tracker" salva nel backend il proprio documento di
persistenza (transazioni, categorie, budget, investimenti, saldi conti). Qui
lo leggiamo e lo trasformiamo in un riepilogo compatto e in una ricerca
movimenti, così l'agente può consigliare e produrre report sui dati reali.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import date
from typing import Any, Dict, List, Optional

from . import repository as repo
from .repository import RevisionConflictError

EXPENSE_TRACKER_ID = "expense-tracker"
# Limite applicato ai byte UTF-8 del documento JSON `state` persistito in
# `app_states.state_json` (non al framing HTTP della richiesta).
MAX_STATE_BYTES = 20 * 1024 * 1024  # 20 MiB: abbondante per anni di movimenti
TRANSFER_ID = "transfer"

# `owner_id` è una chiave di partizione, NON un'autenticazione: questi limiti
# impediscono solo valori malformati o tentativi di traversal verso DB/log.
OWNER_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._@-]{0,63}\Z")
APP_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")


def validate_owner_id(owner_id: str) -> str:
    if not isinstance(owner_id, str) or ".." in owner_id or not OWNER_ID_RE.match(owner_id):
        raise ValueError(
            "owner_id non valido: usa 1-64 caratteri tra lettere, numeri, punto, trattino, underscore o @"
        )
    return owner_id


def validate_app_id(app_id: str) -> str:
    if not isinstance(app_id, str) or ".." in app_id or not APP_ID_RE.match(app_id):
        raise ValueError(
            "app_id non valido: usa 1-128 caratteri tra lettere, numeri, punto, trattino e underscore"
        )
    return app_id


class StateTooLargeError(ValueError):
    """Sollevata quando lo stato serializzato supera MAX_STATE_BYTES in byte UTF-8."""

    def __init__(self, size_bytes: int, max_bytes: int) -> None:
        super().__init__(
            f"Stato app troppo grande ({size_bytes} byte UTF-8, limite {max_bytes} byte)"
        )
        self.size_bytes = size_bytes
        self.max_bytes = max_bytes


def serialize_state(state: Any) -> str:
    """Serializzazione unica usata sia per la misura in byte UTF-8 sia per SQLite."""
    return json.dumps(state, ensure_ascii=False)


def get_state(owner_id: str = "default", app_id: str = EXPENSE_TRACKER_ID) -> Optional[Dict[str, Any]]:
    owner_id = validate_owner_id(owner_id)
    app_id = validate_app_id(app_id)
    return repo.get_app_state(owner_id, app_id)


def save_state(
    owner_id: str,
    app_id: str,
    state: Any,
    *,
    expected_revision: Optional[int] = None,
) -> Dict[str, Any]:
    owner_id = validate_owner_id(owner_id)
    app_id = validate_app_id(app_id)
    if not isinstance(state, (dict, list)):
        raise ValueError("Lo stato dell'app deve essere un oggetto JSON")
    if expected_revision is not None and (not isinstance(expected_revision, int) or isinstance(expected_revision, bool) or expected_revision < 0):
        raise ValueError("expected_revision deve essere un intero >= 0")
    raw = serialize_state(state)
    size_bytes = len(raw.encode("utf-8"))
    if size_bytes > MAX_STATE_BYTES:
        raise StateTooLargeError(size_bytes, MAX_STATE_BYTES)
    return repo.save_app_state(
        owner_id,
        app_id,
        state,
        expected_revision=expected_revision,
        raw_json=raw,
    )


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _unwrap_state(stored: Dict[str, Any]) -> Dict[str, Any]:
    """Accetta sia l'envelope di zustand persist sia lo stato nudo."""
    raw = stored.get("state") if isinstance(stored, dict) else None
    if isinstance(raw, dict) and ("transactions" in raw or "categories" in raw or "budgets" in raw):
        return raw
    return stored if isinstance(stored, dict) else {}


def _load(owner_id: str) -> tuple[Dict[str, Any], Optional[str]]:
    owner_id = validate_owner_id(owner_id)
    row = repo.get_app_state(owner_id, EXPENSE_TRACKER_ID)
    if not row:
        return {}, None
    return _unwrap_state(row.get("state") or {}), row.get("updated_at")


def _transactions(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    txs = state.get("transactions") or []
    out: List[Dict[str, Any]] = []
    for t in txs:
        if not isinstance(t, dict):
            continue
        out.append({
            "date": str(t.get("date") or ""),
            "description": str(t.get("description") or ""),
            "amount": _to_float(t.get("amount")),
            "currency": str(t.get("currency") or "EUR"),
            "category": str(t.get("category") or "uncategorized"),
            "account": str(t.get("account") or ""),
            "source": str(t.get("source") or ""),
            "note": str(t.get("note") or ""),
            "categoryLocked": bool(t.get("categoryLocked")),
        })
    return out


def _category_names(state: Dict[str, Any]) -> Dict[str, str]:
    names: Dict[str, str] = {"uncategorized": "Da categorizzare", TRANSFER_ID: "Trasferimento"}
    for c in state.get("categories") or []:
        if isinstance(c, dict) and c.get("id"):
            names[str(c["id"])] = str(c.get("name") or c["id"])
    return names


def _current_month() -> str:
    return date.today().isoformat()[:7]


def _match_period(tx: Dict[str, Any], period: str) -> bool:
    p = (period or "").strip().lower()
    if p in ("all", "tutto", "tutti"):
        return True
    d = tx["date"]
    if not d:
        return False
    if p in ("current", "corrente", "mese", ""):
        return d.startswith(_current_month())
    if p.startswith("last-"):
        try:
            n = max(1, int(p.split("-", 1)[1]))
        except ValueError:
            n = 1
        today = date.today()
        y, m = today.year, today.month
        allowed = set()
        for _ in range(n):
            allowed.add(f"{y:04d}-{m:02d}")
            m -= 1
            if m == 0:
                m = 12
                y -= 1
        return d[:7] in allowed
    if len(p) == 7 and p[4] == "-":
        return d.startswith(p)
    if len(p) == 4 and p.isdigit():
        return d.startswith(p)
    return d.startswith(_current_month())


def _monthly_totals(txs: List[Dict[str, Any]], last_n: int = 6) -> List[Dict[str, Any]]:
    buckets: Dict[str, Dict[str, float]] = defaultdict(lambda: {"income": 0.0, "expenses": 0.0})
    for t in txs:
        if t["category"] == TRANSFER_ID or len(t["date"]) < 7:
            continue
        m = t["date"][:7]
        if t["amount"] >= 0:
            buckets[m]["income"] += t["amount"]
        else:
            buckets[m]["expenses"] += abs(t["amount"])
    months = sorted(buckets.keys())[-last_n:]
    return [
        {
            "month": m,
            "income": round(buckets[m]["income"], 2),
            "expenses": round(buckets[m]["expenses"], 2),
            "net": round(buckets[m]["income"] - buckets[m]["expenses"], 2),
        }
        for m in months
    ]


def _positions(investments: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Quote detenute ricostruite dagli eventi buy/sell/split."""
    qty: Dict[str, float] = defaultdict(float)
    meta: Dict[str, Dict[str, str]] = {}
    for e in investments:
        if not isinstance(e, dict):
            continue
        if e.get("type") not in ("buy", "sell", "split"):
            continue
        key = str(e.get("isin") or e.get("product") or e.get("symbol") or "").strip()
        if not key:
            continue
        qty[key] += _to_float(e.get("quantity"))
        meta[key] = {
            "product": str(e.get("product") or key),
            "isin": str(e.get("isin") or ""),
            "symbol": str(e.get("symbol") or ""),
            "broker": str(e.get("broker") or ""),
        }
    out = []
    for key, q in qty.items():
        if abs(q) > 1e-6:
            out.append({"key": key, **meta.get(key, {}), "quantity": round(q, 6)})
    return sorted(out, key=lambda x: x["product"].lower())


def _summary_for_period(txs: List[Dict[str, Any]], state: Dict[str, Any], period: str) -> Dict[str, Any]:
    names = _category_names(state)
    selected = [t for t in txs if _match_period(t, period)]
    income = sum(t["amount"] for t in selected if t["amount"] > 0 and t["category"] != TRANSFER_ID)
    expenses = sum(abs(t["amount"]) for t in selected if t["amount"] < 0 and t["category"] != TRANSFER_ID)
    by_cat: Dict[str, float] = defaultdict(float)
    merchants: Dict[str, Dict[str, Any]] = {}
    for t in selected:
        if t["amount"] < 0 and t["category"] != TRANSFER_ID:
            by_cat[t["category"]] += abs(t["amount"])
            key = t["description"].strip().lower() or "(senza descrizione)"
            m = merchants.setdefault(key, {"merchant": t["description"].strip() or "(senza descrizione)", "spent": 0.0, "count": 0})
            m["spent"] += abs(t["amount"])
            m["count"] += 1
    categories_out = sorted(
        (
            {"category_id": cid, "category": names.get(cid, cid), "spent": round(v, 2)}
            for cid, v in by_cat.items()
        ),
        key=lambda x: x["spent"],
        reverse=True,
    )
    top_merchants = sorted(merchants.values(), key=lambda x: x["spent"], reverse=True)[:8]
    for m in top_merchants:
        m["spent"] = round(m["spent"], 2)

    # Budget: il clone li esprime come limite mensile per categoria.
    spent_current = defaultdict(float)
    cur_month = _current_month()
    for t in txs:
        if t["amount"] < 0 and t["category"] != TRANSFER_ID and t["date"].startswith(cur_month):
            spent_current[t["category"]] += abs(t["amount"])
    budgets_out = []
    for b in state.get("budgets") or []:
        if not isinstance(b, dict):
            continue
        cid = str(b.get("categoryId") or "")
        limit = _to_float(b.get("monthlyLimit"))
        spent = spent_current.get(cid, 0.0)
        budgets_out.append({
            "category_id": cid,
            "category": names.get(cid, cid),
            "monthly_limit": round(limit, 2),
            "spent_this_month": round(spent, 2),
            "remaining": round(limit - spent, 2),
            "over_budget": spent > limit,
        })
    budgets_out.sort(key=lambda x: x["remaining"])

    accounts = []
    balances = state.get("accountBalances") or {}
    if isinstance(balances, dict):
        accounts = [{"account": str(k), "balance": round(_to_float(v), 2)} for k, v in balances.items()]

    return {
        "period": period or "current",
        "count": len(selected),
        "income": round(income, 2),
        "expenses": round(expenses, 2),
        "net": round(income - expenses, 2),
        "by_category": categories_out,
        "top_merchants": top_merchants,
        "budgets": budgets_out,
        "accounts": accounts,
    }


def finance_summary(owner_id: str = "default", period: str = "current", recent_limit: int = 20) -> Dict[str, Any]:
    state, updated_at = _load(owner_id)
    raw_txs = _transactions(state)
    txs = sorted(raw_txs, key=lambda t: t["date"], reverse=True)
    if not state or not txs:
        return {
            "has_data": False,
            "updated_at": updated_at,
            "message": "Nessun dato nell'app Spese/Expense Tracker. L'utente deve importare un estratto conto o aggiungere movimenti nell'app (Programmi → Spese — Expense Tracker).",
        }
    names = _category_names(state)
    summary = _summary_for_period(txs, state, period)
    investments = state.get("investments") if isinstance(state.get("investments"), list) else []
    inv_events = [e for e in investments if isinstance(e, dict)]
    dividends = sum(_to_float(e.get("amountEur")) for e in inv_events if e.get("type") == "dividend")
    fees = sum(abs(_to_float(e.get("amountEur"))) for e in inv_events if e.get("type") == "fee")
    recent = [
        {
            "date": t["date"],
            "description": t["description"],
            "amount": round(t["amount"], 2),
            "currency": t["currency"],
            "category": names.get(t["category"], t["category"]),
            "account": t["account"],
        }
        for t in txs[: max(1, min(int(recent_limit or 20), 50))]
    ]
    return {
        "has_data": True,
        "updated_at": updated_at,
        "source": "Spese — Expense Tracker (app interna)",
        "totals": {
            "transactions": len(txs),
            "first_date": txs[-1]["date"] if txs else "",
            "last_date": txs[0]["date"] if txs else "",
        },
        "summary": summary,
        "monthly_last_6": _monthly_totals(txs, 6),
        "investments": {
            "events": len(inv_events),
            "positions": _positions(inv_events),
            "dividends_eur": round(dividends, 2),
            "fees_eur": round(fees, 2),
        },
        "recent_transactions": recent,
        "categories": [
            {"id": c.get("id"), "name": c.get("name"), "keywords": c.get("keywords") or []}
            for c in (state.get("categories") or [])
            if isinstance(c, dict)
        ],
    }


def search_transactions(
    owner_id: str = "default",
    query: str = "",
    category: str = "",
    date_from: str = "",
    date_to: str = "",
    account: str = "",
    min_amount: Optional[float] = None,
    max_amount: Optional[float] = None,
    limit: int = 50,
) -> Dict[str, Any]:
    state, _ = _load(owner_id)
    txs = sorted(_transactions(state), key=lambda t: t["date"], reverse=True)
    names = _category_names(state)
    q = (query or "").strip().lower()
    cat = (category or "").strip().lower()
    acc = (account or "").strip().lower()
    matches = []
    for t in txs:
        if q and q not in t["description"].lower() and q not in t["note"].lower():
            continue
        if cat and cat not in t["category"].lower() and cat not in names.get(t["category"], "").lower():
            continue
        if acc and acc not in t["account"].lower():
            continue
        if date_from and t["date"] < date_from:
            continue
        if date_to and t["date"] > date_to:
            continue
        amt = abs(t["amount"])
        if min_amount is not None and amt < float(min_amount):
            continue
        if max_amount is not None and amt > float(max_amount):
            continue
        matches.append({
            "date": t["date"],
            "description": t["description"],
            "amount": round(t["amount"], 2),
            "currency": t["currency"],
            "category_id": t["category"],
            "category": names.get(t["category"], t["category"]),
            "account": t["account"],
            "note": t["note"],
        })
    cap = max(1, min(int(limit or 50), 200))
    return {
        "count": len(matches[:cap]),
        "matching_total": len(matches),
        "total_in_app": len(txs),
        "transactions": matches[:cap],
    }
