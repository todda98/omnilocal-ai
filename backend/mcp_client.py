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
import pc_noca_layer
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
        # Non ereditare credenziali del processo: solo l'env esplicito del server MCP
        # viene aggiunto all'ambiente ripulito.
        merged_env = pc_noca_layer.scrub_subprocess_env()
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


def _extract_tool_ui_meta(tool_obj: Any) -> Dict[str, Any]:
    """Estrae i metadati MCP Apps (SEP-1865) `_meta.ui` o legacy `_meta['ui/resourceUri']`."""
    raw_meta = getattr(tool_obj, "meta", None) or getattr(tool_obj, "_meta", None)
    if not isinstance(raw_meta, dict):
        if hasattr(tool_obj, "model_dump"):
            dumped = tool_obj.model_dump(by_alias=True)
            raw_meta = dumped.get("_meta") or dumped.get("meta")
    if not isinstance(raw_meta, dict):
        return {}
    ui_block = raw_meta.get("ui") if isinstance(raw_meta.get("ui"), dict) else {}
    res_uri = str(ui_block.get("resourceUri") or raw_meta.get("ui/resourceUri") or "").strip()
    if res_uri and not res_uri.startswith("ui://"):
        res_uri = ""
    vis = ui_block.get("visibility")
    if not isinstance(vis, list):
        vis = ["model", "app"]
    else:
        vis = [str(v) for v in vis if str(v) in ("model", "app")] or ["model", "app"]
    out: Dict[str, Any] = {"visibility": vis}
    if res_uri:
        out["resource_uri"] = res_uri
    return out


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
            ui_meta = _extract_tool_ui_meta(t)
            items.append({
                "openai_name": make_mcp_openai_name(server_id, raw_name),
                "raw_name": raw_name,
                "title": str(getattr(t, "title", "") or raw_name),
                "description": str(getattr(t, "description", "") or f"Tool MCP {raw_name} ({srv['name']})"),
                "parameters": _normalize_schema(getattr(t, "inputSchema", None)),
                "read_only_hint": ro_hint,
                "mutative": is_mutative_mcp_tool(raw_name, ro_hint),
                "ui_resource_uri": ui_meta.get("resource_uri", ""),
                "ui_visibility": ui_meta.get("visibility", ["model", "app"]),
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
            # Rispetta visibility SEP-1865: i tool `["app"]` sono nascosti al modello
            vis = t.get("ui_visibility") or ["model", "app"]
            if "model" not in vis:
                continue
            oname = str(t.get("openai_name") or "")
            if not oname or oname in seen_names:
                continue
            seen_names.add(oname)
            desc = str(t.get("description") or "")
            ro_badge = " [MCP sola lettura]" if srv.get("read_only") else " [MCP]"
            app_badge = " [UI App]" if t.get("ui_resource_uri") else ""
            out.append({
                "type": "function",
                "function": {
                    "name": oname,
                    "description": f"[{srv.get('name', 'MCP')}]{ro_badge}{app_badge} {desc}".strip()[:1024],
                    "parameters": _normalize_schema(t.get("parameters")),
                },
            })
    return out


# --- MCP 2.0: Lazy Schemas (risparmio token su LLM locali) -------------------

MCP_LAZY_THRESHOLD = 6

MCP_LAZY_META_TOOLS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "mcp_get_tool_schema",
            "description": "Legge lo schema JSON completo (parametri richiesti e tipi) di un tool MCP elencato nell'indice lazy prima di invocarlo.",
            "parameters": {
                "type": "object",
                "properties": {
                    "tool_name": {"type": "string", "description": "Nome del tool MCP (es. mcp__server__tool)."},
                },
                "required": ["tool_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mcp_call_tool",
            "description": "Invoca un tool MCP lazy passando il nome del tool e il dizionario arguments conforme allo schema.",
            "parameters": {
                "type": "object",
                "properties": {
                    "tool_name": {"type": "string", "description": "Nome del tool MCP (es. mcp__server__tool)."},
                    "arguments": {"type": "object", "description": "Argomenti JSON del tool."},
                },
                "required": ["tool_name"],
            },
        },
    },
]


def get_mcp_tools_for_agent(
    domain: str = "global",
    owner_id: str = "default",
    *,
    lazy_mode: str = "auto",
) -> Tuple[List[Dict[str, Any]], str]:
    """Restituisce `(tools_for_llm, lazy_index_prompt)`.

    In modalita' lazy (`lazy_mode == 'on'` oppure `lazy_mode == 'auto'` con > 6 tool MCP),
    al modello vengono passati solo 2 meta-tool (`mcp_get_tool_schema` + `mcp_call_tool`)
    e un indice testuale compatto, risparmiando migliaia di token sugli LLM locali.
    """
    full_tools = get_mcp_tools_for_domain(domain=domain, owner_id=owner_id)
    if not full_tools:
        return [], ""
    use_lazy = (lazy_mode == "on") or (lazy_mode == "auto" and len(full_tools) > MCP_LAZY_THRESHOLD)
    if not use_lazy:
        return full_tools, ""
    lines = [
        f"[TOOL MCP LAZY DISPONIBILI ({len(full_tools)} tool — schema on-demand)]:",
        "Per usare uno di questi tool, chiama prima `mcp_get_tool_schema(tool_name)` per vederne i parametri esatti, poi `mcp_call_tool(tool_name, arguments)`:",
    ]
    for t in full_tools[:80]:
        fn = t["function"]
        lines.append(f"- `{fn['name']}`: {fn['description'][:160]}")
    return list(MCP_LAZY_META_TOOLS), "\n".join(lines)


def get_mcp_tool_schema_json(tool_name: str, owner_id: str = "default") -> str:
    found = find_mcp_tool_binding(tool_name, owner_id=owner_id)
    if not found:
        return f"ERROR: Tool MCP '{tool_name}' non trovato o server disabilitato."
    srv, tool_meta = found
    payload = {
        "tool_name": tool_meta.get("openai_name"),
        "server": srv.get("name"),
        "read_only": bool(srv.get("read_only")),
        "mutative": bool(tool_meta.get("mutative")),
        "description": tool_meta.get("description") or "",
        "parameters": _normalize_schema(tool_meta.get("parameters")),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


# --- MCP 2.0: Import / Export mcp_config.json standard -----------------------

def import_mcp_config_json(raw_json: str, owner_id: str = "default") -> Dict[str, Any]:
    """Importa server MCP da un file `mcp_config.json` standard (`{\"mcpServers\": {...}}`)."""
    parsed = json.loads(raw_json)
    if not isinstance(parsed, dict):
        raise ValueError("Il JSON deve essere un oggetto con chiave 'mcpServers'.")
    servers_map = parsed.get("mcpServers") if isinstance(parsed.get("mcpServers"), dict) else parsed.get("servers")
    if not isinstance(servers_map, dict) or not servers_map:
        raise ValueError("Nessuna voce valida trovata in 'mcpServers'.")

    existing_by_name = {
        str(s.get("name") or "").strip().lower(): s
        for s in database.list_mcp_servers(owner_id=owner_id)
    }
    imported: List[Dict[str, Any]] = []
    skipped: List[str] = []

    for name, cfg in servers_map.items():
        if not isinstance(cfg, dict):
            skipped.append(str(name))
            continue
        clean_name = str(name).strip()
        if not clean_name:
            continue
        cmd = str(cfg.get("command") or "").strip()
        url = str(cfg.get("url") or cfg.get("serverUrl") or cfg.get("httpUrl") or "").strip()
        if not cmd and not url:
            skipped.append(clean_name)
            continue
        transport = str(cfg.get("transport") or ("stdio" if cmd else ("sse" if url.lower().endswith("/sse") else "http"))).strip().lower()
        args = [str(a) for a in (cfg.get("args") or [])] if isinstance(cfg.get("args"), list) else []
        env = cfg.get("env") if isinstance(cfg.get("env"), dict) else None
        headers = cfg.get("headers") if isinstance(cfg.get("headers"), dict) else None
        allowed_domains = cfg.get("allowed_domains") if isinstance(cfg.get("allowed_domains"), list) else ["*"]
        read_only = bool(cfg.get("read_only", True))
        enabled = bool(cfg.get("enabled", True))
        prev = existing_by_name.get(clean_name.lower())
        saved = database.upsert_mcp_server({
            "id": prev["id"] if prev else None,
            "owner_id": owner_id,
            "name": clean_name,
            "transport": transport,
            "command": cmd,
            "args": args,
            "url": url,
            "env_enc": secrets_vault.encrypt_json(env) if env else None,
            "headers_enc": secrets_vault.encrypt_json(headers) if headers else None,
            "allowed_domains": allowed_domains,
            "enabled": enabled,
            "read_only": read_only,
        })
        imported.append(sanitize_mcp_server(saved))

    return {"ok": True, "imported": len(imported), "skipped": skipped, "servers": imported}


def export_mcp_config_json(owner_id: str = "default") -> Dict[str, Any]:
    """Esporta i server MCP configurati nel formato standard `mcp_config.json` (senza segreti in chiaro)."""
    mcp_servers: Dict[str, Any] = {}
    for s in database.list_mcp_servers(owner_id=owner_id):
        name = str(s.get("name") or s.get("id"))
        entry: Dict[str, Any] = {
            "transport": s.get("transport") or "stdio",
            "allowed_domains": list(s.get("allowed_domains") or ["*"]),
            "read_only": bool(s.get("read_only", True)),
            "enabled": bool(s.get("enabled", True)),
        }
        if s.get("command"):
            entry["command"] = s["command"]
            entry["args"] = list(s.get("args") or [])
        if s.get("url"):
            entry["url"] = s["url"]
        env_keys = list(secrets_vault.decrypt_json(str(s.get("env_enc") or ""), default={}).keys())
        if env_keys:
            entry["env"] = {k: f"${{{k}}}" for k in env_keys}
        hdr_keys = list(secrets_vault.decrypt_json(str(s.get("headers_enc") or ""), default={}).keys())
        if hdr_keys:
            entry["headers"] = {k: "<INSERISCI_VALORE>" for k in hdr_keys}
        mcp_servers[name] = entry
    return {"mcpServers": mcp_servers}


# --- MCP Apps (SEP-1865: ui:// resource + sandboxed JSON-RPC bridge) ---------

MAX_MCP_APP_HTML_BYTES = 10 * 1024 * 1024  # 10 MiB spec SEP-1865


def list_mcp_apps(owner_id: str = "default") -> List[Dict[str, Any]]:
    """Elenca tutte le MCP App (`ui://`) esposte dai server MCP abilitati."""
    apps: List[Dict[str, Any]] = []
    for srv in database.list_mcp_servers(owner_id=owner_id):
        if not srv.get("enabled"):
            continue
        for t in srv.get("tools") or []:
            uri = str(t.get("ui_resource_uri") or "").strip()
            if not uri.startswith("ui://"):
                continue
            apps.append({
                "id": f"{srv['id']}::{t.get('raw_name')}",
                "server_id": srv["id"],
                "server_name": srv.get("name") or srv["id"],
                "tool_name": t.get("raw_name") or "",
                "openai_name": t.get("openai_name") or "",
                "title": t.get("title") or t.get("raw_name") or "MCP App",
                "description": t.get("description") or "",
                "resource_uri": uri,
                "read_only": bool(srv.get("read_only", True)),
            })
    return apps


async def fetch_mcp_app_resource(server_id: str, resource_uri: str) -> Dict[str, Any]:
    """Scarica l'HTML self-contained di una risorsa `ui://` dal server MCP."""
    uri = (resource_uri or "").strip()
    if not uri.startswith("ui://"):
        raise ValueError("Solo risorse con schema `ui://` sono ammesse per le MCP App.")
    srv = database.get_mcp_server(server_id)
    if not srv or not srv.get("enabled"):
        raise ValueError("Server MCP non trovato o disabilitato.")

    async def _read(session: ClientSession) -> Dict[str, Any]:
        res = await session.read_resource(uri)
        contents = getattr(res, "contents", []) or []
        for c in contents:
            text = getattr(c, "text", None)
            if isinstance(text, str) and text.strip():
                raw_bytes = text.encode("utf-8", errors="replace")
                if len(raw_bytes) > MAX_MCP_APP_HTML_BYTES:
                    raise ValueError("Risorsa MCP App oltre il limite di 10 MiB.")
                mime = str(getattr(c, "mimeType", "") or "text/html;profile=mcp-app")
                meta = getattr(c, "meta", None) or getattr(c, "_meta", None) or {}
                ui_meta = meta.get("ui") if isinstance(meta, dict) and isinstance(meta.get("ui"), dict) else {}
                return {
                    "ok": True,
                    "server_id": server_id,
                    "resource_uri": uri,
                    "mime_type": mime,
                    "html": text,
                    "prefers_border": bool(ui_meta.get("prefersBorder", True)),
                    "csp": ui_meta.get("csp") or {},
                }
        raise ValueError(f"La risorsa `{uri}` non contiene HTML leggibile.")

    return await _with_mcp_session(srv, _read)


async def call_mcp_app_tool(
    server_id: str,
    raw_tool_name: str,
    arguments: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Invoca un tool sul server proprietario di una MCP App (per il bridge JSON-RPC iframe)."""
    srv = database.get_mcp_server(server_id)
    if not srv or not srv.get("enabled"):
        raise ValueError("Server MCP non trovato o disabilitato.")
    tool_meta = next((t for t in (srv.get("tools") or []) if t.get("raw_name") == raw_tool_name), None)
    if not tool_meta:
        raise ValueError(f"Tool '{raw_tool_name}' non trovato sul server '{srv.get('name')}'.")
    vis = tool_meta.get("ui_visibility") or ["model", "app"]
    if "app" not in vis:
        raise PermissionError(f"Tool '{raw_tool_name}' non autorizzato alla chiamata dall'app.")
    if srv.get("read_only") and tool_meta.get("mutative"):
        raise PermissionError(f"Server '{srv.get('name')}' in Sola Lettura: azione '{raw_tool_name}' bloccata.")

    async def _call(session: ClientSession) -> Dict[str, Any]:
        res = await session.call_tool(raw_tool_name, arguments=arguments or {})
        content_blocks = []
        for b in getattr(res, "content", []) or []:
            if hasattr(b, "model_dump"):
                content_blocks.append(b.model_dump())
            else:
                content_blocks.append({"type": getattr(b, "type", "text"), "text": str(getattr(b, "text", b))})
        return {
            "ok": not bool(getattr(res, "isError", False)),
            "isError": bool(getattr(res, "isError", False)),
            "content": content_blocks,
            "structuredContent": getattr(res, "structuredContent", None),
            "text": _format_mcp_result(res),
        }

    return await _with_mcp_session(srv, _call)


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
