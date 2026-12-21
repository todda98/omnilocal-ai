"""Fase 6: esecuzione degli agenti personalizzati (on-demand o via scheduler).

Ogni agente ha nome + scopo (system prompt) + lista di task. L'esecuzione riusa
il loop multi-step di pc_agent.stream_agent_chat contro il target LLM attivo
(local llama-server, Strata o API esterna).

Sicurezza: le esecuzioni PROGRAMMATE (schedule) girano con una allowlist di
strumenti read-only + web + memoria e senza deleghe; quelle MANUALI usano il
livello di accesso configurato sull'agente.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import database
import llm_providers
import pc_agent
import personas as personas_mod
from llama_manager import llama_manager

logger = logging.getLogger("omnilocal.agents")

# Strumenti considerati sicuri per esecuzioni non presiedute (schedule).
SAFE_TOOL_ALLOWLIST = [
    "get_system_info",
    "list_dir",
    "read_file",
    "grep_search",
    "web_search",
    "fetch_url",
    "browser_inspect",
    "ocr_image",
    "vision_describe",
    "save_memory",
    "search_memory",
    "ask_agent",
    "pantry_list",
    "pantry_low_stock",
    "shopping_add",
    "expense_tracker_summary",
    "expense_tracker_search_transactions",
    "program_factory_create",
    "program_factory_write_files",
    "program_factory_read_file",
    "app_list",
    "app_state_get",
]

# Anti-doppio: un agente non può essere in esecuzione due volte contemporaneamente.
_RUNNING: Set[str] = set()

# Anti-loop: coppie (from, to) di consultazioni in corso.
_CONSULTING: Set[tuple] = set()


def parse_mentions(text: str, agents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Rileva le @menzioni (@NomeAgente o @id) in un messaggio testuale."""
    low = (text or "").lower()
    found: List[Dict[str, Any]] = []
    for a in agents:
        name = str(a.get("name") or "").strip()
        if name and f"@{name.lower()}" in low:
            found.append(a)
            continue
        aid = str(a.get("id") or "")
        if aid and f"@{aid.lower()}" in low:
            found.append(a)
    return found


_IGNORED_PROJECT_DIRS = {
    ".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build", ".next", ".mypy_cache", ".pytest_cache",
}
_DATA_SUBDIR_NAMES = {
    "data", "db", "database", "logs", "log", "storage", "output", "outputs",
    "reports", "state", "var", "records", "exports", "metrics", "ledgers",
}
_DATA_FILE_EXTS = {
    ".json", ".jsonl", ".csv", ".tsv", ".db", ".sqlite", ".sqlite3", ".parquet", ".log", ".xlsx",
}


def _human_size(n: int) -> str:
    if n >= 1024 * 1024:
        return f"{n / (1024 * 1024):.1f}MB"
    if n >= 1024:
        return f"{n / 1024:.0f}KB"
    return f"{n}B"


def _pattern_key_for_file(filename: str) -> str:
    """Raggruppa file simili (es. `orders_2026_01.json`, `hl_ledger_p23.jsonl`) in un pattern leggibile."""
    p = Path(filename)
    stem, ext = p.stem, p.suffix.lower()
    tokens = re.split(r"[_-]+", stem)
    if len(tokens) >= 3:
        sep = "_" if "_" in stem else "-"
        return f"{tokens[0]}{sep}{tokens[1]}{sep}*{ext}"
    if len(tokens) == 2 and len(tokens[0]) >= 2:
        sep = "_" if "_" in stem else "-"
        return f"{tokens[0]}{sep}*{ext}"
    return filename


