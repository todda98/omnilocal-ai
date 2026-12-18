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
from datetime import datetime
from typing import Any, Dict, List, Optional, Set

import database
import llm_providers
import pc_agent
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


def build_agent_system_prompt(agent: Dict[str, Any], allow_web_search: bool, access_level: str) -> str:
    name = (agent.get("name") or "Agente").strip() or "Agente"
    purpose = (agent.get("purpose") or "").strip()
    base = (
        f"Sei '{name}', un agente personale di OmniLocal AI con piena operatività sui propri compiti.\n"
    )
    if purpose:
        base += f"SCOPO (descrizione permanente): {purpose}\n"
    base += (
        "Esegui i task dell'utente in autonomia, usando gli strumenti necessari, e concludi "
        "sempre con un report breve e concreto di ciò che hai fatto e dei risultati osservati."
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
        target = llm_providers.resolve_active_llm_target(settings, llama_manager)
        allow_web = (settings.get("web_search") or "off").strip().lower() == "on"
        access_level = "standard" if trigger == "schedule" else (agent.get("access_level") or "standard")
        tool_allowlist = SAFE_TOOL_ALLOWLIST if trigger == "schedule" else None
        sys_msg = build_agent_system_prompt(agent, allow_web_search=allow_web, access_level=access_level)
        messages = [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": _tasks_to_message(agent)},
        ]
        chunks: List[str] = []
        async for ev in pc_agent.stream_agent_chat(
            server_url=target["v1_url"],
            model_id=target["model_id"],
            messages=messages,
            temperature=0.4,
            max_tokens=2048,
            reasoning_effort=None,
            allow_web_search=allow_web,
            access_level=access_level,
            context_window=int(settings.get("context_window") or 51200),
            max_steps=10,
            allow_subagents=False,
            extra_headers=target["headers"],
            skip_approval=True,
            tool_allowlist=tool_allowlist,
            agent_id=agent_id,
        ):
            if ev.get("type") == "content" and ev.get("text"):
                chunks.append(str(ev["text"]))
            elif ev.get("type") == "agent_done":
                chunks = [str(ev.get("full_text") or "")]
        output = "".join(chunks).strip() or "(nessun output)"
        status = "ok"
    except Exception as exc:  # noqa: BLE001
        output = f"Errore esecuzione: {exc}"
        logger.exception("Errore run agente %s", agent_id)
    finally:
        _RUNNING.discard(agent_id)
        database.finish_agent_run(run_id, status, output)
        database.update_custom_agent(agent_id, {"last_run_at": datetime.utcnow().isoformat()})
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
        target = llm_providers.resolve_active_llm_target(settings, llama_manager)
        allow_web = (settings.get("web_search") or "off").strip().lower() == "on"
        access_level = "standard"
        sys_msg = build_agent_system_prompt(agent, allow_web_search=allow_web, access_level=access_level)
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
        for m in history[:-1]:  # l'ultimo è il messaggio appena salvato
            if m.get("role") in ("user", "assistant") and m.get("content"):
                messages.append({"role": m["role"], "content": m["content"]})
        chunks: List[str] = []
        async for ev in pc_agent.stream_agent_chat(
            server_url=target["v1_url"],
            model_id=target["model_id"],
            messages=messages,
            temperature=0.4,
            max_tokens=2048,
            reasoning_effort=None,
            allow_web_search=allow_web,
            access_level=access_level,
            context_window=int(settings.get("context_window") or 51200),
            max_steps=8,
            allow_subagents=False,
            extra_headers=target["headers"],
            skip_approval=True,
            tool_allowlist=SAFE_TOOL_ALLOWLIST,
            agent_id=agent_id,
        ):
            if ev.get("type") == "content" and ev.get("text"):
                chunks.append(str(ev["text"]))
            elif ev.get("type") == "agent_done":
                chunks = [str(ev.get("full_text") or "")]
        reply = "".join(chunks).strip() or "(nessuna risposta)"
        database.add_agent_message(agent_id, "assistant", reply)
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
    resolved = llm_providers.resolve_active_llm_target(settings, llama_manager)
    allow_web = (settings.get("web_search") or "off").strip().lower() == "on"
    sys_msg = build_agent_system_prompt(target, allow_web_search=allow_web, access_level="standard")
    chunks: List[str] = []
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
    ):
        if ev.get("type") == "content" and ev.get("text"):
            chunks.append(str(ev["text"]))
        elif ev.get("type") == "agent_done":
            chunks = [str(ev.get("full_text") or "")]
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