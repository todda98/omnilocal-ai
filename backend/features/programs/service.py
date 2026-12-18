"""Logica dei Programmi: registro, esecuzione CLI con allowlist/approvazione, connettori MCP."""
from __future__ import annotations

import json
import os
import shlex
import sqlite3
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import repository as repo

BUILTIN_PROGRAMS: List[Dict[str, Any]] = [
    {
        "id": "builtin-expense-tracker",
        "name": "Spese — Expense Tracker",
        "description": "Clone completo dell'app Expense Tracker: import Revolut/altre banche e Excel, dashboard, movimenti, budget, patrimonio, investimenti e regole. Dati sincronizzati con OmniLocal e condivisi con l'agente.",
        "kind": "webapp",
        "target_tab": "expense-tracker",
        "target_url": "/apps/expense-tracker/",
        "icon": "receipt",
        "builtin": True,
        "requires_approval": False,
        "enabled": True,
    },
    {
        "id": "builtin-pantry",
        "name": "Dispensa",
        "description": "Scorte di casa, scadenze, soglie minime e lista della spesa condivisa con l'agente.",
        "kind": "internal",
        "target_tab": "pantry",
        "icon": "fridge",
        "builtin": True,
        "requires_approval": False,
        "enabled": True,
    },
]

DEFAULT_ALLOWLIST = ["python", "python3", "node", "npm", "git", "ffmpeg", "7z"]
MAX_OUTPUT_CHARS = 8000


def _load_json(value: Any, fallback: Any) -> Any:
    if isinstance(value, (list, dict)):
        return value
    if not value:
        return fallback
    try:
        return json.loads(value)
    except Exception:
        return fallback


