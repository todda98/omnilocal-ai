"""API REST per lo stato delle app web interne (montate su /api/apps)."""
from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from . import factory, market, service

router = APIRouter(prefix="/api/apps", tags=["apps"])


class StateIn(BaseModel):
    state: Any = Field(default_factory=dict)


class FactoryCreateIn(BaseModel):
    name: str
    description: str = ""
    slug: str = ""
    template: str = "static"


class FactoryFilesIn(BaseModel):
    files: Dict[str, str] = Field(default_factory=dict)


@router.post("/factory/create")
def factory_create(req: FactoryCreateIn, owner_id: str = Query("default")) -> Dict[str, Any]:
    try:
        return factory.create_app(owner_id, req.name, req.description, req.slug or None, req.template)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/factory/{slug}/files")
def factory_write_files(slug: str, req: FactoryFilesIn, owner_id: str = Query("default")) -> Dict[str, Any]:
    try:
        return factory.write_files(owner_id, slug, req.files)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/factory/apps")
def factory_list(owner_id: str = Query("default")) -> Dict[str, Any]:
    return {"apps": factory.list_generated(owner_id)}


@router.get("/{app_id}/state")
def app_state_get(app_id: str, owner_id: str = Query("default")) -> Dict[str, Any]:
    row = service.get_state(owner_id, app_id)
    if not row:
        return {"state": None, "updated_at": None}
    return row


@router.put("/{app_id}/state")
def app_state_put(app_id: str, req: StateIn, owner_id: str = Query("default")) -> Dict[str, Any]:
    try:
        return service.save_state(owner_id, app_id, req.state)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/expense-tracker/quotes")
def expense_tracker_quotes(body: Dict[str, Any]) -> Dict[str, Any]:
    positions = body.get("positions") if isinstance(body, dict) else []
    if not isinstance(positions, list):
        positions = []
    return market.handle_quotes(positions)


@router.post("/expense-tracker/history")
def expense_tracker_history(body: Dict[str, Any]) -> Dict[str, Any]:
    positions = body.get("positions") if isinstance(body, dict) else []
    if not isinstance(positions, list):
        positions = []
    from_month = body.get("from") if isinstance(body, dict) else ""
    return market.handle_history(positions, str(from_month or ""))


@router.get("/expense-tracker/summary")
def expense_tracker_summary(
    owner_id: str = Query("default"),
    period: str = Query("current"),
) -> Dict[str, Any]:
    return service.finance_summary(owner_id, period)
