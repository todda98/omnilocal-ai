"""Strumenti agente per la Dispensa (usati da pc_agent).

Ogni mutazione delle scorte passa da una bozza: senza `confirmed=true` lo
strumento restituisce solo l'anteprima e l'agente deve mostrarla all'utente e
chiedere il permesso prima di richiamarlo.
"""
from __future__ import annotations

import json
import math
import re
from typing import Any, Dict, Optional

from . import ingest, service
from .schemas import DraftRequest

TOOL_NAMES = {
    "pantry_list", "pantry_add", "pantry_consume", "pantry_update",
    "pantry_low_stock", "shopping_add",
}


def _dumps(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)


def _parse_qty(raw: Any, default: Optional[float] = None) -> Optional[float]:
    """Converte quantita' anche in formato italiano ('1,5', '2 litri') senza sollevare ValueError."""
    if raw is None or raw == "" or isinstance(raw, bool):
        return default
    if isinstance(raw, (int, float)):
        val = float(raw)
        return max(0.0, val) if math.isfinite(val) else default
    s = str(raw).strip().replace(",", ".")
    try:
        val = float(s)
        return max(0.0, val) if math.isfinite(val) else default
    except ValueError:
        m = re.search(r"-?\d+(?:\.\d+)?", s)
        if m:
            try:
                val = float(m.group(0))
                return max(0.0, val) if math.isfinite(val) else default
            except ValueError:
                pass
    return default


def _parse_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        return val.strip().lower() in {"true", "1", "yes", "si", "sì", "on"}
    if isinstance(val, (int, float)):
        return val != 0
    return False


def _parse_days(raw: Any) -> Optional[int]:
    if raw is None or raw == "" or isinstance(raw, bool):
        return None
    try:
        return int(float(str(raw).strip().replace(",", ".")))
    except (TypeError, ValueError):
        return None


def _confirmed(args: Dict[str, Any]) -> bool:
    return _parse_bool(args.get("confirmed", False))


def handle_tool(name: str, args: Dict[str, Any], owner_id: str = "default") -> Optional[str]:
    if name not in TOOL_NAMES:
        return None
    args = args or {}
    if name == "pantry_list":
        query = str(args.get("query") or "").strip().lower()
        items = service.list_items(owner_id)
        if query:
            items = [
                i for i in items
                if query in str(i.get("name", "")).lower()
                or query in str(i.get("category", "")).lower()
                or query in str(i.get("location", "")).lower()
            ]
        if _parse_bool(args.get("low_only")):
            items = [i for i in items if i["low"] or i["expired"]]
        return _dumps({
            "count": len(items),
            "items": [
                {
                    "id": i["id"], "name": i["name"], "quantity": i["quantity"],
                    "unit": i["unit"], "category": i["category"],
                    "min_threshold": i["min_threshold"], "location": i["location"],
                    "expires_on": i["expires_on"], "status": i["status"],
                    "days_left": i["days_left"],
                }
                for i in items
            ],
            "summary": {"total": len(items), "alerts": len(service.build_alerts(owner_id))},
        })
    if name == "pantry_low_stock":
        return _dumps(service.alerts_payload(owner_id, days=_parse_days(args.get("days"))))
    if name == "pantry_add":
        qty = _parse_qty(args.get("quantity"), default=1.0)
        raw_cat = str(args.get("category") or "").strip()
        req = DraftRequest(
            kind="add", name=str(args.get("name") or "").strip(),
            quantity=qty if (qty is not None and qty > 0) else 1.0,
            unit=ingest._normalize_unit(args.get("unit") or "pz"),
            category=ingest._normalize_category(raw_cat) if raw_cat else "",
            min_threshold=_parse_qty(args.get("min_threshold"), default=None),
            expires_on=str(args.get("expires_on") or ""),
            location=str(args.get("location") or ""),
            note=str(args.get("note") or ""),
            confirmed=_confirmed(args),
        )
        try:
            res = service.apply_draft(owner_id, req)
        except ValueError as exc:
            return _dumps({"ok": False, "error": str(exc)})
        if res.get("needs_confirmation"):
            res["next_step"] = "Mostra questa anteprima all'utente e chiama di nuovo pantry_add con confirmed=true SOLO dopo la sua conferma esplicita."
        return _dumps(res)
    if name == "pantry_consume":
        raw_unit = str(args.get("unit") or "").strip()
        req = DraftRequest(
            kind="consume", item_id=str(args.get("item_id") or ""),
            name=str(args.get("name") or ""),
            quantity=_parse_qty(args.get("quantity"), default=0.0) or 0.0,
            unit=ingest._normalize_unit(raw_unit) if raw_unit else "",
            note=str(args.get("note") or ""),
            confirmed=_confirmed(args),
        )
        try:
            res = service.apply_draft(owner_id, req)
        except ValueError as exc:
            return _dumps({"ok": False, "error": str(exc)})
        if res.get("needs_confirmation"):
            res["next_step"] = "Mostra questa anteprima all'utente e chiama di nuovo pantry_consume con confirmed=true SOLO dopo la sua conferma esplicita."
        return _dumps(res)
    if name == "pantry_update":
        raw_unit = str(args.get("unit") or "").strip()
        raw_cat = str(args.get("category") or "").strip()
        req = DraftRequest(
            kind="update", item_id=str(args.get("item_id") or ""),
            name=str(args.get("replacement_name") or ""),
            quantity=_parse_qty(args.get("quantity"), default=None),
            unit=ingest._normalize_unit(raw_unit) if raw_unit else "",
            category=ingest._normalize_category(raw_cat) if raw_cat else "",
            min_threshold=_parse_qty(args.get("min_threshold"), default=None),
            expires_on=str(args.get("expires_on") or ""),
            location=str(args.get("location") or ""),
            note=str(args.get("note") or ""),
            confirmed=_confirmed(args),
        )
        # Per l'update il nome serve a identificare l'articolo, non a rinominarlo.
        target = str(args.get("name") or args.get("item_id") or "")
        if target and not req.item_id:
            req.item_id = target
        try:
            res = service.apply_draft(owner_id, req)
        except ValueError as exc:
            return _dumps({"ok": False, "error": str(exc)})
        if res.get("needs_confirmation"):
            res["next_step"] = "Mostra questa anteprima all'utente e chiama di nuovo pantry_update con confirmed=true SOLO dopo la sua conferma esplicita."
        return _dumps(res)
    if name == "shopping_add":
        raw_cat = str(args.get("category") or "").strip()
        try:
            item = service.shopping_add(owner_id, {
                "name": args.get("name") or "", "quantity": _parse_qty(args.get("quantity"), default=1.0) or 1.0,
                "unit": ingest._normalize_unit(args.get("unit") or "pz"),
                "category": ingest._normalize_category(raw_cat) if raw_cat else "Altro",
                "note": args.get("note") or "", "source": args.get("source") or "agent",
            })
        except ValueError as exc:
            return _dumps({"ok": False, "added": False, "error": str(exc)})
        return _dumps({"added": True, "item": item, "message": "Aggiunto alla lista della spesa."})
    return None
