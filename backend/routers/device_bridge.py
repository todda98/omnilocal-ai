"""Router: Ponte MCP Telefono-Server (Pairing, Scope, Revoca, Audit, WS Inverso)."""
from typing import Dict, Optional

from fastapi import APIRouter, HTTPException, WebSocket
from pydantic import BaseModel

import device_bridge

router = APIRouter()


class PairingStartIn(BaseModel):
    owner_id: str = "default"
    device_name: str = "Samsung Galaxy S25 Ultra"


class PairingCompleteIn(BaseModel):
    pairing_code: str
    device_name: Optional[str] = None
    platform: str = "android"
    app_version: str = "2.9.0"


class ScopesPatchIn(BaseModel):
    scopes: Dict[str, bool]


@router.post("/api/device-bridge/pairing/start")
def api_device_bridge_pairing_start(req: PairingStartIn):
    return device_bridge.start_pairing_session(owner_id=req.owner_id, device_name=req.device_name)


@router.post("/api/device-bridge/pairing/complete")
def api_device_bridge_pairing_complete(req: PairingCompleteIn):
    try:
        return device_bridge.complete_pairing_session(
            pairing_code=req.pairing_code,
            device_name=req.device_name,
            platform=req.platform,
            app_version=req.app_version,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/device-bridge/devices")
def api_device_bridge_list(owner_id: str = "default"):
    return {"devices": device_bridge.list_devices(owner_id=owner_id)}


@router.patch("/api/device-bridge/devices/{device_id}/scopes")
def api_device_bridge_patch_scopes(device_id: str, req: ScopesPatchIn):
    try:
        return {"ok": True, "device": device_bridge.update_device_scopes(device_id, req.scopes)}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/api/device-bridge/devices/{device_id}/revoke")
def api_device_bridge_revoke(device_id: str):
    if not device_bridge.revoke_device(device_id):
        raise HTTPException(status_code=404, detail="Dispositivo non trovato.")
    return {"ok": True, "revoked": True, "device_id": device_id}


@router.get("/api/device-bridge/audit")
def api_device_bridge_audit(limit: int = 50):
    return {"logs": device_bridge.list_audit_logs(limit=limit)}


@router.websocket("/ws/device/bridge")
async def ws_device_bridge(websocket: WebSocket):
    await device_bridge.device_hub.handle_ws(websocket)
