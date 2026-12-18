"""API REST dei Programmi (montate su /api/programs)."""
from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Query

from . import service
from .schemas import ProgramIn, ProgramPatch, RunRequest

router = APIRouter(prefix="/api/programs", tags=["programs"])


@router.get("/overview")
def programs_overview(owner_id: str = Query("default")) -> Dict[str, Any]:
    return service.overview(owner_id)


@router.post("")
def programs_create(req: ProgramIn, owner_id: str = Query("default")) -> Dict[str, Any]:
    try:
        return {"program": service.create_program(owner_id, req.model_dump())}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/{program_id}")
def programs_patch(program_id: str, req: ProgramPatch, owner_id: str = Query("default")) -> Dict[str, Any]:
    try:
        return {"program": service.patch_program(owner_id, program_id, req.model_dump(exclude_none=True))}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/{program_id}")
def programs_delete(program_id: str, owner_id: str = Query("default")) -> Dict[str, Any]:
    try:
        deleted = service.delete_program(owner_id, program_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not deleted:
        raise HTTPException(status_code=404, detail="Programma non trovato")
    return {"deleted": True, "id": program_id}


@router.post("/{program_id}/run")
def programs_run(program_id: str, req: RunRequest, owner_id: str = Query("default")) -> Dict[str, Any]:
    try:
        return service.run_program(owner_id, program_id, approved=req.approved)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/{program_id}/discover")
async def programs_discover(program_id: str, owner_id: str = Query("default")) -> Dict[str, Any]:
    try:
        return await service.discover_program_mcp(owner_id, program_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/{program_id}/runs")
def programs_runs(program_id: str, owner_id: str = Query("default"), limit: int = Query(20, ge=1, le=100)) -> Dict[str, Any]:
    return {"runs": service.list_runs(owner_id, program_id, limit)}
