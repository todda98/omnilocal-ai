"""Strumenti agente per la Dispensa (usati da pc_agent).

Ogni mutazione delle scorte passa da una bozza: senza `confirmed=true` lo
strumento restituisce solo l'anteprima e l'agente deve mostrarla all'utente e
chiedere il permesso prima di richiamarlo.
"""
from __future__ import annotations

import json
from typing import Any, Dict, Optional

from . import service
from .schemas import DraftRequest

TOOL_NAMES = {
    "pantry_list", "pantry_add", "pantry_consume", "pantry_update",
    "pantry_low_stock", "shopping_add",
}


def _dumps(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)


def _confirmed(args: Dict[str, Any]) -> bool:
    val = args.get("confirmed", False)
    if isinstance(val, str):
        return val.strip().lower() in {"true", "1", "yes", "si", "sì"}
    return bool(val)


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
        if args.get("low_only"):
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
        return _dumps(service.alerts_payload(owner_id, days=args.get("days")))
    if name == "pantry_add":
        req = DraftRequest(
            kind="add", name=str(args.get("name") or "").strip(),
            quantity=float(args.get("quantity") or 1),
            unit=str(args.get("unit") or "pz"),
            category=str(args.get("category") or "Altro"),
            min_threshold=args.get("min_threshold"),
            expires_on=str(args.get("expires_on") or ""),
            location=str(args.get("location") or ""),
            note=str(args.get("note") or ""),
            confirmed=_confirmed(args),
        )
        res = service.apply_draft(owner_id, req)
        if res.get("needs_confirmation"):
            res["next_step"] = "Mostra questa anteprima all'utente e chiama di nuovo pantry_add con confirmed=true SOLO dopo la sua conferma esplicita."
        return _dumps(res)
    if name == "pantry_consume":
        req = DraftRequest(
            kind="consume", item_id=str(args.get("item_id") or ""),
            name=str(args.get("name") or ""), quantity=float(args.get("quantity") or 0),
            unit=str(args.get("unit") or ""), note=str(args.get("note") or ""),
            confirmed=_confirmed(args),
        )
        res = service.apply_draft(owner_id, req)
        if res.get("needs_confirmation"):
            res["next_step"] = "Mostra questa anteprima all'utente e chiama di nuovo pantry_consume con confirmed=true SOLO dopo la sua conferma esplicita."
        return _dumps(res)
    if name == "pantry_update":
        req = DraftRequest(
            kind="update", item_id=str(args.get("item_id") or ""),
            name=str(args.get("replacement_name") or ""),
            quantity=float(args.get("quantity") or 0),
            unit=str(args.get("unit") or ""),
            category=str(args.get("category") or ""),
            min_threshold=args.get("min_threshold"),
            expires_on=str(args.get("expires_on") or ""),
            location=str(args.get("location") or ""),
            note=str(args.get("note") or ""),
            confirmed=_confirmed(args),
        )
        # Per l'update il nome serve a identificare l'articolo, non a rinominarlo.
        target = str(args.get("name") or args.get("item_id") or "")
        if target and not req.item_id:
            req.item_id = target
        res = service.apply_draft(owner_id, req)
        if res.get("needs_confirmation"):
            res["next_step"] = "Mostra questa anteprima all'utente e chiama di nuovo pantry_update con confirmed=true SOLO dopo la sua conferma esplicita."
        return _dumps(res)
    if name == "shopping_add":
        item = service.shopping_add(owner_id, {
            "name": args.get("name") or "", "quantity": args.get("quantity", 1),
            "unit": args.get("unit") or "pz", "category": args.get("category") or "Altro",
            "note": args.get("note") or "", "source": args.get("source") or "agent",
        })
        return _dumps({"added": True, "item": item, "message": "Aggiunto alla lista della spesa."})
    return None
