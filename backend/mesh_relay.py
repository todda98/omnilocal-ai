"""
OmniLocal AI - Edge Relay, Matchmaker, Compute Points Ledger & Reverse-Tunnel Worker
Step 1 della Phase 6 (Closed Community GPU Mesh & Compute Points):
- Tunnel inverso WebSocket in uscita dai worker (zero port-forwarding su router)
- Trasporto cieco cifrato E2EE (X25519 + AES-256-GCM)
- Registro Compute Points SQLite per scambio reciproco di potenza GPU
- Esecuzione worker isolata a ritenzione zero su disco (tempdir rimossa immediatamente)
"""

import asyncio
import base64
from contextlib import contextmanager
import json
import logging
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from fastapi import WebSocket, WebSocketDisconnect

from config import PROJECT_ROOT, get_python_executable
from llama_manager import llama_manager
from media_bootstrap import get_media_venv_python, is_media_engine_installed
from worker_security import (
    decrypt_from_peer,
    encrypt_for_peer,
    generate_x25519_keypair,
    get_node_role,
    get_worker_allowed_models,
    get_worker_mode,
    identity_register_message,
    load_or_create_node_identity,
    sign_identity_message,
    verify_identity_signature,
    validate_worker_job,
)

logger = logging.getLogger("omnilocal.mesh")

LEDGER_DB_PATH = Path(__file__).resolve().parent / "mesh_ledger.db"
DIRECT_ENGINE_SCRIPT = Path(__file__).resolve().parent / "direct_engine.py"

JOB_COSTS = {
    "llm_chat": 10,
    "image_generate": 25,
}
STARTER_COMPUTE_POINTS = 100