def serialize_program(row: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(row)
    out["args"] = _load_json(out.pop("args_json", "[]"), [])
    out["env"] = _load_json(out.pop("env_json", "{}"), {})
    out["allowlist"] = _load_json(out.pop("allowlist_json", "[]"), [])
    out["enabled"] = bool(out.get("enabled"))
    out["requires_approval"] = bool(out.get("requires_approval"))
    out["builtin"] = bool(out.get("builtin"))
    out["available"] = True
    out["unavailable_reason"] = ""
    if out.get("kind") == "webapp":
        target_url = str(out.get("target_url") or "").strip()
        if target_url.startswith("/apps/"):
            slug = target_url[len("/apps/") :].strip("/").split("/", 1)[0]
            if slug:
                from features.apps.factory import app_root_for
                if app_root_for(slug) is None:
                    out["available"] = False
                    out["unavailable_reason"] = (
                        f"Bundle web non disponibile per '{slug}': esegui la build dell'app "
                        "(o usa il profilo Docker completo)."
                    )
                    out["last_status"] = "non disponibile"
    return out


def ensure_builtins(owner_id: str = "default") -> None:
    # La vecchia sezione "Finanze" è stata unificata nell'app Spese: rimuovi il
    # programma interno legacy, se presente.
    try:
        import database
        with database.get_connection() as conn:
            conn.execute(
                "DELETE FROM programs WHERE builtin = 1 AND target_tab = 'finance'"
            )
            conn.commit()
    except Exception:
        pass
    for prog in BUILTIN_PROGRAMS:
        if repo.find_builtin(owner_id, prog["target_tab"]):
            continue
        row = dict(prog)
        if owner_id != "default":
            row["id"] = f"{prog['id']}--{owner_id}"
        row["args_json"] = "[]"
        row["env_json"] = "{}"
        row["allowlist_json"] = "[]"
        row["last_status"] = "pronto"
        try:
            repo.insert_program(owner_id, row)
        except sqlite3.IntegrityError:
            # id rimasto occupato da una riga legacy di un altro owner
            row["id"] = f"{prog['id']}--{owner_id}"
            try:
                repo.insert_program(owner_id, row)
            except sqlite3.IntegrityError:
                pass


def list_programs(owner_id: str = "default") -> List[Dict[str, Any]]:
    ensure_builtins(owner_id)
    return [serialize_program(p) for p in repo.list_programs(owner_id)]


def overview(owner_id: str = "default") -> Dict[str, Any]:
    programs = list_programs(owner_id)
    servers = []
    for srv in repo.list_mcp_servers(owner_id):
        servers.append({
            "id": srv["id"], "name": srv["name"], "transport": srv["transport"],
            "enabled": bool(srv["enabled"]), "last_status": srv.get("last_status") or "idle",
            "last_error": srv.get("last_error") or "",
            "tools_count": len(_load_json(srv.get("tools_cache_json"), [])),
        })
    return {
        "programs": programs,
        "mcp_servers": servers,
        "runs": repo.list_recent_runs(owner_id, limit=20),
        "default_allowlist": DEFAULT_ALLOWLIST,
    }


def _validate(owner_id: str, data: Dict[str, Any], program_id: str = "") -> None:
    name = str(data.get("name") or "").strip()
    if not name:
        raise ValueError("Il nome del programma è obbligatorio")
    kind = data.get("kind") or "cli"
    if kind == "cli":
        command = str(data.get("command") or "").strip()
        if not command:
            raise ValueError("Per un programma CLI indica il comando da eseguire")
        if not data.get("allowlist"):
            raise ValueError("Indica almeno un comando consentito nella allowlist")
    elif kind == "mcp":
        if not data.get("mcp_server_id"):
            raise ValueError("Scegli il server MCP da collegare")
        if not all(s["id"] != data["mcp_server_id"] for s in repo.list_mcp_servers(owner_id)):
            raise ValueError("Server MCP non trovato")
    elif kind == "internal":
        if not data.get("target_tab"):
            raise ValueError("Indica la sezione interna da aprire")
    elif kind == "webapp":
        url = str(data.get("target_url") or "").strip()
        if not url.startswith("/") and not url.startswith("http://") and not url.startswith("https://"):
            raise ValueError("Per un'app web indica un URL valido (percorso che inizia con / oppure http/https)")
    if program_id:
        existing = repo.get_program(program_id, owner_id)
        if not existing:
            raise ValueError("Programma non trovato")
        if existing.get("builtin"):
            raise ValueError("I programmi interni predefiniti non si modificano")


def create_program(owner_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    data = dict(data)
    _validate(owner_id, data)
    row = {
        "name": data["name"].strip(),
        "description": data.get("description") or "",
        "kind": data.get("kind") or "cli",
        "command": data.get("command") or "",
        "args_json": json.dumps(data.get("args") or [], ensure_ascii=False),
        "cwd": data.get("cwd") or "",
        "env_json": json.dumps(data.get("env") or {}, ensure_ascii=False),
        "mcp_server_id": data.get("mcp_server_id") or "",
        "target_tab": data.get("target_tab") or "",
        "target_url": data.get("target_url") or "",
        "enabled": bool(data.get("enabled", True)),
        "requires_approval": bool(data.get("requires_approval", True)),
        "timeout_sec": int(data.get("timeout_sec") or 30),
        "allowlist_json": json.dumps(data.get("allowlist") or [], ensure_ascii=False),
        "icon": data.get("icon") or "",
        "builtin": False,
    }
    return serialize_program(repo.insert_program(owner_id, row))


def patch_program(owner_id: str, program_id: str, patch: Dict[str, Any]) -> Dict[str, Any]:
    existing = repo.get_program(program_id, owner_id)
    if not existing:
        raise ValueError("Programma non trovato")
    if existing.get("builtin"):
        raise ValueError("I programmi interni predefiniti non si modificano")
    merged = serialize_program(existing)
    for key, value in patch.items():
        if value is not None:
            merged[key] = value
    _validate(owner_id, merged, program_id)
    fields: Dict[str, Any] = {}
    for key in (
        "name", "description", "kind", "command", "cwd", "mcp_server_id",
        "target_tab", "target_url", "enabled", "requires_approval", "timeout_sec", "icon",
    ):
        if key in patch and patch[key] is not None:
            fields[key] = patch[key]
    if patch.get("args") is not None:
        fields["args_json"] = json.dumps(patch["args"], ensure_ascii=False)
    if patch.get("env") is not None:
        fields["env_json"] = json.dumps(patch["env"], ensure_ascii=False)
    if patch.get("allowlist") is not None:
        fields["allowlist_json"] = json.dumps(patch["allowlist"], ensure_ascii=False)
    return serialize_program(repo.update_program(program_id, owner_id, fields) or existing)


def delete_program(owner_id: str, program_id: str) -> bool:
    existing = repo.get_program(program_id, owner_id)
    if existing and existing.get("builtin"):
        raise ValueError("I programmi interni predefiniti non si eliminano")
    return repo.delete_program(program_id, owner_id)


def _resolve_executable(token: str) -> str:
    return Path(token.strip().strip('"').strip("'")).name.lower()


def run_program(owner_id: str, program_id: str, approved: bool = False,
                triggered_by: str = "manual") -> Dict[str, Any]:
    row = repo.get_program(program_id, owner_id)
    if not row:
        raise ValueError("Programma non trovato")
    prog = serialize_program(row)
    if not prog["enabled"]:
        return {"ok": False, "needs_approval": False, "error": "Programma disattivato"}
    if prog["kind"] == "internal":
        return {
            "ok": False, "needs_approval": False, "kind": "internal",
            "target_tab": prog.get("target_tab") or "",
            "message": f"'{prog['name']}' è un modulo interno: aprilo dalla sua sezione.",
        }
    if prog["kind"] == "webapp":
        return {
            "ok": True, "needs_approval": False, "kind": "webapp",
            "target_url": prog.get("target_url") or "",
            "message": f"'{prog['name']}' è un'app web: aprila dall'interfaccia.",
        }
    if prog["kind"] == "mcp":
        return {
            "ok": False, "needs_approval": False, "kind": "mcp",
            "message": "Per un connettore MCP usa 'Scopri strumenti' per sincronizzare i tool del server.",
        }
    if prog.get("requires_approval") and not approved:
        cmd_preview = " ".join([prog.get("command") or ""] + list(prog.get("args") or []))
        return {
            "ok": False, "needs_approval": True, "program": prog,
            "message": f"Confermi l'esecuzione di '{prog['name']}'? Comando: {cmd_preview.strip()}",
        }

    command_text = str(prog.get("command") or "").strip()
    if not command_text:
        return {"ok": False, "needs_approval": False, "error": "Comando mancante"}
    try:
        tokens = shlex.split(command_text, posix=True) + [str(a) for a in (prog.get("args") or [])]
    except ValueError as exc:
        return {"ok": False, "needs_approval": False, "error": f"Comando non valido: {exc}"}
    if not tokens:
        return {"ok": False, "needs_approval": False, "error": "Comando mancante"}

    allowlist = [str(a).strip().lower() for a in (prog.get("allowlist") or []) if str(a).strip()]
    exe = _resolve_executable(tokens[0])
    exe_no_ext = exe[:-4] if exe.lower().endswith(".exe") else exe
    allowed = any(a == exe or a == exe_no_ext or a in (exe + ".exe") for a in allowlist)
    if not allowed:
        return {
            "ok": False, "needs_approval": False,
            "error": f"Comando '{tokens[0]}' non presente nella allowlist ({', '.join(allowlist) or 'vuota'})",
        }

    cwd = str(prog.get("cwd") or "").strip()
    if cwd and not Path(cwd).is_dir():
        return {"ok": False, "needs_approval": False, "error": f"Cartella di lavoro non trovata: {cwd}"}
    if not cwd:
        cwd = str(Path(__file__).resolve().parents[3])

    env = os.environ.copy()
    for key, value in (prog.get("env") or {}).items():
        env[str(key)] = str(value)
    timeout = max(1, min(int(prog.get("timeout_sec") or 30), 300))

    started = datetime.now(timezone.utc)
    t0 = time.perf_counter()
    status = "ok"
    exit_code: Optional[int] = None
    stdout = ""
    stderr = ""
    try:
        proc = subprocess.run(
            tokens, cwd=cwd, env=env, capture_output=True, text=True,
            timeout=timeout, shell=False, encoding="utf-8", errors="replace",
        )
        exit_code = proc.returncode
        stdout = (proc.stdout or "")[-MAX_OUTPUT_CHARS:]
        stderr = (proc.stderr or "")[-MAX_OUTPUT_CHARS:]
        status = "ok" if exit_code == 0 else "error"
    except subprocess.TimeoutExpired as exc:
        status = "timeout"
        stdout = (exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or ""))[-MAX_OUTPUT_CHARS:]
        stderr = f"Timeout dopo {timeout}s"
        exit_code = -1
    except FileNotFoundError:
        status = "error"
        stderr = f"Eseguibile non trovato: {tokens[0]}"
        exit_code = -1
    except Exception as exc:  # noqa: BLE001
        status = "error"
        stderr = f"{type(exc).__name__}: {exc}"
        exit_code = -1
    duration_ms = int((time.perf_counter() - t0) * 1000)
    finished = datetime.now(timezone.utc)

    run = repo.insert_run(owner_id, {
        "program_id": program_id, "status": status, "exit_code": exit_code,
        "stdout": stdout, "stderr": stderr, "duration_ms": duration_ms,
        "triggered_by": triggered_by, "started_at": started.isoformat(),
        "finished_at": finished.isoformat(),
    })
    repo.update_program(program_id, owner_id, {
        "last_run_at": finished.isoformat(), "last_status": status,
    })
    return {"ok": status == "ok", "needs_approval": False, "status": status, "run": run, "program": serialize_program(repo.get_program(program_id, owner_id) or row)}


async def discover_program_mcp(owner_id: str, program_id: str) -> Dict[str, Any]:
    row = repo.get_program(program_id, owner_id)
    if not row:
        raise ValueError("Programma non trovato")
    prog = serialize_program(row)
    server_id = str(prog.get("mcp_server_id") or "").strip()
    if not server_id:
        return {"ok": False, "error": "Nessun server MCP collegato a questo programma"}
    import mcp_client
    res = await mcp_client.test_and_sync_mcp_server(server_id)
    return {"ok": bool(res.get("ok")), "tools": res.get("tools") or [], "count": res.get("count") or 0, "error": res.get("error") or ""}


def list_runs(owner_id: str, program_id: str, limit: int = 20) -> List[Dict[str, Any]]:
    return repo.list_runs(program_id, owner_id, limit)
