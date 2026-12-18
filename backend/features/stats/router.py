"""API REST della Dashboard (montate su /api/stats)."""
from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Query

from . import service
from .schemas import ManualUsageIn

router = APIRouter(prefix="/api/stats", tags=["stats"])


@router.get("/activity")
def stats_activity(owner_id: str = Query("default"), days: int = Query(365, ge=7, le=366)) -> Dict[str, Any]:
    return service.get_activity(owner_id, days)


@router.get("/resources")
def stats_resources(owner_id: str = Query("default"), hours: int = Query(24, ge=1, le=720)) -> Dict[str, Any]:
    return service.get_resources(owner_id, hours)


@router.post("/usage")
def stats_record_usage(req: ManualUsageIn, owner_id: str = Query("default")) -> Dict[str, Any]:
    return {"usage": service.record_usage(owner_id, req.model_dump())}
