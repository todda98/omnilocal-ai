"""
OmniLocal AI - Rotte REST per Connessioni & Integrazioni (Email IMAP/SMTP, MCP, Samsung Health / Health Connect).
"""
from __future__ import annotations

import asyncio
import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

import database
import email_connector
import health_connector
import licensing
import mcp_client
import secrets_vault

router = APIRouter()


class EmailAccountIn(BaseModel):
    id: Optional[str] = None
    owner_id: str = "default"
    label: str = ""
    provider: str = "custom"
    email_address: str
    imap_host: str
    imap_port: int = 993
    imap_ssl: bool = True
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_ssl: bool = True
    username: str = ""
    password: Optional[str] = None
    enabled: bool = True


class EmailAccountPatchIn(BaseModel):
    enabled: Optional[bool] = None


class McpServerIn(BaseModel):
    id: Optional[str] = None
    owner_id: str = "default"
    name: str
    transport: str = "stdio"
    command: str = ""
    args: List[str] = []
    url: str = ""
    env: Optional[Dict[str, str]] = None
    headers: Optional[Dict[str, str]] = None
    allowed_domains: List[str] = ["*"]
    enabled: bool = True
    read_only: bool = True


class McpServerPatchIn(BaseModel):
    enabled: Optional[bool] = None
    read_only: Optional[bool] = None
    allowed_domains: Optional[List[str]] = None


class HealthSyncIn(BaseModel):
    owner_id: str = "default"
    source: str = "health_connect"
    records: List[Dict[str, Any]]


@router.get("/api/integrations/overview")
async def api_integrations_overview(owner_id: str = "default", days: int = 30):
    accounts = [email_connector.sanitize_email_account(a) for a in database.list_email_accounts(owner_id=owner_id)]
    servers = [mcp_client.sanitize_mcp_server(s) for s in database.list_mcp_servers(owner_id=owner_id)]
    health_summary = health_connector.get_health_summary(owner_id=owner_id, days=days)
    return {
        "email": {
            "presets": email_connector.EMAIL_PRESETS,
            "accounts": accounts,
            "unlocked": licensing.is_feature_unlocked("connector:email", tier="paid"),
        },
        "mcp": {
            "presets": mcp_client.MCP_PRESETS,
            "servers": servers,
            "unlocked": licensing.is_feature_unlocked("connector:mcp", tier="paid"),
        },
        "health": {
            "summary": health_summary,
            "unlocked": licensing.is_feature_unlocked("connector:health", tier="paid"),
        },
    }


# --- Email (IMAP / SMTP) -----------------------------------------------------

@router.get("/api/integrations/email/accounts")
async def api_list_email_accounts(owner_id: str = "default"):
    return {
        "presets": email_connector.EMAIL_PRESETS,
        "accounts": [email_connector.sanitize_email_account(a) for a in database.list_email_accounts(owner_id=owner_id)],
    }


@router.post("/api/integrations/email/accounts")
async def api_upsert_email_account(req: EmailAccountIn):
    if not req.email_address.strip() or not req.imap_host.strip():
        raise HTTPException(status_code=400, detail="Indirizzo email e host IMAP obbligatori.")
    pw_enc: Optional[str] = None
    if req.password is not None and req.password.strip():
        pw_enc = secrets_vault.encrypt_secret(req.password.strip())
    elif not req.id:
        raise HTTPException(status_code=400, detail="Password o App Password obbligatoria per un nuovo account.")

    saved = database.upsert_email_account({
        "id": req.id,
        "owner_id": req.owner_id,
        "label": (req.label or req.email_address).strip(),
        "provider": req.provider.strip() or "custom",
        "email_address": req.email_address.strip(),
        "imap_host": req.imap_host.strip(),
        "imap_port": int(req.imap_port or 993),
        "imap_ssl": bool(req.imap_ssl),
        "smtp_host": req.smtp_host.strip(),
        "smtp_port": int(req.smtp_port or 465),
        "smtp_ssl": bool(req.smtp_ssl),
        "username": (req.username or req.email_address).strip(),
        "password_enc": pw_enc,
        "enabled": bool(req.enabled),
    })
    return {"ok": True, "account": email_connector.sanitize_email_account(saved)}


@router.post("/api/integrations/email/accounts/{account_id}/test")
async def api_test_email_account(account_id: str):
    if not database.get_email_account(account_id):
        raise HTTPException(status_code=404, detail="Account email non trovato.")
    res = await asyncio.to_thread(email_connector.test_email_account, account_id)
    updated = database.get_email_account(account_id)
    return {**res, "account": email_connector.sanitize_email_account(updated) if updated else None}


@router.patch("/api/integrations/email/accounts/{account_id}")
async def api_patch_email_account(account_id: str, req: EmailAccountPatchIn):
    if not database.update_email_account_status(account_id, enabled=req.enabled):
        raise HTTPException(status_code=404, detail="Account email non trovato.")
    updated = database.get_email_account(account_id)
    return {"ok": True, "account": email_connector.sanitize_email_account(updated) if updated else None}


@router.delete("/api/integrations/email/accounts/{account_id}")
async def api_delete_email_account(account_id: str):
    if not database.delete_email_account(account_id):
        raise HTTPException(status_code=404, detail="Account email non trovato.")
    return {"ok": True}


# --- MCP Servers -------------------------------------------------------------