def _summarize_project_data_files(project_path: str, max_entries: int = 18) -> str:
    """Scansione rapida (<10ms) e 100% generica dei file dati/log di un progetto registrato."""
    root = Path(project_path)
    if not root.is_dir():
        return ""
    lines: List[str] = []
    try:
        top_dirs = sorted(
            d.name for d in root.iterdir()
            if d.is_dir() and d.name not in _IGNORED_PROJECT_DIRS and not d.name.startswith(".")
        )
        if top_dirs:
            lines.append(f"  Cartelle: {', '.join(top_dirs[:12])}")
    except Exception:
        return ""

    dirs_to_scan: List[tuple[str, Path]] = [(".", root)]
    for dname in top_dirs:
        if dname.lower() in _DATA_SUBDIR_NAMES:
            dirs_to_scan.append((dname, root / dname))

    grouped: Dict[str, List[tuple[str, float, int]]] = {}
    for rel_dir, dpath in dirs_to_scan[:5]:
        try:
            scanned = 0
            with os.scandir(dpath) as it:
                for entry in it:
                    scanned += 1
                    if scanned > 600:
                        break
                    if not entry.is_file():
                        continue
                    ext = Path(entry.name).suffix.lower()
                    if ext not in _DATA_FILE_EXTS:
                        continue
                    try:
                        st = entry.stat()
                    except OSError:
                        continue
                    pat = _pattern_key_for_file(entry.name)
                    prefix = "" if rel_dir == "." else f"{rel_dir}/"
                    grouped.setdefault(f"{prefix}{pat}", []).append((entry.name, st.st_mtime, st.st_size))
        except Exception:
            continue

    if not grouped:
        return "\n".join(lines)

    # Ordina privilegiando gruppi di file multipli (es. config/ledger/report per entita') + file modificati di recente.
    summary_items: List[tuple[bool, float, str]] = []
    for pat_key, items in grouped.items():
        latest_mtime = max(x[1] for x in items)
        ts_str = datetime.fromtimestamp(latest_mtime).strftime("%Y-%m-%d %H:%M")
        if len(items) == 1:
            fname, _, fsize = items[0]
            rel_prefix = pat_key.rsplit("/", 1)[0] + "/" if "/" in pat_key else ""
            summary_items.append((False, latest_mtime, f"  - {rel_prefix}{fname} ({_human_size(fsize)}, agg. {ts_str})"))
        else:
            max_sz = max(x[2] for x in items)
            examples = ", ".join(sorted(x[0] for x in items)[:3])
            summary_items.append(
                (len(items) >= 3, latest_mtime, f"  - {pat_key} ({len(items)} file, fino a {_human_size(max_sz)}, agg. {ts_str}; es: {examples})")
            )

    summary_items.sort(key=lambda x: (x[0], x[1]), reverse=True)
    lines.append("  File dati/log rilevati:")
    for _, _, line in summary_items[:max_entries]:
        lines.append(line)
    return "\n".join(lines)


def _build_matched_projects_snapshot(context_text: str, projects: List[Dict[str, Any]]) -> str:
    low_ctx = (context_text or "").lower()
    if not low_ctx or not projects:
        return ""
    matched: List[Dict[str, Any]] = []
    seen_paths: Set[str] = set()
    for p in projects:
        pname = str(p.get("name") or "").strip()
        ppath = str(p.get("path") or "").strip()
        if len(pname) < 3 or not ppath or ppath in seen_paths:
            continue
        if pname.lower() in low_ctx:
            seen_paths.add(ppath)
            matched.append(p)
        if len(matched) >= 3:
            break
    if not matched:
        return ""
    blocks: List[str] = []
    for p in matched:
        snap = _summarize_project_data_files(str(p["path"]))
        if snap:
            blocks.append(f"MAPPA DATI DEL PROGETTO '{p['name']}' ({p['path']}):\n{snap}")
    return "\n".join(blocks)


