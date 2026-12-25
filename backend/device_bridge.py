"""
OmniLocal AI — Android MCP Bridge Policy Broker (Fase 0-1).

Architettura Opzione C:
- Il server Windows ospita il Policy Broker unico e registra i dispositivi mobili
  abbinati tramite tunnel inverso WebSocket (`WSS /ws/device/bridge`).
- Tutti gli strumenti sono disattivati di default (`scopes` tutti False) e richiedono
  scope esplicito, versione schema compatibile (`1.0`), protezione replay e audit redatto.
"""
from __future__ import annotations

import asyncio
from collections import OrderedDict
from datetime import datetime, timezone
import hashlib
import hmac
import json
import secrets
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

from fastapi import WebSocket

import database

BRIDGE_PROTOCOL_VERSION = "1.0"
PAIRING_TTL_SEC = 120
REPLAY_WINDOW_MS = 30_000
MAX_SEEN_REQUEST_IDS = 512

ALL_BRIDGE_SCOPES = (
    "device:status:read",
    "device:network:read",
    "device:calendar:read",
    "device:contacts:read",
    "device:location:read",
)

TOOL_TO_SCOPE: Dict[str, str] = {
    "device_status": "device:status:read",
    "network_status": "device:network:read",
    "calendar_events": "device:calendar:read",
    "contacts_search": "device:contacts:read",
    "location_last_known": "device:location:read",
}

_PAIRING_SESSIONS: Dict[str, Dict[str, Any]] = {}
_SEEN_REQUEST_IDS: "OrderedDict[str, float]" = OrderedDict()


