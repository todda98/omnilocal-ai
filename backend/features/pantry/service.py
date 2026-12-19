"""Logica di dominio della Dispensa: scorte, soglie, scadenze, bozze confermate."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from . import repository as repo

CATEGORIES = [
    "Freschi", "Dispensa", "Frutta e verdura", "Carne e pesce", "Latticini",
    "Surgelati", "Bevande", "Snack", "Pulizia casa", "Igiene persona", "Altro",
]
DEFAULT_SHELF_LIFE_DAYS = 5


class ItemNotFoundError(ValueError):
    """Articolo non trovato in dispensa (sottoclasse di ValueError per retrocompatibilità)."""


def _today() -> date:
    return datetime.now(timezone.utc).date()


def _parse_date(value: str) -> Optional[date]:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except Exception:
        return None


def enrich_item(item: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(item)
    qty = float(out.get("quantity") or 0)
    threshold = float(out.get("min_threshold") or 0)
    out["quantity"] = qty
    out["min_threshold"] = threshold
    out["out_of_stock"] = qty <= 0
    out["low"] = qty <= threshold if threshold > 0 else qty <= 0
    exp = _parse_date(str(out.get("expires_on") or ""))
    days_left: Optional[int] = (exp - _today()).days if exp else None
    out["days_left"] = days_left
    out["expired"] = bool(days_left is not None and days_left < 0)
    out["expiring"] = bool(days_left is not None and 0 <= days_left <= DEFAULT_SHELF_LIFE_DAYS)
    out["status"] = (
        "out" if out["out_of_stock"] else
        "expired" if out["expired"] else
        "low" if out["low"] else
        "expiring" if out["expiring"] else "ok"
    )
    return out


def list_items(owner_id: str = "default") -> List[Dict[str, Any]]:
    return [enrich_item(i) for i in repo.list_items(owner_id)]


def find_item(key: str, owner_id: str = "default") -> Optional[Dict[str, Any]]:
    key = (key or "").strip()
    if not key:
        return None
    item = repo.get_item(key, owner_id)
    if item:
        return item
    return repo.find_item_by_name(key, owner_id)


def build_alerts(owner_id: str = "default", days: Optional[int] = None) -> List[Dict[str, Any]]:
    horizon = DEFAULT_SHELF_LIFE_DAYS if days is None else max(0, min(int(days), 365))
    alerts: List[Dict[str, Any]] = []
    for item in list_items(owner_id):
        qty = float(item.get("quantity") or 0)
        threshold = float(item.get("min_threshold") or 0)
        unit = item.get("unit") or "pz"
        if qty <= 0:
            alerts.append({
                "type": "out_of_stock", "severity": "high", "item_id": item["id"],
                "name": item["name"],
                "message": f"{item['name']}: esaurito, da ricomprare",
                "suggested_quantity": max(1, threshold or 1), "unit": unit,
            })
        elif qty <= threshold:
            alerts.append({
                "type": "low_stock", "severity": "medium", "item_id": item["id"],
                "name": item["name"],
                "message": f"{item['name']}: restano {qty:g} {unit} (soglia {threshold:g})",
                "suggested_quantity": max(1, threshold - qty), "unit": unit,
            })
        exp = _parse_date(str(item.get("expires_on") or ""))
        if exp:
            left = (exp - _today()).days
            if left < 0:
                alerts.append({
                    "type": "expired", "severity": "high", "item_id": item["id"],
                    "name": item["name"],
                    "message": f"{item['name']}: scaduto il {exp.isoformat()} ({abs(left)} gg fa)",
                    "suggested_quantity": 0, "unit": unit,
                })
            elif left <= horizon:
                alerts.append({
                    "type": "expiring", "severity": "medium", "item_id": item["id"],
                    "name": item["name"],
                    "message": f"{item['name']}: scade {exp.isoformat()} (tra {left} gg)",
                    "suggested_quantity": 0, "unit": unit,
                })
    rank = {"high": 0, "medium": 1, "low": 2}
    alerts.sort(key=lambda a: (rank.get(a["severity"], 3), a["type"], a["name"]))
    return alerts


def _summary(owner_id: str, items: List[Dict[str, Any]]) -> Dict[str, int]:
    shopping = repo.list_shopping(owner_id)
    return {
        "total_items": len(items),
        "low_stock": sum(1 for i in items if i["low"] and not i["out_of_stock"]),
        "out_of_stock": sum(1 for i in items if i["out_of_stock"]),
        "expiring": sum(1 for i in items if i["expiring"]),
        "expired": sum(1 for i in items if i["expired"]),
        "shopping_pending": sum(1 for s in shopping if not s.get("checked")),
    }


def overview(owner_id: str = "default") -> Dict[str, Any]:
    items = list_items(owner_id)
    shopping = repo.list_shopping(owner_id)
    return {
        "items": items,
        "shopping_list": shopping,
        "movements": repo.list_movements(owner_id, limit=30),
        "alerts": build_alerts(owner_id),
        "summary": _summary(owner_id, items),
        "categories": CATEGORIES,
    }


def alerts_payload(owner_id: str = "default", days: Optional[int] = None) -> Dict[str, Any]:
    items = list_items(owner_id)
    alerts = build_alerts(owner_id, days=days)
    summary = _summary(owner_id, items)
    return {
        "alerts": alerts,
        "count": len(alerts),
        "high": sum(1 for a in alerts if a["severity"] == "high"),
        "summary": summary,
    }


def add_item(owner_id: str, data: Dict[str, Any], source: str = "ui") -> Dict[str, Any]:
    name = str(data.get("name") or "").strip()
    if not name:
        raise ValueError("Il nome dell'articolo è obbligatorio")
    existing = repo.find_item_by_name(name, owner_id)
    qty = float(data.get("quantity") if data.get("quantity") is not None else 1)
    unit = str(data.get("unit") or "pz").strip() or "pz"
    if existing and str(existing.get("unit") or "pz") == unit:
        new_qty = float(existing.get("quantity") or 0) + qty
        patch: Dict[str, Any] = {"quantity": new_qty}
        cat_val = str(data.get("category") or "").strip()
        existing_cat = str(existing.get("category") or "").strip()
        if cat_val and not (cat_val == "Altro" and existing_cat and existing_cat != "Altro"):
            patch["category"] = cat_val
        min_th = data.get("min_threshold")
        if min_th is not None and (float(min_th) > 0 or float(existing.get("min_threshold") or 0) <= 0):
            patch["min_threshold"] = float(min_th)
        for key in ("expires_on", "note", "location"):
            if data.get(key) not in (None, ""):
                patch[key] = data[key]
        item = repo.update_item(existing["id"], owner_id, patch)
        repo.add_movement(owner_id, existing["id"], name, "add", qty, unit, f"aggiunta ({source})")
        return enrich_item(item or existing)
    created = repo.insert_item(owner_id, {
        "name": name, "category": data.get("category") or "Altro", "quantity": qty,
        "unit": unit, "min_threshold": float(data.get("min_threshold") or 0),
        "expires_on": data.get("expires_on") or "", "note": data.get("note") or "",
        "location": data.get("location") or "",
    })
    repo.add_movement(owner_id, created["id"], name, "add", qty, unit, f"carico iniziale ({source})")
    return enrich_item(created)


def preview_consume(owner_id: str, key: str, quantity: float, unit: str = "", note: str = "") -> Dict[str, Any]:
    item = find_item(key, owner_id)
    if not item:
        return {"needs_confirmation": False, "ok": False, "error": f"Articolo '{key}' non trovato in dispensa."}
    current = float(item.get("quantity") or 0)
    item_unit = str(item.get("unit") or "pz")
    requested = float(quantity or 0)
    resulting = max(0.0, current - requested)
    warning = ""
    if requested > current:
        warning = f"Attenzione: disponibili solo {current:g} {item_unit}; verranno scalati {current:g}."
    return {
        "needs_confirmation": True,
        "ok": True,
        "kind": "consume",
        "item_id": item["id"],
        "name": item["name"],
        "current_quantity": current,
        "requested": requested,
        "resulting_quantity": resulting,
        "unit": item_unit,
        "requested_unit": unit or item_unit,
        "warning": warning,
        "message": (
            f"Confermi di scalare {min(requested, current):g} {item_unit} da "
            f"'{item['name']}' (rimarranno {resulting:g} {item_unit})?"
        ),
    }


def consume_item(owner_id: str, key: str, quantity: float, unit: str = "", note: str = "",
                 confirmed: bool = True, source: str = "ui") -> Dict[str, Any]:
    if quantity <= 0:
        raise ValueError("La quantità da scalare deve essere maggiore di zero")
    item = find_item(key, owner_id)
    if not item:
        raise ValueError(f"Articolo '{key}' non trovato in dispensa")
    current = float(item.get("quantity") or 0)
    item_unit = str(item.get("unit") or "pz")
    if current <= 0:
        raise ValueError(f"'{item['name']}' è già esaurito")
    requested = float(quantity)
    applied = min(requested, current)
    if not confirmed:
        return preview_consume(owner_id, item["id"], requested, unit, note)
    updated = repo.update_item(item["id"], owner_id, {"quantity": max(0.0, current - applied)})
    repo.add_movement(
        owner_id, item["id"], item["name"], "consume", -applied, item_unit,
        note or f"consumo ({source})",
    )
    result = enrich_item(updated or item)
    result["applied_quantity"] = applied
    result["warning"] = (
        f"Disponibili solo {current:g} {item_unit}: scalati {applied:g}." if requested > current else ""
    )
    return result


def patch_item(owner_id: str, item_id: str, fields: Dict[str, Any]) -> Dict[str, Any]:
    item = find_item(item_id, owner_id)
    if not item:
        raise ItemNotFoundError("Articolo non trovato in dispensa")
    patch = dict(fields)
    if patch.get("name") is not None:
        clean_name = str(patch["name"]).strip()
        if not clean_name:
            raise ValueError("Il nome dell'articolo non può essere vuoto")
        patch["name"] = clean_name
    if patch.get("quantity") is not None:
        new_qty = float(patch["quantity"])
        delta = new_qty - float(item.get("quantity") or 0)
        if abs(delta) > 1e-9:
            repo.add_movement(
                owner_id, item["id"], patch.get("name") or item["name"], "update",
                delta, patch.get("unit") or item.get("unit") or "pz", "modifica manuale",
            )
    updated = repo.update_item(item["id"], owner_id, patch)
    return enrich_item(updated or item)


def delete_item(owner_id: str, item_id: str) -> bool:
    return repo.delete_item(item_id, owner_id)


def apply_draft(owner_id: str, draft: Any) -> Dict[str, Any]:
    """Anteprima o conferma esplicita di add/consume/update."""
    kind = draft.kind
    if kind == "add":
        clean_name = str(draft.name or "").strip()
        if not clean_name:
            return {"needs_confirmation": False, "ok": False, "error": "Il nome dell'articolo è obbligatorio."}
        qty_val = float(draft.quantity) if (draft.quantity is not None and draft.quantity > 0) else 1.0
        candidate = {
            "name": clean_name, "category": str(draft.category or "").strip(),
            "quantity": qty_val,
            "unit": draft.unit or "pz", "min_threshold": draft.min_threshold,
            "expires_on": draft.expires_on, "note": draft.note, "location": draft.location,
        }
        if not draft.confirmed:
            existing = repo.find_item_by_name(clean_name, owner_id)
            same_unit = bool(existing and str(existing.get("unit") or "pz") == candidate["unit"])
            resulting = (float(existing.get("quantity") or 0) if same_unit else 0.0) + candidate["quantity"]
            return {
                "needs_confirmation": True, "ok": True, "kind": "add",
                "name": candidate["name"], "quantity": candidate["quantity"],
                "unit": candidate["unit"], "resulting_quantity": resulting,
                "existing": same_unit,
                "message": f"Confermi di aggiungere {candidate['quantity']:g} {candidate['unit']} di '{candidate['name']}' in dispensa?",
            }
        return {"needs_confirmation": False, "ok": True, "item": add_item(owner_id, candidate, source="draft")}
    if kind == "consume":
        consume_qty = float(draft.quantity or 0)
        if consume_qty <= 0:
            return {"needs_confirmation": False, "ok": False, "error": "La quantità da scalare deve essere maggiore di zero."}
        item = find_item(draft.item_id or draft.name, owner_id)
        if not item:
            return preview_consume(owner_id, draft.item_id or draft.name, consume_qty, draft.unit, draft.note)
        if float(item.get("quantity") or 0) <= 0:
            return {"needs_confirmation": False, "ok": False, "error": f"'{item['name']}' è già esaurito."}
        preview = preview_consume(owner_id, item["id"], consume_qty, draft.unit, draft.note)
        if not draft.confirmed or not preview.get("needs_confirmation"):
            return preview
        return {"needs_confirmation": False, "ok": True, "item": consume_item(owner_id, item["id"], consume_qty, draft.unit, draft.note, confirmed=True, source="draft")}
    if kind == "update":
        item = find_item(draft.item_id or draft.name, owner_id)
        if not item:
            return {"ok": False, "error": f"Articolo '{draft.item_id or draft.name}' non trovato."}
        fields: Dict[str, Any] = {}
        if draft.name:
            fields["name"] = draft.name
        if draft.quantity is not None:
            fields["quantity"] = draft.quantity
        if draft.unit:
            fields["unit"] = draft.unit
        if draft.category:
            fields["category"] = draft.category
        if draft.min_threshold is not None:
            fields["min_threshold"] = draft.min_threshold
        if draft.expires_on:
            fields["expires_on"] = draft.expires_on
        if draft.location:
            fields["location"] = draft.location
        if draft.note:
            fields["note"] = draft.note
        if not draft.confirmed:
            return {
                "needs_confirmation": True, "ok": True, "kind": "update",
                "item_id": item["id"], "name": item["name"], "changes": fields,
                "message": f"Confermi le modifiche a '{item['name']}'?",
            }
        return {"needs_confirmation": False, "ok": True, "item": patch_item(owner_id, item["id"], fields)}
    raise ValueError("Tipo di bozza non valido")


# --- Lista spesa --------------------------------------------------------------

def shopping_add(owner_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    name = str(data.get("name") or "").strip()
    if not name:
        raise ValueError("Il nome dell'articolo è obbligatorio")
    qty = float(data.get("quantity") if data.get("quantity") is not None else 1)
    unit = str(data.get("unit") or "pz").strip() or "pz"
    for existing in repo.list_shopping(owner_id):
        if not existing.get("checked") and str(existing.get("name") or "").lower() == name.lower():
            updated = repo.update_shopping(existing["id"], owner_id, {"quantity": float(existing.get("quantity") or 0) + qty})
            return updated or existing
    return repo.insert_shopping(owner_id, {
        "name": name, "quantity": qty, "unit": unit,
        "category": data.get("category") or "Altro",
        "note": data.get("note") or "", "source": data.get("source") or "manual",
    })


def shopping_patch(owner_id: str, item_id: str, fields: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    patch = dict(fields)
    if "name" in patch and patch["name"] is not None:
        clean_name = str(patch["name"]).strip()
        if not clean_name:
            raise ValueError("Il nome dell'articolo non può essere vuoto")
        patch["name"] = clean_name
    return repo.update_shopping(item_id, owner_id, patch)


def shopping_delete(owner_id: str, item_id: str) -> bool:
    return repo.delete_shopping(item_id, owner_id)


def shopping_from_low(owner_id: str = "default") -> Dict[str, Any]:
    added = 0
    existing_unchecked = {
        str(s.get("name") or "").strip().lower(): s
        for s in repo.list_shopping(owner_id)
        if not s.get("checked")
    }
    for item in list_items(owner_id):
        if item["low"] or item["out_of_stock"]:
            qty = max(1.0, float(item.get("min_threshold") or 0) - float(item.get("quantity") or 0))
            if float(item.get("quantity") or 0) > 0:
                qty = max(1.0, float(item.get("min_threshold") or 1))
            key = str(item["name"]).strip().lower()
            cur = existing_unchecked.get(key)
            if cur is not None:
                cur_qty = float(cur.get("quantity") or 0)
                if qty > cur_qty:
                    repo.update_shopping(cur["id"], owner_id, {"quantity": qty})
                continue
            created = shopping_add(owner_id, {
                "name": item["name"], "quantity": qty, "unit": item.get("unit") or "pz",
                "category": item.get("category") or "Altro", "source": "pantry",
                "note": "Scorta in esaurimento",
            })
            existing_unchecked[key] = created
            added += 1
    return {"added": added, "shopping_list": repo.list_shopping(owner_id)}


def shopping_clear_checked(owner_id: str = "default") -> int:
    return repo.clear_checked_shopping(owner_id)


def expiring_soon(owner_id: str = "default", days: int = 5) -> List[Dict[str, Any]]:
    cutoff = _today() + timedelta(days=max(0, days))
    out = []
    for item in list_items(owner_id):
        exp = _parse_date(str(item.get("expires_on") or ""))
        if exp and exp <= cutoff:
            out.append(item)
    return out
