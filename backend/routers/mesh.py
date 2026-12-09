"""Router: GPU mesh decentralizzata (worker isolato, relay E2EE, dispatch job)."""
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, WebSocket
from pydantic import BaseModel

from mesh_relay import dispatch_mesh_job_e2ee, mesh_hub, mesh_worker
from worker_security import get_node_role, is_worker_role

router = APIRouter()

class MeshWorkerStartRequest(BaseModel):
    relay_url: str = "ws://127.0.0.1:8000/ws/mesh/worker"
    worker_mode: Optional[str] = "auto"

class MeshRelayForwardRequest(BaseModel):
    requester_id: str
    requester_pub_b64: str
    kind: str
    target_peer_id: Optional[str] = None
    envelope: Dict[str, str]

class MeshDispatchRequest(BaseModel):
    kind: str = "llm_chat"
    payload: Dict[str, Any]
    target_peer_id: Optional[str] = None
    relay_http_url: Optional[str] = None

@router.websocket("/ws/mesh/worker")
async def ws_mesh_worker(websocket: WebSocket):
    """Tunnel inverso WebSocket per registrare nodi Worker dietro NAT domestico."""
    await mesh_hub.handle_worker_websocket(websocket)

@router.get("/api/mesh/status")
def api_mesh_status():
    ws_stat = mesh_worker.status()
    ledger = mesh_hub.ledger.get_node_stats(mesh_worker.node_id) if not is_worker_role() else None
    return {
        "worker": ws_stat,
        "ledger": ledger,
        "peers_online": len(mesh_hub.peers),
    }

@router.get("/api/mesh/peers")
def api_mesh_peers():
    return {"peers": mesh_hub.list_peers()}

@router.post("/api/mesh/worker/start")
async def api_mesh_worker_start(req: MeshWorkerStartRequest):
    return {"success": True, "worker": mesh_worker.start(req.relay_url, req.worker_mode)}

@router.post("/api/mesh/worker/stop")
def api_mesh_worker_stop():
    return {"success": True, "worker": mesh_worker.stop()}

@router.post("/api/mesh/relay/forward")
async def api_mesh_relay_forward(req: MeshRelayForwardRequest):
    try:
        return await mesh_hub.forward_encrypted_job(
            requester_id=req.requester_id,
            requester_pub_b64=req.requester_pub_b64,
            kind=req.kind,
            envelope=req.envelope,
            target_peer_id=req.target_peer_id,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/api/mesh/dispatch")
async def api_mesh_dispatch(req: MeshDispatchRequest):
    try:
        return await dispatch_mesh_job_e2ee(
            kind=req.kind,
            payload=req.payload,
            target_peer_id=req.target_peer_id,
            relay_http_url=req.relay_http_url,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

