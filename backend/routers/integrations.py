"""
OmniLocal AI - Rotte REST per Connessioni & Integrazioni (Email IMAP/SMTP, MCP, Samsung Health / Health Connect).
"""
from __future__ import annotations

import asyncio
import html
import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

import database
import email_connector
import google_connector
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


class McpConfigImportIn(BaseModel):
    owner_id: str = "default"
    raw_json: str


class McpAppCallIn(BaseModel):
    server_id: str
    tool_name: str
    arguments: Dict[str, Any] = {}


class HealthSyncIn(BaseModel):
    owner_id: str = "default"
    source: str = "health_connect"
    records: List[Dict[str, Any]]


class GoogleClientConfigIn(BaseModel):
    owner_id: str = "default"
    raw_json: str = ""
    client_id: str = ""
    client_secret: str = ""
    redirect_uri: str = ""


class GoogleAuthStartIn(BaseModel):
    owner_id: str = "default"
    client_id: str = ""
    client_secret: str = ""
    redirect_uri: str = ""


class GoogleExchangeIn(BaseModel):
    code_or_url: str
    state: str = ""


class GoogleAccountPatchIn(BaseModel):
    enabled: Optional[bool] = None


@router.get("/api/integrations/overview")
async def api_integrations_overview(owner_id: str = "default", days: int = 30):
    accounts = [email_connector.sanitize_email_account(a) for a in database.list_email_accounts(owner_id=owner_id)]
    google_accs = [google_connector.sanitize_google_account(a) for a in database.list_google_accounts(owner_id=owner_id)]
    servers = [mcp_client.sanitize_mcp_server(s) for s in database.list_mcp_servers(owner_id=owner_id)]
    health_summary = health_connector.get_health_summary(owner_id=owner_id, days=days)
    return {
        "google": {
            "client_config": google_connector.get_google_client_config(owner_id=owner_id),
            "accounts": google_accs,
            "unlocked": licensing.is_feature_unlocked("connector:google", tier="paid"),
        },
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


@router.get("/api/integrations/health/dashboard")
async def api_health_dashboard(owner_id: str = "default", days: int = 30):
    return health_connector.get_health_dashboard(owner_id=owner_id, days=days)


@router.get("/api/integrations/health/report")
async def api_health_report(owner_id: str = "default", days: int = 30):
    return health_connector.build_health_report_markdown(owner_id=owner_id, days=days)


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
    def _sync_sync() -> Dict[str, Any]:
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

    return await asyncio.to_thread(_sync_sync)


@router.delete("/api/integrations/health/records")
async def api_health_clear(owner_id: str = "default", source: Optional[str] = None):
    deleted = database.clear_health_records(owner_id=owner_id, source=source)
    return {"ok": True, "deleted": deleted}


# --- Google OAuth2 (Gmail + Google Calendar) ---------------------------------

@router.post("/api/integrations/google/client-config")
async def api_google_save_client_config(req: GoogleClientConfigIn):
    cid = req.client_id.strip()
    csec = req.client_secret.strip()
    ruri = req.redirect_uri.strip()
    client_type = "custom"
    warning = ""
    if req.raw_json.strip():
        try:
            parsed = google_connector.parse_client_secret_json(req.raw_json)
            cid = parsed["client_id"]
            csec = parsed["client_secret"]
            client_type = parsed["client_type"]
            ruri = google_connector.resolve_redirect_uri_from_json(parsed, ruri)
            if client_type == "web" and ruri not in (parsed.get("redirect_uris") or []):
                warning = (
                    f"Il file JSON è di tipo 'Web' e non contiene '{ruri}' tra gli URI autorizzati: "
                    "aggiungilo su Google Cloud Console oppure crea un client di tipo 'App desktop' (zero URI richiesti)."
                )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not cid or not csec:
        raise HTTPException(status_code=400, detail="Client ID e Client Secret obbligatori.")
    if not ruri:
        ruri = google_connector.DEFAULT_LOCAL_REDIRECT_URI
    database.save_google_oauth_client(
        owner_id=req.owner_id,
        client_id=cid,
        client_secret_enc=secrets_vault.encrypt_secret(csec),
        redirect_uri=ruri,
    )
    return {
        "ok": True,
        "client_type": client_type,
        "warning": warning,
        "client_config": google_connector.get_google_client_config(owner_id=req.owner_id),
    }


@router.post("/api/integrations/google/auth-start")
async def api_google_auth_start(req: GoogleAuthStartIn):
    try:
        return google_connector.start_oauth_flow(
            owner_id=req.owner_id,
            client_id=req.client_id,
            client_secret=req.client_secret,
            redirect_uri=req.redirect_uri,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/integrations/google/callback", response_class=HTMLResponse)
async def api_google_oauth_callback(
    code: str = Query(default=""),
    state: str = Query(default=""),
    error: str = Query(default=""),
):
    if error:
        safe_err = html.escape(str(error), quote=True)
        return HTMLResponse(
            f"<html><body style='font-family:sans-serif;padding:32px;background:#F7F5F0;color:#222'>"
            f"<h2>Autorizzazione Google annullata</h2><p>{safe_err}</p>"
            f"<p>Puoi chiudere questa finestra.</p></body></html>",
            status_code=400,
        )
    try:
        acc = await asyncio.to_thread(google_connector.complete_oauth_with_code, code_or_url=code, state=state)
        payload = json.dumps({"type": "omnilocal-google-linked", "account": acc}).replace("</", "<\\/")
        safe_email = html.escape(str(acc.get("email") or ""), quote=True)
        return HTMLResponse(
            "<html><body style='font-family:sans-serif;padding:32px;background:#F7F5F0;color:#111'>"
            f"<h2>Account Google collegato!</h2><p><strong>{safe_email}</strong> è pronto su OmniLocal (Gmail + Calendar).</p>"
            "<p>Puoi chiudere questa scheda e tornare su OmniLocal.</p>"
            "<script>"
            f"try {{ if (window.opener) window.opener.postMessage({payload}, '*'); }} catch(e) {{}}"
            "setTimeout(() => { try { window.close(); } catch(e) {} }, 1200);"
            "</script></body></html>"
        )
    except Exception as exc:
        safe_exc = html.escape(str(exc), quote=True)
        return HTMLResponse(
            f"<html><body style='font-family:sans-serif;padding:32px;background:#F7F5F0;color:#991b1b'>"
            f"<h2>Collegamento Google non riuscito</h2><p>{safe_exc}</p>"
            f"<p>Torna in OmniLocal -> Impostazioni -> Connessioni e riprova.</p></body></html>",
            status_code=400,
        )


@router.post("/api/integrations/google/exchange")
async def api_google_manual_exchange(req: GoogleExchangeIn):
    try:
        acc = await asyncio.to_thread(
            google_connector.complete_oauth_with_code,
            code_or_url=req.code_or_url,
            state=req.state,
        )
        return {"ok": True, "account": acc}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/integrations/google/accounts/{account_id}/test")
async def api_google_test_account(account_id: str):
    if not database.get_google_account(account_id):
        raise HTTPException(status_code=404, detail="Account Google non trovato.")
    res = await asyncio.to_thread(google_connector.test_google_account, account_id)
    updated = database.get_google_account(account_id)
    return {**res, "account": google_connector.sanitize_google_account(updated) if updated else None}


@router.patch("/api/integrations/google/accounts/{account_id}")
async def api_google_patch_account(account_id: str, req: GoogleAccountPatchIn):
    if not database.update_google_account_tokens(account_id, enabled=req.enabled):
        raise HTTPException(status_code=404, detail="Account Google non trovato.")
    updated = database.get_google_account(account_id)
    return {"ok": True, "account": google_connector.sanitize_google_account(updated) if updated else None}


@router.delete("/api/integrations/google/accounts/{account_id}")
async def api_google_delete_account(account_id: str):
    if not database.delete_google_account(account_id):
        raise HTTPException(status_code=404, detail="Account Google non trovato.")
    return {"ok": True}


# --- MCP 2.0: Import/Export mcp_config.json & MCP Apps (SEP-1865 ui://) ------

@router.post("/api/integrations/mcp/import-config")
async def api_mcp_import_config(req: McpConfigImportIn):
    try:
        return mcp_client.import_mcp_config_json(req.raw_json, owner_id=req.owner_id)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/integrations/mcp/export-config")
async def api_mcp_export_config(owner_id: str = "default"):
    return mcp_client.export_mcp_config_json(owner_id=owner_id)


@router.get("/api/integrations/mcp/apps")
async def api_mcp_list_apps(owner_id: str = "default"):
    return {"apps": mcp_client.list_mcp_apps(owner_id=owner_id)}


@router.get("/api/integrations/mcp/apps/resource")
async def api_mcp_fetch_app_resource(server_id: str, resource_uri: str):
    try:
        return await mcp_client.fetch_mcp_app_resource(server_id, resource_uri)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Impossibile caricare la risorsa MCP App: {exc}") from exc


@router.post("/api/integrations/mcp/apps/call")
async def api_mcp_call_app_tool(req: McpAppCallIn):
    try:
        return await mcp_client.call_mcp_app_tool(req.server_id, req.tool_name, req.arguments)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Errore chiamata tool MCP App: {exc}") from exc