def build_agent_system_prompt(
    agent: Dict[str, Any],
    allow_web_search: bool,
    access_level: str,
    extra_context: str = "",
) -> str:
    name = (agent.get("name") or "Agente").strip() or "Agente"
    purpose = (agent.get("purpose") or "").strip()
    now_local = datetime.now().strftime("%Y-%m-%d %H:%M")
    base = (
        f"Sei '{name}', un agente personale di OmniLocal AI con piena operatività sui propri compiti.\n"
        f"DATA E ORA LOCALE ATTUALE: {now_local}.\n"
    )
    if purpose:
        base += f"SCOPO (descrizione permanente): {purpose}\n"
    base += (
        "Esegui i task dell'utente in autonomia, usando gli strumenti necessari, e concludi "
        "sempre con un report chiaro, concreto e leggibile basato su dati reali.\n"
        "STRATEGIA OPERATIVA AUTOMATICA:\n"
        "- Non chiedere all'utente percorsi, elenchi o nomi file se esistono nella mappa dati del progetto: scoprili da solo.\n"
        "- Non sprecare step a leggere codice sorgente (.py/.ts/.js) quando i file dati/stato (.json, .jsonl, .csv, .db, .log) sono già disponibili nella mappa del progetto.\n"
        "- Se mancano dati solo per un sotto-caso, calcola comunque tutto ciò che è disponibile e segnala in 1 riga ciò che manca.\n"
    )
    if access_level == "full":
        base += (
            "- CALCOLO IN 1-2 STEP: per report con numeri, saldi, guadagni/perdite, medie o filtri temporali (es. ultime 24h) "
            "su file multipli o grandi (.jsonl, .json, .csv, .db), prima ispeziona rapidamente lo schema di 1-2 file campione, "
            "poi esegui UN SOLO comando `python -c` con `run_command` per filtrare, aggregare e stampare i numeri esatti di tutti i file pertinenti.\n"
        )
    base += pc_agent.build_agent_system_addition(
        allow_web_search=allow_web_search, access_level=access_level
    )
    if allow_web_search:
        base += (
            "RICERCA WEB DI DEFAULT: se non sei sicuro di una risposta o ti servono "
            "informazioni attuali (meteo, notizie, prezzi, classifiche, eventi recenti), "
            "usa SUBITO web_search o fetch_url prima di rispondere. Non dire mai di non "
            "avere accesso a internet o alle previsioni: la ricerca web e' disponibile, "
            "cercala di tua iniziativa quando non sai o hai dubbi.\n"
        )
    # Progetti registrati sul PC + mappa automatica dei file dati per i progetti citati.
    try:
        projects = database.list_db_projects()
        if projects:
            ctx_blob = " ".join([
                name,
                purpose,
                " ".join(str(t) for t in (agent.get("tasks") or [])),
                extra_context or "",
            ])
            matched_snapshot = _build_matched_projects_snapshot(ctx_blob, projects)
            if matched_snapshot:
                base += f"\n{matched_snapshot}\n"
            base += "PROGETTI REGISTRATI SUL PC:\n"
            for p in projects[:20]:
                pname = str(p.get("name") or "").strip()
                ppath = str(p.get("path") or "").strip()
                if pname and ppath:
                    base += f"- {pname}: {ppath}\n"
    except Exception:  # noqa: BLE001
        pass
    # Elenco degli altri agenti personali: consente consultazioni incrociate (ask_agent).
    try:
        others = [
            a
            for a in database.list_custom_agents()
            if a.get("id") != agent.get("id") and a.get("enabled")
        ]
        if others:
            base += (
                "ALTRI AGENTI PERSONALI DISPONIBILI (puoi consultarli con lo strumento ask_agent; "
                "le vostre conversazioni vengono registrate e visibili all'utente):\n"
            )
            for a in others[:12]:
                p = str(a.get("purpose") or "").strip()
                base += f"- {a.get('name')}" + (f": {p[:120]}" if p else "") + "\n"
    except Exception:  # noqa: BLE001
        pass
    return base


def _tasks_to_message(agent: Dict[str, Any]) -> str:
    tasks: List[str] = [str(t).strip() for t in (agent.get("tasks") or []) if str(t).strip()]
    if not tasks:
        # Task opzionali: se assenti si lavora sullo scopo dell'agente.
        purpose = str(agent.get("purpose") or "").strip()
        if purpose:
            return f"Il tuo scopo è: {purpose}\nAgisci di conseguenza e concludi con un breve report."
        return "Nessun task e nessuno scopo definiti: presenta una breve descrizione di ciò che sai fare e chiedi quale task assegnare."
    lines = ["Esegui in ordine i seguenti task:"]
    for i, t in enumerate(tasks, 1):
        lines.append(f"{i}. {t}")
    return "\n".join(lines)


def _resolve_custom_agent_target(agent: Dict[str, Any], settings: Dict[str, Any]) -> Dict[str, Any]:
    effective_settings, req_model, _explicit_gguf = personas_mod.apply_agent_runtime_to_settings(
        agent.get("runtime") or agent.get("runtime_config"),
        settings,
        local_only=bool(agent.get("local_only")),
    )
    raw_target = llm_providers.resolve_active_llm_target(
        effective_settings, llama_manager, requested_model=req_model or None
    )
    return llm_providers.enforce_local_only_target(
        raw_target,
        effective_settings,
        llama_manager,
        require_local_only=bool(agent.get("local_only")),
        requested_model=req_model or None,
    )