def _ensure_bridge_tables() -> None:
    with database.get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS paired_devices (
                device_id TEXT PRIMARY KEY,
                owner_id TEXT NOT NULL DEFAULT 'default',
                device_name TEXT NOT NULL,
                platform TEXT NOT NULL DEFAULT 'android',
                app_version TEXT DEFAULT '',
                token_hash TEXT NOT NULL,
                scopes_json TEXT NOT NULL DEFAULT '{}',
                revoked INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                last_seen_at TEXT DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS bridge_audit_log (
                id TEXT PRIMARY KEY,
                device_id TEXT NOT NULL,
                tool_name TEXT NOT NULL,
                outcome TEXT NOT NULL,
                duration_ms INTEGER NOT NULL DEFAULT 0,
                item_count INTEGER NOT NULL DEFAULT 0,
                error_code TEXT DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256((raw_token or "").encode("utf-8")).hexdigest()


def _default_scopes() -> Dict[str, bool]:
    return {s: False for s in ALL_BRIDGE_SCOPES}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def start_pairing_session(owner_id: str = "default", device_name: str = "Android Device") -> Dict[str, Any]:
    _ensure_bridge_tables()
    now = time.time()
    expired = [k for k, v in _PAIRING_SESSIONS.items() if now - v["created_at"] > PAIRING_TTL_SEC]
    for k in expired:
        _PAIRING_SESSIONS.pop(k, None)

    pairing_code = secrets.token_urlsafe(12)
    sas_digits = f"{secrets.randbelow(1_000_000):06d}"
    _PAIRING_SESSIONS[pairing_code] = {
        "pairing_code": pairing_code,
        "sas": sas_digits,
        "owner_id": owner_id or "default",
        "device_name": (device_name or "Android Device").strip()[:60],
        "created_at": now,
    }
    return {
        "pairing_code": pairing_code,
        "sas": sas_digits,
        "expires_in_sec": PAIRING_TTL_SEC,
    }


def complete_pairing_session(
    *,
    pairing_code: str,
    device_name: Optional[str] = None,
    platform: str = "android",
    app_version: str = "2.9.0",
) -> Dict[str, Any]:
    _ensure_bridge_tables()
    entry = _PAIRING_SESSIONS.pop((pairing_code or "").strip(), None)
    if not entry or (time.time() - entry["created_at"] > PAIRING_TTL_SEC):
        raise ValueError("Codice pairing non valido o scaduto.")

    device_id = f"dev_{secrets.token_hex(8)}"
    device_token = f"omd_{secrets.token_urlsafe(24)}"
    scopes = _default_scopes()
    now_iso = _now_iso()
    final_name = (device_name or entry["device_name"] or "Android Device").strip()[:60]

    with database.get_connection() as conn:
        conn.execute(
            """
            INSERT INTO paired_devices (
                device_id, owner_id, device_name, platform, app_version,
                token_hash, scopes_json, revoked, created_at, last_seen_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                device_id,
                entry["owner_id"],
                final_name,
                (platform or "android")[:24],
                (app_version or "")[:24],
                _hash_token(device_token),
                json.dumps(scopes),
                now_iso,
                now_iso,
            ),
        )
        conn.commit()

    return {
        "device_id": device_id,
        "device_token": device_token,
        "sas": entry["sas"],
        "scopes": scopes,
        "protocol_version": BRIDGE_PROTOCOL_VERSION,
    }


def get_device(device_id: str) -> Optional[Dict[str, Any]]:
    _ensure_bridge_tables()
    with database.get_connection() as conn:
        row = conn.execute("SELECT * FROM paired_devices WHERE device_id = ?", (device_id,)).fetchone()
    if not row:
        return None
    d = dict(row)
    try:
        d["scopes"] = json.loads(d.pop("scopes_json", "{}") or "{}")
    except Exception:
        d["scopes"] = _default_scopes()
    d.pop("token_hash", None)
    d["revoked"] = bool(d.get("revoked"))
    return d


def list_devices(owner_id: str = "default") -> List[Dict[str, Any]]:
    _ensure_bridge_tables()
    with database.get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM paired_devices WHERE owner_id = ? ORDER BY created_at DESC",
            (owner_id or "default",),
        ).fetchall()
    out: List[Dict[str, Any]] = []
    for row in rows:
        d = dict(row)
        try:
            d["scopes"] = json.loads(d.pop("scopes_json", "{}") or "{}")
        except Exception:
            d["scopes"] = _default_scopes()
        d.pop("token_hash", None)
        d["revoked"] = bool(d.get("revoked"))
        d["online"] = device_hub.is_online(d["device_id"])
        out.append(d)
    return out


def authenticate_device(device_id: str, device_token: str) -> Optional[Dict[str, Any]]:
    _ensure_bridge_tables()
    if not device_id or not device_token:
        return None
    with database.get_connection() as conn:
        row = conn.execute("SELECT * FROM paired_devices WHERE device_id = ?", (device_id,)).fetchone()
    if not row or int(row["revoked"] or 0) == 1:
        return None
    expected = str(row["token_hash"] or "")
    provided = _hash_token(device_token)
    if not expected or not hmac.compare_digest(expected, provided):
        return None
    return get_device(device_id)


def update_device_scopes(device_id: str, patch: Dict[str, bool]) -> Dict[str, Any]:
    dev = get_device(device_id)
    if not dev:
        raise ValueError("Dispositivo non trovato.")
    scopes = dict(dev.get("scopes") or _default_scopes())
    for k, v in (patch or {}).items():
        if k in ALL_BRIDGE_SCOPES:
            scopes[k] = bool(v)
    with database.get_connection() as conn:
        conn.execute(
            "UPDATE paired_devices SET scopes_json = ? WHERE device_id = ?",
            (json.dumps(scopes), device_id),
        )
        conn.commit()
    return get_device(device_id) or {}


def revoke_device(device_id: str) -> bool:
    _ensure_bridge_tables()
    with database.get_connection() as conn:
        cur = conn.execute("UPDATE paired_devices SET revoked = 1 WHERE device_id = ?", (device_id,))
        conn.commit()
    device_hub.disconnect_nowait(device_id, code=1008, reason="Dispositivo revocato")
    return cur.rowcount > 0


def record_audit(
    *,
    device_id: str,
    tool_name: str,
    outcome: str,
    duration_ms: int = 0,
    item_count: int = 0,
    error_code: str = "",
) -> None:
    """Audit log minimizzato: registra solo esito/conteggi, mai contenuti personali."""
    _ensure_bridge_tables()
    with database.get_connection() as conn:
        conn.execute(
            """
            INSERT INTO bridge_audit_log (
                id, device_id, tool_name, outcome, duration_ms, item_count, error_code, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uuid.uuid4().hex[:12],
                device_id,
                tool_name[:64],
                outcome[:24],
                max(0, int(duration_ms)),
                max(0, int(item_count)),
                (error_code or "")[:40],
                _now_iso(),
            ),
        )
        conn.commit()


def list_audit_logs(limit: int = 50) -> List[Dict[str, Any]]:
    _ensure_bridge_tables()
    with database.get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM bridge_audit_log ORDER BY created_at DESC LIMIT ?",
            (max(1, min(int(limit or 50), 200)),),
        ).fetchall()
    return [dict(r) for r in rows]


def validate_replay_and_policy(
    *,
    device: Dict[str, Any],
    tool_name: str,
    arguments: Dict[str, Any],
    request_id: str,
    issued_at_ms: Optional[int] = None,
) -> Tuple[bool, str, Dict[str, Any]]:
    """Fail-closed policy broker: scope, replay e clamping dei parametri."""
    if not device or device.get("revoked"):
        return False, "DEVICE_REVOKED", {}

    req_scope = TOOL_TO_SCOPE.get(tool_name)
    if not req_scope:
        return False, "UNKNOWN_TOOL", {}

    scopes = device.get("scopes") or {}
    if not scopes.get(req_scope, False):
        return False, "POLICY_DENIED", {}

    now_ms = int(time.time() * 1000)
    if issued_at_ms is not None and abs(now_ms - int(issued_at_ms)) > REPLAY_WINDOW_MS:
        return False, "REPLAY_EXPIRED", {}

    if not request_id or request_id in _SEEN_REQUEST_IDS:
        return False, "REPLAY_DUPLICATE", {}
    _SEEN_REQUEST_IDS[request_id] = time.time()
    while len(_SEEN_REQUEST_IDS) > MAX_SEEN_REQUEST_IDS:
        _SEEN_REQUEST_IDS.popitem(last=False)

    clean_args = dict(arguments or {})
    if tool_name == "calendar_events":
        clean_args["days"] = max(1, min(int(clean_args.get("days", 7) or 7), 14))
        clean_args["limit"] = max(1, min(int(clean_args.get("limit", 10) or 10), 20))
    elif tool_name == "contacts_search":
        q = str(clean_args.get("query") or "").strip()
        if len(q) < 2:
            return False, "POLICY_DENIED", {}
        clean_args["query"] = q[:60]
        clean_args["limit"] = max(1, min(int(clean_args.get("limit", 3) or 3), 5))
    elif tool_name == "location_last_known":
        prec = str(clean_args.get("precision") or "coarse_1km")
        clean_args["precision"] = prec if prec in ("coarse_1km", "city_100m") else "coarse_1km"

    return True, "", clean_args


class DeviceBridgeHub:
    """Gestisce le connessioni WS inverse attive dei dispositivi mobili abbinati."""

    def __init__(self) -> None:
        self._sockets: Dict[str, WebSocket] = {}
        self._pending: Dict[str, asyncio.Future] = {}
        self._enabled_tools: Dict[str, List[str]] = {}

    def is_online(self, device_id: str) -> bool:
        return device_id in self._sockets

    def disconnect_nowait(self, device_id: str, code: int = 1008, reason: str = "Revoked") -> None:
        ws = self._sockets.pop(device_id, None)
        self._enabled_tools.pop(device_id, None)
        if ws is not None:
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(ws.close(code=code, reason=reason))
            except Exception:
                pass

    async def handle_ws(self, websocket: WebSocket) -> None:
        await websocket.accept()
        try:
            raw = await asyncio.wait_for(websocket.receive_text(), timeout=10.0)
            hello = json.loads(raw)
        except Exception:
            await websocket.close(code=1008, reason="Handshake non valido")
            return

        if str(hello.get("bridge_protocol") or "") != BRIDGE_PROTOCOL_VERSION:
            await websocket.close(code=1008, reason="Versione protocollo incompatibile")
            return

        device_id = str(hello.get("device_id") or "").strip()
        device_token = str(hello.get("device_token") or "").strip()
        dev = authenticate_device(device_id, device_token)
        if not dev:
            await websocket.close(code=1008, reason="Dispositivo non autorizzato o revocato")
            return

        self._sockets[device_id] = websocket
        self._enabled_tools[device_id] = [
            str(t) for t in (hello.get("enabled_tools") or []) if str(t) in TOOL_TO_SCOPE
        ]
        await websocket.send_json({"type": "hello_ack", "device_id": device_id, "protocol": BRIDGE_PROTOCOL_VERSION})

        try:
            while True:
                msg_raw = await websocket.receive_text()
                msg = json.loads(msg_raw)
                rid = str(msg.get("request_id") or "")
                fut = self._pending.get(rid)
                if fut and not fut.done():
                    fut.set_result(msg)
        except Exception:
            pass
        finally:
            if self._sockets.get(device_id) is websocket:
                self._sockets.pop(device_id, None)
                self._enabled_tools.pop(device_id, None)

    async def call_device_tool(
        self,
        *,
        device_id: str,
        tool_name: str,
        arguments: Optional[Dict[str, Any]] = None,
        timeout_s: float = 3.5,
        request_id: Optional[str] = None,
        issued_at_ms: Optional[int] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        rid = request_id or uuid.uuid4().hex
        dev = get_device(device_id)
        if not dev or dev.get("revoked"):
            record_audit(device_id=device_id, tool_name=tool_name, outcome="denied", error_code="DEVICE_REVOKED")
            return {"isError": True, "error_code": "DEVICE_REVOKED", "message": "Dispositivo non valido o revocato."}

        ok, err_code, clean_args = validate_replay_and_policy(
            device=dev,
            tool_name=tool_name,
            arguments=arguments or {},
            request_id=rid,
            issued_at_ms=issued_at_ms,
        )
        if not ok:
            record_audit(device_id=device_id, tool_name=tool_name, outcome="denied", error_code=err_code)
            return {"isError": True, "error_code": err_code, "message": f"Chiamata negata: {err_code}"}

        ws = self._sockets.get(device_id)
        if ws is None:
            record_audit(device_id=device_id, tool_name=tool_name, outcome="offline", error_code="DEVICE_OFFLINE")
            return {"isError": True, "error_code": "DEVICE_OFFLINE", "message": "Telefono non connesso al bridge."}

        loop = asyncio.get_running_loop()
        fut: asyncio.Future = loop.create_future()
        self._pending[rid] = fut
        try:
            await ws.send_json({
                "jsonrpc": "2.0",
                "method": "tools/call",
                "request_id": rid,
                "params": {"name": tool_name, "arguments": clean_args},
            })
            resp = await asyncio.wait_for(fut, timeout=timeout_s)
            dur_ms = int((time.perf_counter() - t0) * 1000)
            is_err = bool(resp.get("isError"))
            record_audit(
                device_id=device_id,
                tool_name=tool_name,
                outcome="error" if is_err else "ok",
                duration_ms=dur_ms,
                item_count=int(resp.get("item_count") or (0 if is_err else 1)),
                error_code=str(resp.get("error_code") or ""),
            )
            return resp
        except asyncio.TimeoutError:
            try:
                await ws.send_json({"jsonrpc": "2.0", "method": "notifications/cancelled", "request_id": rid})
            except Exception:
                pass
            dur_ms = int((time.perf_counter() - t0) * 1000)
            record_audit(device_id=device_id, tool_name=tool_name, outcome="timeout", duration_ms=dur_ms, error_code="TOOL_TIMEOUT")
            return {"isError": True, "error_code": "TOOL_TIMEOUT", "message": "Il telefono non ha risposto in tempo."}
        finally:
            self._pending.pop(rid, None)


device_hub = DeviceBridgeHub()