class ComputePointsLedger:
    """Registro persistente Compute Points su SQLite per nodi Relay / Community."""

    def __init__(self, db_path: Path = LEDGER_DB_PATH):
        self.db_path = db_path
        self._lock = threading.Lock()
        self._init_db()

    @contextmanager
    def _conn(self):
        c = sqlite3.connect(str(self.db_path), check_same_thread=False)
        c.row_factory = sqlite3.Row
        try:
            yield c
        finally:
            c.close()

    def _init_db(self) -> None:
        with self._lock:
            with self._conn() as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS mesh_nodes (
                        node_id TEXT PRIMARY KEY,
                        gpu_name TEXT,
                        vram_gb REAL DEFAULT 0,
                        points_balance INTEGER DEFAULT 100,
                        points_earned INTEGER DEFAULT 0,
                        points_spent INTEGER DEFAULT 0,
                        jobs_served INTEGER DEFAULT 0,
                        jobs_requested INTEGER DEFAULT 0,
                        updated_at REAL
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS mesh_events (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        job_id TEXT,
                        requester_id TEXT,
                        worker_id TEXT,
                        kind TEXT,
                        points INTEGER,
                        created_at REAL
                    )
                    """
                )
                conn.commit()

    def ensure_node(self, node_id: str, gpu_name: str = "Node", vram_gb: float = 0.0) -> Dict[str, Any]:
        now = time.time()
        with self._lock:
            with self._conn() as conn:
                row = conn.execute("SELECT * FROM mesh_nodes WHERE node_id = ?", (node_id,)).fetchone()
                if row is None:
                    conn.execute(
                        """
                        INSERT INTO mesh_nodes (node_id, gpu_name, vram_gb, points_balance, updated_at)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (node_id, gpu_name, round(float(vram_gb or 0), 1), STARTER_COMPUTE_POINTS, now),
                    )
                    conn.commit()
                    row = conn.execute("SELECT * FROM mesh_nodes WHERE node_id = ?", (node_id,)).fetchone()
                else:
                    conn.execute(
                        "UPDATE mesh_nodes SET gpu_name = ?, vram_gb = ?, updated_at = ? WHERE node_id = ?",
                        (gpu_name or row["gpu_name"], round(float(vram_gb or row["vram_gb"]), 1), now, node_id),
                    )
                    conn.commit()
                    row = conn.execute("SELECT * FROM mesh_nodes WHERE node_id = ?", (node_id,)).fetchone()
                return dict(row)

    def get_balance(self, node_id: str) -> int:
        info = self.ensure_node(node_id)
        return int(info.get("points_balance", 0))

    def get_node_stats(self, node_id: str) -> Dict[str, Any]:
        return self.ensure_node(node_id)

    def settle_job(self, requester_id: str, worker_id: str, job_id: str, kind: str) -> int:
        cost = int(JOB_COSTS.get(kind, 10))
        now = time.time()
        self.ensure_node(requester_id)
        self.ensure_node(worker_id)
        with self._lock:
            with self._conn() as conn:
                if requester_id != worker_id:
                    req_row = conn.execute(
                        "SELECT points_balance FROM mesh_nodes WHERE node_id = ?",
                        (requester_id,),
                    ).fetchone()
                    bal = int(req_row["points_balance"]) if req_row else 0
                    if bal < cost:
                        raise ValueError(f"Compute Points insufficienti ({bal} < {cost}).")
                    conn.execute(
                        """
                        UPDATE mesh_nodes
                        SET points_balance = points_balance - ?, points_spent = points_spent + ?,
                            jobs_requested = jobs_requested + 1, updated_at = ?
                        WHERE node_id = ?
                        """,
                        (cost, cost, now, requester_id),
                    )
                else:
                    conn.execute(
                        "UPDATE mesh_nodes SET jobs_requested = jobs_requested + 1, updated_at = ? WHERE node_id = ?",
                        (now, requester_id),
                    )

                conn.execute(
                    """
                    UPDATE mesh_nodes
                    SET points_balance = points_balance + ?, points_earned = points_earned + ?,
                        jobs_served = jobs_served + 1, updated_at = ?
                    WHERE node_id = ?
                    """,
                    (cost, cost, now, worker_id),
                )
                conn.execute(
                    """
                    INSERT INTO mesh_events (job_id, requester_id, worker_id, kind, points, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (job_id, requester_id, worker_id, kind, cost, now),
                )
                conn.commit()
        return cost


class MeshRelayHub:
    """Edge Relay stateless con tunnel WebSocket inverso e instradamento E2EE cieco."""

    def __init__(self, ledger: Optional[ComputePointsLedger] = None):
        self.ledger = ledger or ComputePointsLedger()
        self.peers: Dict[str, Dict[str, Any]] = {}
        self.pending_jobs: Dict[str, asyncio.Future] = {}
        self._lock = asyncio.Lock()

    async def handle_worker_websocket(self, websocket: WebSocket) -> None:
        await websocket.accept()
        node_id: Optional[str] = None
        try:
            reg_raw = await asyncio.wait_for(websocket.receive_text(), timeout=15.0)
            reg = json.loads(reg_raw)
            if reg.get("type") != "register" or not reg.get("node_id") or not reg.get("x25519_pubkey_b64"):
                await websocket.close(code=1008, reason="Registrazione worker non valida.")
                return

            # Spec Fase 1.3: verifica firma identità Ed25519 (se presentata dal worker)
            ed_pub = reg.get("ed25519_pubkey_b64")
            ed_sig = reg.get("identity_sig_b64")
            if ed_pub and ed_sig:
                if not verify_identity_signature(str(ed_pub), identity_register_message(str(reg["node_id"])), str(ed_sig)):
                    logger.warning("[MeshRelay] Firma identità Ed25519 non valida: registrazione rifiutata.")
                    await websocket.close(code=1008, reason="Firma identità Ed25519 non valida.")
                    return

            node_id = str(reg["node_id"])
            gpu_name = str(reg.get("gpu_name") or "Worker GPU")
            vram_gb = float(reg.get("vram_gb") or 0.0)
            self.ledger.ensure_node(node_id, gpu_name=gpu_name, vram_gb=vram_gb)

            async with self._lock:
                self.peers[node_id] = {
                    "node_id": node_id,
                    "gpu_name": gpu_name,
                    "vram_gb": round(vram_gb, 1),
                    "capabilities": list(reg.get("capabilities") or ["llm_chat", "image_generate"]),
                    "worker_mode": str(reg.get("worker_mode") or "auto"),
                    "allowed_models": list(reg.get("allowed_models") or []),
                    "x25519_pubkey_b64": str(reg["x25519_pubkey_b64"]),
                    "ed25519_pubkey_b64": str(reg.get("ed25519_pubkey_b64") or ""),
                    "websocket": websocket,
                    "busy": False,
                    "connected_at": time.time(),
                    "last_seen": time.time(),
                }
            logger.info(f"[MeshRelay] Worker connesso: {node_id} ({gpu_name}, {vram_gb:.1f} GB)")
            await websocket.send_text(json.dumps({"type": "registered", "node_id": node_id}))

            while True:
                msg_raw = await websocket.receive_text()
                msg = json.loads(msg_raw)
                mtype = msg.get("type")
                if node_id in self.peers:
                    self.peers[node_id]["last_seen"] = time.time()

                if mtype == "ping":
                    await websocket.send_text(json.dumps({"type": "pong", "ts": time.time()}))
                elif mtype == "job_result":
                    jid = str(msg.get("job_id") or "")
                    fut = self.pending_jobs.get(jid)
                    if fut and not fut.done():
                        fut.set_result(msg)
        except WebSocketDisconnect:
            pass
        except Exception as e:
            logger.debug(f"[MeshRelay] Connessione worker {node_id} chiusa: {e}")
        finally:
            if node_id:
                async with self._lock:
                    self.peers.pop(node_id, None)
                logger.info(f"[MeshRelay] Worker disconnesso: {node_id}")

    def list_peers(self) -> List[Dict[str, Any]]:
        out = []
        for nid, p in self.peers.items():
            stats = self.ledger.get_node_stats(nid)
            out.append({
                "node_id": nid,
                "gpu_name": p["gpu_name"],
                "vram_gb": p["vram_gb"],
                "capabilities": p["capabilities"],
                "worker_mode": p["worker_mode"],
                "allowed_models": p["allowed_models"],
                "x25519_pubkey_b64": p["x25519_pubkey_b64"],
                "busy": p["busy"],
                "online": True,
                "points_balance": stats.get("points_balance", 0),
                "jobs_served": stats.get("jobs_served", 0),
            })
        return out

    def select_peer(self, kind: str, target_peer_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        if target_peer_id:
            p = self.peers.get(target_peer_id)
            if p and not p["busy"] and kind in p.get("capabilities", []):
                return p
            return None
        cands = [
            p for p in self.peers.values()
            if not p["busy"] and kind in p.get("capabilities", [])
        ]
        if not cands:
            return None
        cands.sort(key=lambda x: x.get("vram_gb", 0.0), reverse=True)
        return cands[0]

    async def forward_encrypted_job(
        self,
        requester_id: str,
        requester_pub_b64: str,
        kind: str,
        envelope: Dict[str, str],
        target_peer_id: Optional[str] = None,
        timeout_s: float = 180.0,
    ) -> Dict[str, Any]:
        peer = self.select_peer(kind, target_peer_id=target_peer_id)
        if not peer:
            raise RuntimeError(f"Nessun worker Mesh disponibile online per '{kind}'.")

        worker_id = peer["node_id"]
        cost = int(JOB_COSTS.get(kind, 10))
        if requester_id != worker_id:
            bal = self.ledger.get_balance(requester_id)
            if bal < cost:
                raise RuntimeError(f"Compute Points insufficienti ({bal} < {cost}).")

        job_id = str(uuid.uuid4())
        loop = asyncio.get_running_loop()
        fut = loop.create_future()
        self.pending_jobs[job_id] = fut
        peer["busy"] = True
        try:
            await peer["websocket"].send_text(
                json.dumps({
                    "type": "job",
                    "job_id": job_id,
                    "kind": kind,
                    "requester_id": requester_id,
                    "requester_pub_b64": requester_pub_b64,
                    "envelope": envelope,
                })
            )
            res = await asyncio.wait_for(fut, timeout=timeout_s)
            if not res.get("ok"):
                raise RuntimeError(res.get("error") or "Errore esecuzione remota sul worker.")

            points = self.ledger.settle_job(requester_id, worker_id, job_id, kind)
            return {
                "job_id": job_id,
                "worker_id": worker_id,
                "worker_gpu": peer["gpu_name"],
                "points_settled": points,
                "envelope": res["envelope"],
            }
        finally:
            peer["busy"] = False
            self.pending_jobs.pop(job_id, None)


class MeshWorkerClient:
    """Client worker in uscita verso un Edge Relay con esecuzione zero-ritenzione su disco."""

    def __init__(self):
        self.priv_raw, self.pub_b64 = generate_x25519_keypair()
        # Spec Fase 1.3: identità Ed25519 persistente (node_id stabile, non spoofabile via hostname)
        ident = load_or_create_node_identity()
        self.node_id: str = ident["node_id"]
        self._identity_priv = ident["private_key"]
        self.identity_pub_b64: str = ident["pub_b64"]
        self.task: Optional[asyncio.Task] = None
        self.running: bool = False
        self.connected: bool = False
        self.relay_url: Optional[str] = None
        self.worker_mode: str = get_worker_mode()
        self.last_error: Optional[str] = None
        self.jobs_completed: int = 0

    def _capabilities(self) -> List[str]:
        if self.worker_mode == "llm":
            return ["llm_chat"]
        if self.worker_mode == "media":
            return ["image_generate"]
        return ["llm_chat", "image_generate"]

    def _execute_llm_sync(self, clean_payload: Dict[str, Any]) -> Dict[str, Any]:
        if not llama_manager.check_health():
            started = llama_manager.start_model()
            if not started:
                raise RuntimeError(llama_manager.status_message or "Impossibile avviare llama-server sul worker.")
            for _ in range(180):
                if llama_manager.check_health():
                    break
                if llama_manager.status in ("error", "stopped"):
                    raise RuntimeError(llama_manager.status_message or "Errore avvio llama-server.")
                time.sleep(1.0)
            if not llama_manager.check_health():
                raise RuntimeError("Timeout caricamento LLM sul worker.")

        req_body = {
            "messages": clean_payload["messages"],
            "max_tokens": clean_payload["max_tokens"],
            "temperature": clean_payload["temperature"],
            "stream": False,
        }
        with httpx.Client(timeout=120.0) as client:
            r = client.post(f"{llama_manager.server_url}/v1/chat/completions", json=req_body)
            r.raise_for_status()
            data = r.json()
            choice = (data.get("choices") or [{}])[0].get("message") or {}
            return {
                "content": choice.get("content") or "",
                "reasoning_content": choice.get("reasoning_content"),
                "model": data.get("model") or (llama_manager.current_model_info or {}).get("name") or "worker-llm",
            }

    def _execute_media_sync(self, clean_payload: Dict[str, Any]) -> Dict[str, Any]:
        # Libera VRAM dall'LLM prima di eseguire diffusione effimera
        # Spec Fase 1.3: stop gestito dal llama_manager (niente taskkill/pkill globali)
        try:
            llama_manager.stop_model()
        except Exception:
            pass
        time.sleep(1.0)

        py_exe = str(get_media_venv_python()) if is_media_engine_installed() else get_python_executable()
        with tempfile.TemporaryDirectory(prefix="omnilocal_worker_") as tmpdir:
            out_png = Path(tmpdir) / f"ephemeral_{uuid.uuid4().hex[:8]}.png"
            cmd = [
                py_exe,
                "-u",
                str(DIRECT_ENGINE_SCRIPT),
                "--model", clean_payload["model_id"],
                "--prompt", clean_payload["prompt"],
                "--width", str(clean_payload["width"]),
                "--height", str(clean_payload["height"]),
                "--steps", str(clean_payload["steps"]),
                "--cfg", str(clean_payload["guidance"]),
                "--seed", str(clean_payload["seed"]),
                "--output", str(out_png),
            ]
            env = dict(os.environ)
            env["PYTHONUNBUFFERED"] = "1"
            env["PYTHONIOENCODING"] = "utf-8"
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=300, env=env)
            if proc.returncode != 0 or not out_png.is_file():
                tail = "\n".join((proc.stdout or "").splitlines()[-8:])
                raise RuntimeError(f"Worker media engine fallito ({proc.returncode}): {tail}")
            png_bytes = out_png.read_bytes()
            # TemporaryDirectory elimina il file appena si esce dal context: zero ritenzione su disco
            return {
                "image_b64": base64.b64encode(png_bytes).decode("ascii"),
                "mime": "image/png",
                "width": clean_payload["width"],
                "height": clean_payload["height"],
                "seed": clean_payload["seed"],
                "model_id": clean_payload["model_id"],
            }

    async def _handle_job(self, ws: Any, packet: Dict[str, Any]) -> None:
        job_id = str(packet.get("job_id") or "")
        kind = str(packet.get("kind") or "")
        req_pub = str(packet.get("requester_pub_b64") or "")
        envelope = packet.get("envelope") or {}
        try:
            plaintext = decrypt_from_peer(envelope, self.priv_raw)
            ok, reason, clean_payload = validate_worker_job(kind, plaintext)
            if not ok:
                raise ValueError(reason)

            if kind == "llm_chat":
                res_obj = await asyncio.to_thread(self._execute_llm_sync, clean_payload)
            elif kind == "image_generate":
                res_obj = await asyncio.to_thread(self._execute_media_sync, clean_payload)
            else:
                raise ValueError(f"Job non supportato: {kind}")

            self.jobs_completed += 1
            enc_res = encrypt_for_peer({"ok": True, "result": res_obj}, req_pub)
            await ws.send(json.dumps({"type": "job_result", "job_id": job_id, "ok": True, "envelope": enc_res}))
        except Exception as e:
            err_str = str(e)
            logger.warning(f"[MeshWorker] Job {job_id} fallito: {err_str}")
            await ws.send(json.dumps({"type": "job_result", "job_id": job_id, "ok": False, "error": err_str}))

    async def _run_loop(self) -> None:
        import websockets

        while self.running and self.relay_url:
            try:
                tel = llama_manager.get_gpu_telemetry()
                gpu_name = tel.get("name") or "Worker GPU"
                vram_gb = round(float(tel.get("vram_total_mb") or 0) / 1024.0, 1)
                async with websockets.connect(self.relay_url, ping_interval=20, ping_timeout=20, max_size=32 * 1024 * 1024) as ws:
                    self.connected = True
                    self.last_error = None
                    reg_payload = {
                        "type": "register",
                        "node_id": self.node_id,
                        "gpu_name": gpu_name,
                        "vram_gb": vram_gb,
                        "capabilities": self._capabilities(),
                        "worker_mode": self.worker_mode,
                        "allowed_models": get_worker_allowed_models(),
                        "x25519_pubkey_b64": self.pub_b64,
                        "ed25519_pubkey_b64": self.identity_pub_b64,
                        "identity_sig_b64": sign_identity_message(
                            self._identity_priv, identity_register_message(self.node_id)
                        ),
                    }
                    await ws.send(json.dumps(reg_payload))
                    async for raw in ws:
                        if not self.running:
                            break
                        pkt = json.loads(raw)
                        if pkt.get("type") == "job":
                            await self._handle_job(ws, pkt)
            except asyncio.CancelledError:
                break
            except Exception as e:
                self.connected = False
                self.last_error = str(e)
                await asyncio.sleep(3.0)
            finally:
                self.connected = False

    def start(self, relay_url: str, worker_mode: Optional[str] = None) -> Dict[str, Any]:
        if worker_mode in ("llm", "media", "auto"):
            self.worker_mode = worker_mode
        if self.running and self.relay_url == relay_url and self.task and not self.task.done():
            return self.status()
        self.stop()
        self.relay_url = relay_url.strip()
        self.running = True
        self.last_error = None
        loop = asyncio.get_running_loop()
        self.task = loop.create_task(self._run_loop())
        return self.status()

    def stop(self) -> Dict[str, Any]:
        self.running = False
        self.connected = False
        if self.task and not self.task.done():
            self.task.cancel()
        self.task = None
        return self.status()

    def status(self) -> Dict[str, Any]:
        return {
            "node_id": self.node_id,
            "role": get_node_role(),
            "worker_mode": self.worker_mode,
            "running": self.running,
            "connected": self.connected,
            "relay_url": self.relay_url,
            "x25519_pubkey_b64": self.pub_b64,
            "ed25519_pubkey_b64": self.identity_pub_b64,
            "capabilities": self._capabilities(),
            "jobs_completed": self.jobs_completed,
            "last_error": self.last_error,
        }


mesh_hub = MeshRelayHub()
mesh_worker = MeshWorkerClient()


async def dispatch_mesh_job_e2ee(
    kind: str,
    payload: Dict[str, Any],
    target_peer_id: Optional[str] = None,
    relay_http_url: Optional[str] = None,
) -> Dict[str, Any]:
    """Client helper: cifra il payload con X25519 del peer, inoltra sul Relay e decifra il risultato."""
    client_priv, client_pub_b64 = generate_x25519_keypair()

    if not relay_http_url:
        peer = mesh_hub.select_peer(kind, target_peer_id=target_peer_id)
        if not peer:
            raise RuntimeError(f"Nessun worker Mesh connesso per '{kind}'. Avvia prima il Worker o connetti un peer.")
        enc = encrypt_for_peer(payload, peer["x25519_pubkey_b64"])
        forwarded = await mesh_hub.forward_encrypted_job(
            requester_id=mesh_worker.node_id,
            requester_pub_b64=client_pub_b64,
            kind=kind,
            envelope=enc,
            target_peer_id=peer["node_id"],
        )
    else:
        base = relay_http_url.rstrip("/")
        async with httpx.AsyncClient(timeout=180.0) as client:
            pr = await client.get(f"{base}/api/mesh/peers")
            pr.raise_for_status()
            peers = pr.json().get("peers") or []
            cand = None
            for p in peers:
                if p.get("busy") or kind not in (p.get("capabilities") or []):
                    continue
                if target_peer_id and p.get("node_id") != target_peer_id:
                    continue
                cand = p
                break
            if not cand:
                raise RuntimeError(f"Nessun worker remoto disponibile su {base} per '{kind}'.")
            enc = encrypt_for_peer(payload, cand["x25519_pubkey_b64"])
            fr = await client.post(
                f"{base}/api/mesh/relay/forward",
                json={
                    "requester_id": mesh_worker.node_id,
                    "requester_pub_b64": client_pub_b64,
                    "kind": kind,
                    "target_peer_id": cand["node_id"],
                    "envelope": enc,
                },
            )
            fr.raise_for_status()
            forwarded = fr.json()

    decrypted = decrypt_from_peer(forwarded["envelope"], client_priv)
    if not decrypted.get("ok"):
        raise RuntimeError(decrypted.get("error") or "Errore decifratura risposta worker.")
    return {
        "job_id": forwarded["job_id"],
        "worker_id": forwarded["worker_id"],
        "worker_gpu": forwarded["worker_gpu"],
        "points_settled": forwarded["points_settled"],
        "result": decrypted["result"],
    }


def run_standalone_relay(host: str = "0.0.0.0", port: int = 8090) -> None:
    """Avvia un Edge Relay stateless standalone (senza modelli locali ne DB chat)."""
    from fastapi import FastAPI, HTTPException
    from pydantic import BaseModel
    import uvicorn

    relay_app = FastAPI(title="OmniLocal Edge Relay (Stateless E2EE)", version="1.0.0")
    standalone_hub = MeshRelayHub()

    class _FwdReq(BaseModel):
        requester_id: str
        requester_pub_b64: str
        kind: str
        target_peer_id: Optional[str] = None
        envelope: Dict[str, str]

    @relay_app.get("/api/mesh/peers")
    def _peers():
        return {"peers": standalone_hub.list_peers()}

    @relay_app.post("/api/mesh/relay/forward")
    async def _fwd(req: _FwdReq):
        try:
            return await standalone_hub.forward_encrypted_job(
                requester_id=req.requester_id,
                requester_pub_b64=req.requester_pub_b64,
                kind=req.kind,
                envelope=req.envelope,
                target_peer_id=req.target_peer_id,
            )
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e))

    @relay_app.websocket("/ws/mesh/worker")
    async def _ws(ws: WebSocket):
        await standalone_hub.handle_worker_websocket(ws)

    uvicorn.run(relay_app, host=host, port=port)


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="OmniLocal Stateless Mesh Edge Relay")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8090)
    ns = ap.parse_args()
    run_standalone_relay(host=ns.host, port=ns.port)