async def run_custom_agent(agent_id: str, trigger: str = "manual") -> Dict[str, Any]:
    """Esegue (o tenta) un agente personalizzato; registra il run in agent_runs."""
    agent = database.get_custom_agent(agent_id)
    if not agent:
        return {"ok": False, "error": "agente non trovato"}
    if agent_id in _RUNNING:
        return {"ok": False, "error": "agente già in esecuzione"}
    _RUNNING.add(agent_id)
    run_id = database.start_agent_run(agent_id, trigger)
    output = ""
    status = "error"
    try:
        settings = database.get_settings()
        privacy = _resolve_custom_agent_target(agent, settings)
        target = privacy["target"]
        if privacy.get("blocked"):
            output = str(privacy.get("notice") or "Esecuzione bloccata: agente vincolato a esecuzione solo locale.")
            status = "error"
            return {"ok": False, "run_id": run_id, "output": output[:4000]}
        if not target.get("configured") or not target.get("v1_url"):
            output = f"Provider '{target.get('provider', 'local')}' non configurato o modello mancante nelle Impostazioni."
            status = "error"
            return {"ok": False, "run_id": run_id, "output": output[:4000]}
        agent_local_only = bool(agent.get("local_only"))
        allow_web = (not agent_local_only) and (settings.get("web_search") or "off").strip().lower() == "on"
        agent_access = (agent.get("access_level") or "standard").strip().lower()
        if agent_access == "full":
            access_level = "full"
            tool_allowlist = (SAFE_TOOL_ALLOWLIST + ["run_command"]) if trigger == "schedule" else None
        else:
            access_level = "standard" if trigger == "schedule" else agent_access
            tool_allowlist = SAFE_TOOL_ALLOWLIST if trigger == "schedule" else None
        task_msg = _tasks_to_message(agent)
        sys_msg = build_agent_system_prompt(
            agent,
            allow_web_search=allow_web,
            access_level=access_level,
            extra_context=task_msg,
        )
        messages = [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": task_msg},
        ]
        chunks: List[str] = []
        stream_error: Optional[str] = None
        async for ev in pc_agent.stream_agent_chat(
            server_url=target["v1_url"],
            model_id=target["model_id"],
            messages=messages,
            temperature=0.4,
            max_tokens=4096,
            reasoning_effort=None,
            allow_web_search=allow_web,
            access_level=access_level,
            context_window=int(settings.get("context_window") or 51200),
            max_steps=18,
            allow_subagents=False,
            extra_headers=target["headers"],
            skip_approval=True,
            tool_allowlist=tool_allowlist,
            allow_mcp=(tool_allowlist is None) and not agent_local_only,
            agent_id=agent_id,
            local_only=agent_local_only,
        ):
            if ev.get("type") == "content" and ev.get("text"):
                chunks.append(str(ev["text"]))
            elif ev.get("type") == "error":
                stream_error = str(ev.get("error") or ev.get("message") or "Errore stream LLM")
            elif ev.get("type") == "agent_done":
                chunks = [str(ev.get("full_text") or "")]
        if stream_error and not "".join(chunks).strip():
            output = f"Errore esecuzione: {stream_error}"
            status = "error"
        else:
            output = "".join(chunks).strip() or "(nessun output)"
            status = "ok"
    except Exception as exc:  # noqa: BLE001
        output = f"Errore esecuzione: {exc}"
        logger.exception("Errore run agente %s", agent_id)
    finally:
        _RUNNING.discard(agent_id)
        database.finish_agent_run(run_id, status, output)
        # Ora locale coerente con agent_scheduler.is_due(now=datetime.now())
        database.update_custom_agent(agent_id, {"last_run_at": datetime.now().isoformat()})
        try:
            ts_label = datetime.now().strftime("%d/%m %H:%M")
            header = (
                f"**Report automatico** · {ts_label}\n\n"
                if trigger == "schedule"
                else f"**Report manuale** · {ts_label}\n\n"
            )
            database.add_agent_message(agent_id, "assistant", f"{header}{output[:8000]}")
        except Exception:  # noqa: BLE001
            logger.debug("Impossibile scrivere il report in agent_messages per %s", agent_id)
    return {"ok": status == "ok", "run_id": run_id, "output": output[:4000]}


