"""API REST per il training personale mensile (`/api/training`)."""
from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Query

from . import service

router = APIRouter(prefix="/api/training", tags=["training"])


@router.get("/status")
def training_status(owner_id: str = Query("default")) -> Dict[str, Any]:
    return service.status(owner_id)


@router.patch("/settings")
def training_settings(patch: Dict[str, Any], owner_id: str = Query("default")) -> Dict[str, Any]:
    try:
        return {"ok": True, "settings": service.update_settings(owner_id, patch or {})}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/examples")
def training_examples(owner_id: str = Query("default")) -> Dict[str, Any]:
    return {"examples": service.list_examples(owner_id)}


@router.post("/examples")
def training_example_add(body: Dict[str, Any], owner_id: str = Query("default")) -> Dict[str, Any]:
    try:
        item = service.add_example(
            owner_id,
            str(body.get("prompt") or body.get("user") or ""),
            str(body.get("response") or body.get("assistant") or ""),
        )
        return {"ok": True, "example": item}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/examples/{example_id}")
def training_example_update(example_id: str, body: Dict[str, Any], owner_id: str = Query("default")) -> Dict[str, Any]:
    try:
        return {"ok": True, "example": service.update_example(owner_id, example_id, body or {})}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/examples/{example_id}")
def training_example_delete(example_id: str, owner_id: str = Query("default")) -> Dict[str, Any]:
    return {"ok": service.delete_example(owner_id, example_id)}


@router.post("/dataset/build")
def training_build_dataset(body: Optional[Dict[str, Any]] = None, owner_id: str = Query("default")) -> Dict[str, Any]:
    body = body or {}
    raw_max = body.get("max_examples")
    if raw_max is None or raw_max == "":
        max_examples = 500
    else:
        try:
            max_examples = int(raw_max)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="max_examples deve essere un intero positivo")
        if max_examples < 1 or max_examples > 10000:
            raise HTTPException(status_code=400, detail="max_examples deve essere compreso tra 1 e 10000")
    try:
        return service.build_dataset(owner_id, max_examples=max_examples, trigger="manual")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/train")
def training_launch(body: Optional[Dict[str, Any]] = None, owner_id: str = Query("default")) -> Dict[str, Any]:
    body = body or {}
    try:
        return {"ok": True, "run": service.launch_training(owner_id, str(body.get("base_model") or ""), trigger="manual")}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/activate")
def training_activate(body: Dict[str, Any], owner_id: str = Query("default")) -> Dict[str, Any]:
    raw_scale = body.get("scale")
    if raw_scale is None or raw_scale == "":
        scale = 1.0
    else:
        try:
            scale = float(raw_scale)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="scale deve essere un numero valido")
    try:
        return service.activate_adapter(owner_id, str(body.get("adapter_path") or ""), scale)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/deactivate")
def training_deactivate() -> Dict[str, Any]:
    return service.deactivate_adapter()


@router.get("/runs")
def training_runs(owner_id: str = Query("default"), limit: int = Query(30, ge=1, le=200)) -> Dict[str, Any]:
    return {"runs": service.list_runs(owner_id, limit=limit)}
