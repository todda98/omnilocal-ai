"""API REST della Dispensa (montate su /api/pantry)."""
from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Query

from . import ingest, service
from .schemas import (
    ConsumeRequest, DraftRequest, ImportConfirmRequest, ImportPhotoRequest, ImportTextRequest,
    PantryItemIn, PantryItemPatch, ShoppingItemIn, ShoppingItemPatch,
)

router = APIRouter(prefix="/api/pantry", tags=["pantry"])


@router.get("/overview")
def pantry_overview(owner_id: str = Query("default")) -> Dict[str, Any]:
    return service.overview(owner_id)


@router.get("/alerts")
def pantry_alerts(owner_id: str = Query("default"), days: Optional[int] = Query(None)) -> Dict[str, Any]:
    return service.alerts_payload(owner_id, days)


@router.get("/items")
def pantry_items(owner_id: str = Query("default")) -> Dict[str, Any]:
    return {"items": service.list_items(owner_id)}


@router.post("/items")
def pantry_add_item(req: PantryItemIn, owner_id: str = Query("default")) -> Dict[str, Any]:
    try:
        return {"item": service.add_item(owner_id, req.model_dump(exclude_unset=True))}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/items/{item_id}")
def pantry_patch_item(item_id: str, req: PantryItemPatch, owner_id: str = Query("default")) -> Dict[str, Any]:
    try:
        return {"item": service.patch_item(owner_id, item_id, req.model_dump(exclude_none=True))}
    except service.ItemNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/items/{item_id}")
def pantry_delete_item(item_id: str, owner_id: str = Query("default")) -> Dict[str, Any]:
    if not service.delete_item(owner_id, item_id):
        raise HTTPException(status_code=404, detail="Articolo non trovato")
    return {"deleted": True, "id": item_id}


@router.post("/items/{item_id}/consume")
def pantry_consume_item(item_id: str, req: ConsumeRequest, owner_id: str = Query("default")) -> Dict[str, Any]:
    try:
        res = service.consume_item(
            owner_id, item_id, req.quantity, req.unit, req.note,
            confirmed=req.confirmed, source="ui",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"needs_confirmation": not req.confirmed, "item": res, "preview": res}


@router.post("/import/photo")
def pantry_import_photo(req: ImportPhotoRequest, owner_id: str = Query("default")) -> Dict[str, Any]:
    """Analizza una foto e restituisce le bozze di prodotto da confermare (NON scrive)."""
    try:
        items = ingest.extract_items_from_photo(req.image_data_url, req.hint)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return {"items": ingest.annotate_existing(items, owner_id), "needs_confirmation": True}


@router.post("/import/text")
def pantry_import_text(req: ImportTextRequest, owner_id: str = Query("default")) -> Dict[str, Any]:
    """Estrae bozze di prodotto da un comando vocale/testo (NON scrive)."""
    try:
        items = ingest.extract_items_from_text(req.text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return {"items": ingest.annotate_existing(items, owner_id), "needs_confirmation": True}


@router.post("/import/confirm")
def pantry_import_confirm(req: ImportConfirmRequest, owner_id: str = Query("default")) -> Dict[str, Any]:
    """Scrive in dispensa solo dopo conferma esplicita dell'utente."""
    if not req.confirmed:
        raise HTTPException(status_code=400, detail="Conferma esplicita richiesta per aggiungere articoli in dispensa.")
    if not req.items:
        raise HTTPException(status_code=400, detail="Nessun articolo da aggiungere.")
    source = "photo" if req.source == "photo" else "voice"
    added = []
    for it in req.items[:60]:
        try:
            item = service.add_item(owner_id, {
                "name": it.name, "quantity": it.quantity, "unit": it.unit,
                "category": it.category, "min_threshold": it.min_threshold if it.min_threshold > 0 else None,
                "expires_on": it.expires_on, "location": it.location, "note": it.note,
            }, source=source)
            added.append(item)
        except ValueError:
            continue
    return {"added": added, "count": len(added)}


@router.post("/drafts/confirm")
def pantry_confirm_draft(req: DraftRequest, owner_id: str = Query("default")) -> Dict[str, Any]:
    try:
        return service.apply_draft(owner_id, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/shopping")
def pantry_shopping(owner_id: str = Query("default")) -> Dict[str, Any]:
    return {"shopping_list": service.repo.list_shopping(owner_id)}


@router.post("/shopping")
def pantry_shopping_add(req: ShoppingItemIn, owner_id: str = Query("default")) -> Dict[str, Any]:
    try:
        return {"item": service.shopping_add(owner_id, req.model_dump())}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/shopping/{item_id}")
def pantry_shopping_patch(item_id: str, req: ShoppingItemPatch, owner_id: str = Query("default")) -> Dict[str, Any]:
    try:
        item = service.shopping_patch(owner_id, item_id, req.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not item:
        raise HTTPException(status_code=404, detail="Voce lista spesa non trovata")
    return {"item": item}


@router.delete("/shopping/{item_id}")
def pantry_shopping_delete(item_id: str, owner_id: str = Query("default")) -> Dict[str, Any]:
    if not service.shopping_delete(owner_id, item_id):
        raise HTTPException(status_code=404, detail="Voce lista spesa non trovata")
    return {"deleted": True, "id": item_id}


@router.post("/shopping/from-low")
def pantry_shopping_from_low(owner_id: str = Query("default")) -> Dict[str, Any]:
    return service.shopping_from_low(owner_id)


@router.post("/shopping/clear-checked")
def pantry_shopping_clear(owner_id: str = Query("default")) -> Dict[str, Any]:
    return {"removed": service.shopping_clear_checked(owner_id)}