# ---------------------------------------------------------------------------
# Fase 6b: chat personale con l'agente (memoria conversazionale per agente)
# ---------------------------------------------------------------------------

_CHAT_HISTORY_LIMIT = 20  # messaggi di contesto (user+assistant)


async def chat_with_agent(agent_id: str, user_message: str) -> Dict[str, Any]:
    """Scambia un messaggio nella chat personale dell'agente.

    Usa la stessa allowlist read-only delle esecuzioni pianificate: la chat è
    conversazionale e non gestisce approvazioni interattive. La conversazione
    viene persistita in agent_messages e ricarlata a ogni turno.
    """
    agent = database.get_custom_agent(agent_id)
    if not agent:
        return {"ok": False, "error": "agente non trovato"}
    user_message = (user_message or "").strip()
    if not user_message:
        return {"ok": False, "error": "messaggio vuoto"}
    database.add_agent_message(agent_id, "user", user_message)
    history = database.list_agent_messages(agent_id, limit=_CHAT_HISTORY_LIMIT)
    try:
        settings = database.get_settings()
        privacy = _resolve_custom_agent_target(agent, settings)
        target = privacy["target"]
        if privacy.get("blocked"):
            return {"ok": False, "error": str(privacy.get("notice") or "Chat bloccata: agente vincolato a esecuzione solo locale.")}
        if not target.get("configured") or not target.get("v1_url"):
            return {"ok": False, "error": f"Provider '{target.get('provider', 'local')}' non configurato o modello mancante."}
        agent_local_only = bool(agent.get("local_only"))
        allow_web = (not agent_local_only) and (settings.get("web_search") or "off").strip().lower() == "on"
        agent_access = (agent.get("access_level") or "standard").strip().lower()
        access_level = "full" if agent_access == "full" else "standard"
        chat_allowlist = (SAFE_TOOL_ALLOWLIST + ["run_command"]) if access_level == "full" else SAFE_TOOL_ALLOWLIST
        sys_msg = build_agent_system_prompt(
            agent,
            allow_web_search=allow_web,
            access_level=access_level,
            extra_context=user_message,
        )
        # @menzioni ad altri agenti: suggerisci la consultazione incrociata.
        mentioned = parse_mentions(user_message, database.list_custom_agents())
        mentioned = [m for m in mentioned if m.get("id") != agent_id]
        if mentioned:
            names = ", ".join(f"@{m.get('name')}" for m in mentioned[:6])
            sys_msg += (
                f"\nL'utente ha menzionato: {names}. Se ti serve il loro punto di vista o la loro "
                "memoria, usa lo strumento ask_agent per consultarli prima di rispondere."
            )
        messages: List[Dict[str, Any]] = [{"role": "system", "content": sys_msg}]
        for m in history:
            if m.get("role") in ("user", "assistant") and m.get("content"):
                messages.append({"role": m["role"], "content": m["content"]})
        chunks: List[str] = []
        stream_error: Optional[str] = None
        async for ev in pc_agent.stream_agent_chat(
            server_url=target["v1_url"],
            model_id=target["model_id"],
            messages=messages,
            temperature=0.4,
            max_tokens=4096,
            reasoning_effort=None,
            allow_web_search=allow_web,
            access_level=access_level,
            context_window=int(settings.get("context_window") or 51200),
            max_steps=16,
            allow_subagents=False,
            extra_headers=target["headers"],
            skip_approval=True,
            tool_allowlist=chat_allowlist,
            allow_mcp=False,
            agent_id=agent_id,
            local_only=agent_local_only,
        ):
            if ev.get("type") == "content" and ev.get("text"):
                chunks.append(str(ev["text"]))
            elif ev.get("type") == "error":
                stream_error = str(ev.get("error") or ev.get("message") or "Errore stream LLM")
            elif ev.get("type") == "agent_done":
                chunks = [str(ev.get("full_text") or "")]
        if stream_error and not "".join(chunks).strip():
            return {"ok": False, "error": f"Errore chat: {stream_error}"}
        reply = "".join(chunks).strip() or "(nessuna risposta)"
        database.add_agent_message(agent_id, "assistant", reply)
        database.mark_agent_read(agent_id)
        return {"ok": True, "reply": reply[:8000]}
    except Exception as exc:  # noqa: BLE001
        logger.exception("Errore chat agente %s", agent_id)
        return {"ok": False, "error": f"Errore chat: {exc}"}


