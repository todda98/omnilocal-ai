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
    try:
        return service.build_dataset(owner_id, max_examples=int(body.get("max_examples") or 500), trigger="manual")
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
    try:
        return service.activate_adapter(owner_id, str(body.get("adapter_path") or ""), float(body.get("scale") or 1.0))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/deactivate")
def training_deactivate() -> Dict[str, Any]:
    return service.deactivate_adapter()


@router.get("/runs")
def training_runs(owner_id: str = Query("default"), limit: int = Query(30)) -> Dict[str, Any]:
    return {"runs": service.list_runs(owner_id, limit=limit)}
