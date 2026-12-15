"""
OmniLocal AI - Client MCP Universale (stdio + Streamable HTTP + SSE).

Permette di collegare qualsiasi server MCP esterno (Google Calendar, Gmail,
Home Assistant, Notion, GitHub, Filesystem, ecc.), sincronizzarne i tool
e assegnarli in sicurezza ai singoli domini/agenti con blocco read-only o
approvazione umana prima delle mutazioni.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from mcp import ClientSession, StdioServerParameters
from mcp.client.sse import sse_client
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

import database
import secrets_vault

MCP_TIMEOUT_SEC = 25.0

MCP_PRESETS: List[Dict[str, Any]] = [
    {
        "id": "home_assistant",
        "label": "Home Assistant (HTTP/SSE)",
        "transport": "http",
        "command": "",
        "args": [],
        "url": "http://homeassistant.local:8123/mcp_server/sse",
        "allowed_domains": ["home"],
        "read_only": False,
        "env_hint": "",
        "headers_hint": '{"Authorization": "Bearer INS_TUO_TOKEN_HA"}',
        "hint": "Abilita l'integrazione ufficiale 'Model Context Protocol Server' in Home Assistant e incolla un Long-Lived Access Token negli header.",
    },
    {
        "id": "google_calendar",
        "label": "Google Calendar (stdio npx)",
        "transport": "stdio",
        "command": "npx",
        "args": ["-y", "@cocal/google-calendar-mcp"],
        "url": "",
        "allowed_domains": ["mail", "global"],
        "read_only": True,
        "env_hint": '{"GOOGLE_OAUTH_CREDENTIALS": "C:\\\\percorso\\\\gcp-oauth.keys.json"}',
        "headers_hint": "",
        "hint": "Richiede Node.js (npx) e il file OAuth Desktop JSON scaricato da Google Cloud Console.",
    },
    {
        "id": "filesystem",
        "label": "Cartella Locale Extra (stdio npx)",
        "transport": "stdio",
        "command": "npx",
        "args": ["-y", "@modelcontextprotocol/server-filesystem", "C:\\Users\\Public"],
        "url": "",
        "allowed_domains": ["global", "work", "dev"],
        "read_only": True,
        "env_hint": "",
        "headers_hint": "",
        "hint": "Espone in sola lettura (o scrittura se sbloccata) una cartella specifica al di fuori del progetto.",
    },
    {
        "id": "custom_stdio",
        "label": "MCP Locale Custom (stdio)",
        "transport": "stdio",
        "command": "uvx",
        "args": ["mcp-server-sqlite", "--db-path", "dati.db"],
        "url": "",
        "allowed_domains": ["*"],
        "read_only": True,
        "env_hint": "{}",
        "headers_hint": "",
        "hint": "Qualsiasi server MCP avviabile via npx, uvx, python o eseguibile locale.",
    },
    {
        "id": "custom_http",
        "label": "MCP Remoto Custom (HTTP / SSE)",
        "transport": "http",
        "command": "",
        "args": [],
        "url": "http://127.0.0.1:3000/mcp",
        "allowed_domains": ["*"],
        "read_only": True,
        "env_hint": "",
        "headers_hint": '{"Authorization": "Bearer ..."}',
        "hint": "Supporta sia Streamable HTTP (/mcp) che SSE (/sse) con fallback automatico.",
    },
]

_MUTATIVE_NAME_RE = re.compile(
    r"(?:^|_|-)(?:send|write|edit|delete|remove|drop|create|insert|update|post|put|patch|set|turn|toggle|execute|run|trigger|reply|move|archive|trash|modify|start|stop|call_service)(?:$|_|-)",
    re.IGNORECASE,
)


def _slug_part(raw: str, max_len: int = 24) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "_", (raw or "").strip()).strip("_")
    return (clean or "tool")[:max_len]


def make_mcp_openai_name(server_id: str, raw_tool_name: str) -> str:
    sid = _slug_part(server_id, 14)
    tname = _slug_part(raw_tool_name, 38)
    return f"mcp__{sid}__{tname}"


def is_mcp_tool_name(tool_name: str) -> bool:
    return bool(tool_name and tool_name.startswith("mcp__"))


def is_mutative_mcp_tool(raw_name: str, read_only_hint: Optional[bool] = None) -> bool:
    if read_only_hint is True and not _MUTATIVE_NAME_RE.search(raw_name or ""):
        return False
    if read_only_hint is False:
        return True
    return bool(_MUTATIVE_NAME_RE.search(raw_name or ""))


def sanitize_mcp_server(srv: Dict[str, Any]) -> Dict[str, Any]:
    env_dict = secrets_vault.decrypt_json(str(srv.get("env_enc") or ""), default={})
    hdr_dict = secrets_vault.decrypt_json(str(srv.get("headers_enc") or ""), default={})
    return {
        "id": srv.get("id", ""),
        "owner_id": srv.get("owner_id", "default"),
        "name": srv.get("name", ""),
        "transport": srv.get("transport", "stdio"),
        "command": srv.get("command", ""),
        "args": list(srv.get("args") or []),
        "url": srv.get("url", ""),
        "env_keys": sorted(str(k) for k in env_dict.keys()),
        "header_keys": sorted(str(k) for k in hdr_dict.keys()),
        "has_env": bool(env_dict),
        "has_headers": bool(hdr_dict),
        "allowed_domains": list(srv.get("allowed_domains") or ["*"]),
        "enabled": bool(srv.get("enabled", True)),
        "read_only": bool(srv.get("read_only", True)),
        "tools": list(srv.get("tools") or []),
        "last_status": srv.get("last_status") or "idle",
        "last_error": srv.get("last_error") or "",
        "last_sync_at": srv.get("last_sync_at"),
        "created_at": srv.get("created_at"),
        "updated_at": srv.get("updated_at"),
    }


def _normalize_schema(schema: Any) -> Dict[str, Any]:
    if isinstance(schema, dict) and schema.get("type") == "object":
        return schema
    if isinstance(schema, dict) and "properties" in schema:
        out = dict(schema)
        out["type"] = "object"
        return out
    return {"type": "object", "properties": {}}


async def _with_mcp_session(srv: Dict[str, Any], fn):
    transport = (srv.get("transport") or "stdio").strip().lower()
    if transport == "stdio":
        cmd = str(srv.get("command") or "").strip()
        if not cmd:
            raise ValueError("Comando stdio mancante.")
        args = [str(a) for a in (srv.get("args") or [])]
        custom_env = secrets_vault.decrypt_json(str(srv.get("env_enc") or ""), default={})
        merged_env = dict(os.environ)
        for k, v in custom_env.items():
            merged_env[str(k)] = str(v)
        params = StdioServerParameters(command=cmd, args=args, env=merged_env)
        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await asyncio.wait_for(session.initialize(), timeout=MCP_TIMEOUT_SEC)
                return await asyncio.wait_for(fn(session), timeout=MCP_TIMEOUT_SEC)

    url = str(srv.get("url") or "").strip()
    if not url:
        raise ValueError("URL server MCP HTTP/SSE mancante.")
    headers = {str(k): str(v) for k, v in secrets_vault.decrypt_json(str(srv.get("headers_enc") or ""), default={}).items()}

    if transport == "sse" or url.lower().endswith("/sse"):
        async with sse_client(url, headers=headers or None, timeout=MCP_TIMEOUT_SEC) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await asyncio.wait_for(session.initialize(), timeout=MCP_TIMEOUT_SEC)
                return await asyncio.wait_for(fn(session), timeout=MCP_TIMEOUT_SEC)

    # Streamable HTTP con fallback automatico a SSE se il server usa il vecchio endpoint
    try:
        async with create_mcp_http_client(headers=headers or None) as hc:
            async with streamable_http_client(url, http_client=hc) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await asyncio.wait_for(session.initialize(), timeout=MCP_TIMEOUT_SEC)
                    return await asyncio.wait_for(fn(session), timeout=MCP_TIMEOUT_SEC)
    except Exception:
        async with sse_client(url, headers=headers or None, timeout=MCP_TIMEOUT_SEC) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await asyncio.wait_for(session.initialize(), timeout=MCP_TIMEOUT_SEC)
                return await asyncio.wait_for(fn(session), timeout=MCP_TIMEOUT_SEC)


def _format_exc(exc: BaseException) -> str:
    subs = getattr(exc, "exceptions", None)
    if subs:
        return "; ".join(_format_exc(s) for s in subs[:3])
    return f"{type(exc).__name__}: {exc}"


async def test_and_sync_mcp_server(server_id: str) -> Dict[str, Any]:
    srv = database.get_mcp_server(server_id)
    if not srv:
        raise ValueError(f"Server MCP '{server_id}' non trovato.")

    async def _discover(session: ClientSession) -> List[Dict[str, Any]]:
        resp = await session.list_tools()
        items: List[Dict[str, Any]] = []
        for t in getattr(resp, "tools", []) or []:
            raw_name = str(getattr(t, "name", "") or "")
            if not raw_name:
                continue
            ann = getattr(t, "annotations", None)
            ro_hint = getattr(ann, "readOnlyHint", None) if ann is not None else None
            items.append({
                "openai_name": make_mcp_openai_name(server_id, raw_name),
                "raw_name": raw_name,
                "description": str(getattr(t, "description", "") or f"Tool MCP {raw_name} ({srv['name']})"),
                "parameters": _normalize_schema(getattr(t, "inputSchema", None)),
                "read_only_hint": ro_hint,
                "mutative": is_mutative_mcp_tool(raw_name, ro_hint),
            })
        return items

    now = datetime.now(timezone.utc).isoformat()
    try:
        tools = await _with_mcp_session(srv, _discover)
        database.update_mcp_server_sync(
            server_id,
            tools=tools,
            last_status="ok",
            last_error="",
            last_sync_at=now,
        )
        return {"ok": True, "tools": tools, "count": len(tools), "error": ""}
    except Exception as exc:
        err = _format_exc(exc)
        database.update_mcp_server_sync(
            server_id,
            last_status="error",
            last_error=err,
            last_sync_at=now,
        )
        return {"ok": False, "tools": list(srv.get("tools") or []), "count": 0, "error": err}


def _server_allows_domain(srv: Dict[str, Any], domain: str) -> bool:
    allowed = [str(d).strip().lower() for d in (srv.get("allowed_domains") or ["*"]) if str(d).strip()]
    if "*" in allowed or "all" in allowed:
        return True
    dom = (domain or "global").strip().lower() or "global"
    return dom in allowed


def get_mcp_tools_for_domain(domain: str = "global", owner_id: str = "default") -> List[Dict[str, Any]]:
    """Restituisce gli schemi OpenAI `tools` dei server MCP attivi consentiti per il dominio."""
    out: List[Dict[str, Any]] = []
    seen_names: set[str] = set()
    for srv in database.list_mcp_servers(owner_id=owner_id):
        if not srv.get("enabled"):
            continue
        if not _server_allows_domain(srv, domain):
            continue
        for t in srv.get("tools") or []:
            oname = str(t.get("openai_name") or "")
            if not oname or oname in seen_names:
                continue
            seen_names.add(oname)
            desc = str(t.get("description") or "")
            ro_badge = " [MCP sola lettura]" if srv.get("read_only") else " [MCP]"
            out.append({
                "type": "function",
                "function": {
                    "name": oname,
                    "description": f"[{srv.get('name', 'MCP')}]{ro_badge} {desc}".strip()[:1024],
                    "parameters": _normalize_schema(t.get("parameters")),
                },
            })
    return out


def find_mcp_tool_binding(openai_name: str, owner_id: str = "default") -> Optional[Tuple[Dict[str, Any], Dict[str, Any]]]:
    for srv in database.list_mcp_servers(owner_id=owner_id):
        if not srv.get("enabled"):
            continue
        for t in srv.get("tools") or []:
            if t.get("openai_name") == openai_name:
                return srv, t
    return None


def requires_approval_for_mcp_tool(openai_name: str, owner_id: str = "default") -> bool:
    found = find_mcp_tool_binding(openai_name, owner_id=owner_id)
    if not found:
        return False
    srv, tool_meta = found
    if srv.get("read_only"):
        return False
    return bool(tool_meta.get("mutative", True))


def _format_mcp_result(res: Any) -> str:
    is_err = bool(getattr(res, "isError", False))
    chunks: List[str] = []
    for block in getattr(res, "content", []) or []:
        btype = getattr(block, "type", "")
        if btype == "text":
            chunks.append(str(getattr(block, "text", "")))
        elif hasattr(block, "model_dump"):
            chunks.append(json.dumps(block.model_dump(), ensure_ascii=False))
        else:
            chunks.append(str(block))
    if getattr(res, "structuredContent", None) is not None and not chunks:
        chunks.append(json.dumps(res.structuredContent, ensure_ascii=False))
    text = "\n".join(c for c in chunks if c).strip() or "(eseguito senza output testuale)"
    if is_err:
        return f"ERROR: [MCP] {text}"
    return text[:12000]


async def execute_mcp_tool(
    openai_name: str,
    args: Dict[str, Any],
    *,
    domain: str = "global",
    owner_id: str = "default",
) -> str:
    found = find_mcp_tool_binding(openai_name, owner_id=owner_id)
    if not found:
        return f"ERROR: Tool MCP '{openai_name}' non trovato o server disabilitato."
    srv, tool_meta = found
    if not _server_allows_domain(srv, domain):
        return f"ERROR: Il server MCP '{srv.get('name')}' non e' autorizzato per il dominio '{domain}'."
    if srv.get("read_only") and tool_meta.get("mutative"):
        return (
            f"ERROR: Il server MCP '{srv.get('name')}' e' in modalita' Sola Lettura e blocca il comando "
            f"`{tool_meta.get('raw_name')}`. L'utente puo' disattivare 'Sola lettura' nelle Impostazioni -> Connessioni & MCP se desidera consentire modifiche."
        )

    raw_name = str(tool_meta.get("raw_name") or "")

    async def _call(session: ClientSession) -> str:
        res = await session.call_tool(raw_name, arguments=args or {})
        return _format_mcp_result(res)

    try:
        return await _with_mcp_session(srv, _call)
    except Exception as exc:
        return f"ERROR: Esecuzione tool MCP '{raw_name}' su '{srv.get('name')}' fallita: {_format_exc(exc)}"