# ---------------------------------------------------------------------------
# Fase 6c: agenti che si consultano tra loro (strumento ask_agent)
# ---------------------------------------------------------------------------

async def _consult_llm(target: Dict[str, Any], message: str) -> str:
    """Chiamata singola (senza tool) all'LLM con l'identità dell'agente target."""
    settings = database.get_settings()
    privacy = _resolve_custom_agent_target(target, settings)
    if privacy.get("blocked"):
        raise RuntimeError(str(privacy.get("notice") or "Consultazione bloccata: agente solo locale."))
    resolved = privacy["target"]
    if not resolved.get("configured") or not resolved.get("v1_url"):
        raise RuntimeError(f"Provider '{resolved.get('provider', 'local')}' non configurato.")
    target_local_only = bool(target.get("local_only"))
    allow_web = (not target_local_only) and (settings.get("web_search") or "off").strip().lower() == "on"
    sys_msg = build_agent_system_prompt(target, allow_web_search=allow_web, access_level="standard")
    chunks: List[str] = []
    stream_error: Optional[str] = None
    async for ev in pc_agent.stream_agent_chat(
        server_url=resolved["v1_url"],
        model_id=resolved["model_id"],
        messages=[{"role": "system", "content": sys_msg}, {"role": "user", "content": message}],
        temperature=0.3,
        max_tokens=1024,
        reasoning_effort=None,
        allow_web_search=allow_web,
        access_level="standard",
        context_window=int(settings.get("context_window") or 51200),
        max_steps=1,
        allow_subagents=False,
        extra_headers=resolved["headers"],
        skip_approval=True,
        tool_allowlist=[],  # nessuna risposta con tool: solo consultazione
        allow_mcp=False,
        local_only=target_local_only,
    ):
        if ev.get("type") == "content" and ev.get("text"):
            chunks.append(str(ev["text"]))
        elif ev.get("type") == "error":
            stream_error = str(ev.get("error") or ev.get("message") or "Errore stream LLM")
        elif ev.get("type") == "agent_done":
            chunks = [str(ev.get("full_text") or "")]
    if stream_error and not "".join(chunks).strip():
        raise RuntimeError(stream_error)
    return "".join(chunks).strip() or "(nessuna risposta)"


def _resolve_agent_ref(ref: str) -> Optional[Dict[str, Any]]:
    ref = (ref or "").strip()
    if not ref:
        return None
    agent = database.get_custom_agent(ref)
    if agent:
        return agent
    for a in database.list_custom_agents():
        if str(a.get("name") or "").strip().lower() == ref.lower():
            return a
    return None


async def consult_agent(from_agent_id: Optional[str], target: str, message: str) -> str:
    """Un agente consulta un altro agente personale; lo scambio viene registrato.

    Restituisce sempre una stringa (la risposta dell'agente target o un messaggio
    d'errore) perché usata come risultato di strumento.
    """
    target_agent = _resolve_agent_ref(target)
    if not target_agent:
        return f"ERROR: agente '{target}' non trovato (controlla nome o id)."
    target_id = str(target_agent.get("id"))
    if from_agent_id and target_id == str(from_agent_id):
        return "ERROR: un agente non può consultarsi da solo."
    pair = (str(from_agent_id), target_id)
    if pair in _CONSULTING:
        return f"ERROR: la consultazione con '{target_agent.get('name')}' è già in corso, riprova dopo."
    _CONSULTING.add(pair)
    try:
        reply = await _consult_llm(target_agent, message)
        if from_agent_id:
            try:
                database.log_agent_interaction(str(from_agent_id), target_id, message, reply)
            except Exception:  # noqa: BLE001
                logger.exception("Errore registrazione interazione agenti")
        return reply[:3000]
    except Exception as exc:  # noqa: BLE001
        logger.exception("Errore consultazione agente %s -> %s", from_agent_id, target_id)
        return f"ERROR: consultazione fallita: {exc}"
    finally:
        _CONSULTING.discard(pair)