@router.get("/api/integrations/mcp/servers")
async def api_list_mcp_servers(owner_id: str = "default"):
    return {
        "presets": mcp_client.MCP_PRESETS,
        "servers": [mcp_client.sanitize_mcp_server(s) for s in database.list_mcp_servers(owner_id=owner_id)],
    }


@router.post("/api/integrations/mcp/servers")
async def api_upsert_mcp_server(req: McpServerIn):
    transport = (req.transport or "stdio").strip().lower()
    if transport not in ("stdio", "http", "sse"):
        raise HTTPException(status_code=400, detail="Trasporto MCP non valido (usa stdio, http o sse).")
    if transport == "stdio" and not req.command.strip():
        raise HTTPException(status_code=400, detail="Comando eseguibile obbligatorio per MCP stdio.")
    if transport in ("http", "sse") and not req.url.strip():
        raise HTTPException(status_code=400, detail="URL obbligatorio per MCP HTTP/SSE.")

    env_enc = secrets_vault.encrypt_json(req.env) if req.env is not None else None
    hdr_enc = secrets_vault.encrypt_json(req.headers) if req.headers is not None else None
    saved = database.upsert_mcp_server({
        "id": req.id,
        "owner_id": req.owner_id,
        "name": req.name.strip() or "MCP Server",
        "transport": transport,
        "command": req.command.strip(),
        "args": [str(a) for a in (req.args or []) if str(a).strip()],
        "url": req.url.strip(),
        "env_enc": env_enc,
        "headers_enc": hdr_enc,
        "allowed_domains": [str(d).strip().lower() for d in (req.allowed_domains or ["*"]) if str(d).strip()] or ["*"],
        "enabled": bool(req.enabled),
        "read_only": bool(req.read_only),
    })
    return {"ok": True, "server": mcp_client.sanitize_mcp_server(saved)}


@router.post("/api/integrations/mcp/servers/{server_id}/sync")
async def api_sync_mcp_server(server_id: str):
    if not database.get_mcp_server(server_id):
        raise HTTPException(status_code=404, detail="Server MCP non trovato.")
    res = await mcp_client.test_and_sync_mcp_server(server_id)
    updated = database.get_mcp_server(server_id)
    return {**res, "server": mcp_client.sanitize_mcp_server(updated) if updated else None}


@router.patch("/api/integrations/mcp/servers/{server_id}")
async def api_patch_mcp_server(server_id: str, req: McpServerPatchIn):
    existing = database.get_mcp_server(server_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Server MCP non trovato.")
    if req.allowed_domains is not None or req.read_only is not None:
        database.upsert_mcp_server({
            **existing,
            "env_enc": existing.get("env_enc", ""),
            "headers_enc": existing.get("headers_enc", ""),
            "read_only": req.read_only if req.read_only is not None else existing.get("read_only", True),
            "allowed_domains": req.allowed_domains if req.allowed_domains is not None else existing.get("allowed_domains", ["*"]),
            "enabled": req.enabled if req.enabled is not None else existing.get("enabled", True),
        })
    elif req.enabled is not None:
        database.update_mcp_server_sync(server_id, enabled=req.enabled)
    updated = database.get_mcp_server(server_id)
    return {"ok": True, "server": mcp_client.sanitize_mcp_server(updated) if updated else None}


@router.delete("/api/integrations/mcp/servers/{server_id}")
async def api_delete_mcp_server(server_id: str):
    if not database.delete_mcp_server(server_id):
        raise HTTPException(status_code=404, detail="Server MCP non trovato.")
    return {"ok": True}


# --- Samsung Health & Health Connect -----------------------------------------

@router.get("/api/integrations/health/summary")
async def api_health_summary(owner_id: str = "default", days: int = 30):
    return health_connector.get_health_summary(owner_id=owner_id, days=days)


@router.get("/api/integrations/health/records")
async def api_health_records(owner_id: str = "default", metric_type: str = "", days: int = 30, limit: int = 100):
    return health_connector.query_health_metrics_for_agent(
        owner_id=owner_id,
        metric_type=metric_type,
        days=days,
        limit=limit,
    )


@router.post("/api/integrations/health/import")
async def api_health_import_file(file: UploadFile = File(...), owner_id: str = "default"):
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="File vuoto.")
    if len(raw) > 80 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Archivio troppo grande (max 80MB).")
    try:
        res = await asyncio.to_thread(
            health_connector.import_health_file_bytes,
            raw,
            file.filename or "samsung_health.csv",
            owner_id=owner_id,
        )
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"JSON non valido: {exc}") from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Impossibile leggere l'export: {exc}") from exc
    return {**res, "summary": health_connector.get_health_summary(owner_id=owner_id, days=30)}


@router.post("/api/integrations/health/sync")
async def api_health_sync(req: HealthSyncIn):
    norm = health_connector.normalize_health_payload_records(req.records, default_source=req.source or "health_connect")
    saved = database.bulk_upsert_health_records(
        norm,
        owner_id=req.owner_id,
        source=req.source or "health_connect",
        summary={"count": len(norm)},
    )
    return {
        "ok": True,
        "received": len(req.records),
        "normalized": len(norm),
        "saved": saved,
        "summary": health_connector.get_health_summary(owner_id=req.owner_id, days=30),
    }


@router.delete("/api/integrations/health/records")
async def api_health_clear(owner_id: str = "default", source: Optional[str] = None):
    deleted = database.clear_health_records(owner_id=owner_id, source=source)
    return {"ok": True, "deleted": deleted}
