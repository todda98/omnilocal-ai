"""
OmniLocal AI - Supervised Agent Loop Engine (Cord.md Protocol)
Implementa il pattern del paper "Stop Wasting Your Tokens" (arXiv:2510.26585) e del protocollo Cord.md:
- Worker locale veloce (es. Qwen4 35B A3B su Strata o GGUF locale) per esecuzione autonoma di tool/file/shell.
- Supervisore selettivo selezionabile dall'utente:
    * "openrouter" (o qualsiasi API OpenAI-compatibile configurata in OmniLocal): interviene solo su blocco/escalation o verifica finale.
    * "inbox" (canale condiviso Cord.md H1.md <-> R1.md): per supervisione da Antigravity, Codex CLI, Pi, Claude Code, Gemini CLI o qualsiasi agente esterno.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, List, Optional, Tuple

import httpx

import llm_providers
import pc_agent

REPO_ROOT = Path(__file__).resolve().parent.parent
AGENT_LOOP_ROOT = REPO_ROOT / "agent-loop"
RUNTIME_ROOT = AGENT_LOOP_ROOT / "runtime"
SHARED_INBOX_DIR = AGENT_LOOP_ROOT / "inbox"

HELP_TAG_RE = re.compile(r"<HELP_REQUEST>(.*?)</HELP_REQUEST>", re.DOTALL | re.IGNORECASE)


def parse_loop_prompt(raw_prompt: str) -> Tuple[Optional[str], str]:
    """Consente override rapidi inline come `/loop --inbox ...` o `/loop --openrouter ...`."""
    text = (raw_prompt or "").strip()
    m = re.match(r"^--(inbox|openrouter|api)\b(?:\s+(.*))?$", text, re.IGNORECASE | re.DOTALL)
    if not m:
        return None, text
    flag = m.group(1).lower()
    mode = "openrouter" if flag in ("openrouter", "api") else "inbox"
    rest = (m.group(2) or "").strip() or "Analizza il workspace corrente, verifica eventuali errori e completa i controlli."
    return mode, rest


def _atomic_write_text(target: Path, content: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, target)


def _extract_help_block(text: str) -> Tuple[Optional[str], str]:
    match = HELP_TAG_RE.search(text or "")
    if not match:
        return None, text
    cleaned = HELP_TAG_RE.sub("", text).strip()
    return match.group(1).strip(), cleaned


def resolve_worker_target(
    settings: Dict[str, Any],
    llama_manager: Any = None,
    worker_pref: Optional[str] = None,
) -> Dict[str, Any]:
    pref = (worker_pref or settings.get("loop_worker_provider") or "auto").strip().lower()
    if pref in ("auto", "strata"):
        strata_cfg = dict(settings)
        strata_cfg["llm_provider"] = "strata"
        st = llm_providers.resolve_active_llm_target(strata_cfg, llama_manager)
        if st.get("configured"):
            return st
        if pref == "strata":
            return st
    if pref == "api":
        api_cfg = dict(settings)
        api_cfg["llm_provider"] = "api"
        return llm_providers.resolve_active_llm_target(api_cfg, llama_manager)
    if llama_manager is not None:
        local_cfg = dict(settings)
        local_cfg["llm_provider"] = "local"
        return llm_providers.resolve_active_llm_target(local_cfg, llama_manager)
    return llm_providers.resolve_active_llm_target(settings, llama_manager)


def resolve_supervisor_target(
    settings: Dict[str, Any],
    override_base_url: Optional[str] = None,
    override_api_key: Optional[str] = None,
    override_model: Optional[str] = None,
) -> Dict[str, Any]:
    sup_cfg = dict(settings)
    sup_cfg["llm_provider"] = "api"
    if override_base_url:
        sup_cfg["api_base_url"] = override_base_url
    if override_api_key:
        sup_cfg["api_key"] = override_api_key
    if override_model:
        sup_cfg["api_model"] = override_model
    return llm_providers.resolve_active_llm_target(sup_cfg, None)


def _write_loop_state_md(
    state_path: Path,
    *,
    goal: str,
    supervisor_mode: str,
    worker_label: str,
    supervisor_label: str,
    inbox_dir: Path,
    worker_rounds: int,
    supervisor_calls: int,
    corrections_on_blocker: int,
    max_corrections: int,
    current_blocker: str,
    verified_progress: List[str],
    pending_help_id: Optional[str],
    status_label: str,
) -> None:
    lines = [
        "# LOOP_STATE (Cord.md Compact State)",
        "",
        f"- **Updated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- **Status:** {status_label}",
        f"- **Goal:** {goal}",
        f"- **Worker:** `{worker_label}`",
        f"- **Supervisor ({supervisor_mode}):** `{supervisor_label}`",
        f"- **Shared Inbox:** `{inbox_dir}`",
        f"- **Stats:** worker_rounds={worker_rounds} | supervisor_calls={supervisor_calls} | corrections={corrections_on_blocker}/{max_corrections}",
        f"- **Pending Request:** {pending_help_id or 'none'}",
        f"- **Current Blocker:** {current_blocker or 'none'}",
        "",
        "## Verified Progress",
    ]
    if verified_progress:
        lines.extend(f"- {item}" for item in verified_progress[-12:])
    else:
        lines.append("- Avvio loop...")
    _atomic_write_text(state_path, "\n".join(lines) + "\n")


async def _call_supervisor_llm(
    sup_target: Dict[str, Any],
    prompt_user: str,
    *,
    temperature: float = 0.2,
    max_tokens: int = 1200,
) -> str:
    system_prompt = (
        "Sei il Supervisore AI di un agent loop basato sul protocollo Cord.md.\n"
        "Regole ferree:\n"
        "1. Rispetta il budget token: sii conciso, chirurgico, basato solo su evidenze reali.\n"
        "2. Formato correzione obbligatorio: **observed problem -> next action -> verification**.\n"
        "3. Non risolvere tu l'intero task passo-passo: dai al worker (Qwen4 locale) solo la prossima mossa mirata o sblocca la decisione difficile.\n"
        "4. Se stai verificando il completamento finale e le prove/tool confermano che i criteri sono soddisfatti, inizia la risposta con `VERIFIED_DONE`."
    )
    v1_url = sup_target["v1_url"].rstrip("/")
    payload = {
        "model": sup_target["model_id"],
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt_user},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    async with httpx.AsyncClient(timeout=90.0) as client:
        resp = await client.post(f"{v1_url}/chat/completions", json=payload, headers=sup_target["headers"])
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:400]}")
        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            return ""
        msg = choices[0].get("message") or {}
        return str(msg.get("content") or "").strip()


def _write_inbox_pair(inbox_dir: Path, filename: str, content: str) -> Path:
    primary = inbox_dir / filename
    _atomic_write_text(primary, content)
    if SHARED_INBOX_DIR.resolve() != inbox_dir.resolve():
        _atomic_write_text(SHARED_INBOX_DIR / filename, content)
    return primary


async def _wait_for_external_reply(
    inbox_dir: Path,
    help_id: str,
    timeout_s: int = 180,
    min_mtime: float = 0.0,
) -> Optional[str]:
    dirs = [inbox_dir]
    if SHARED_INBOX_DIR.resolve() != inbox_dir.resolve():
        dirs.append(SHARED_INBOX_DIR)
    candidates: List[Path] = []
    for d in dirs:
        candidates.extend([
            d / f"R{help_id[1:]}.md",
            d / f"REPLY_{help_id}.md",
            d / f"{help_id}_REPLY.md",
        ])
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        for cand in candidates:
            if cand.exists() and cand.is_file():
                try:
                    st = cand.stat()
                    if min_mtime > 0 and st.st_mtime < (min_mtime - 0.1):
                        continue
                    txt = cand.read_text(encoding="utf-8", errors="ignore").strip()
                    if txt:
                        # Sincronizza anche nella inbox locale del loop se arrivata su SHARED_INBOX_DIR
                        local_target = inbox_dir / f"R{help_id[1:]}.md"
                        if cand.resolve() != local_target.resolve() and not local_target.exists():
                            _atomic_write_text(local_target, txt)
                        return txt
                except OSError:
                    pass
        await asyncio.sleep(2.0)
    return None


async def run_supervised_loop(
    *,
    goal: str,
    settings: Dict[str, Any],
    llama_manager: Any = None,
    supervisor_mode: Optional[str] = None,
    worker_pref: Optional[str] = None,
    max_rounds: int = 5,
    max_corrections: Optional[int] = None,
    access_level: str = "full",
    allow_web_search: bool = False,
    context_window: int = 51200,
    temperature: float = 0.4,
    max_tokens: int = 4096,
    reasoning_effort: Optional[str] = None,
    inbox_wait_timeout_s: int = 150,
    run_id: Optional[str] = None,
    custom_inbox_dir: Optional[Path] = None,
    local_only: bool = False,
) -> AsyncGenerator[Dict[str, Any], None]:
    """
    Esegue un loop supervisionato Worker (locale/Strata) <-> Supervisore (OpenRouter API oppure Cord.md Inbox).
    Emette eventi SSE compatibili con pc_agent.stream_agent_chat.
    """
    t0 = time.perf_counter()
    sup_mode = (supervisor_mode or settings.get("loop_supervisor_mode") or "openrouter").strip().lower()
    if sup_mode not in ("openrouter", "inbox"):
        sup_mode = "openrouter"
    if local_only:
        # Privacy Lock: niente supervisore API esterno, solo canale locale Cord.md
        sup_mode = "inbox"
        allow_web_search = False

    try:
        max_corr = int(max_corrections if max_corrections is not None else (settings.get("loop_max_corrections") or 2))
    except (TypeError, ValueError):
        max_corr = 2
    max_corr = max(1, min(max_corr, 5))

    worker_target = resolve_worker_target(
        settings,
        llama_manager,
        worker_pref="local" if local_only else worker_pref,
    )
    if not worker_target.get("configured"):
        err = (
            f"Worker locale non pronto ({worker_target.get('label')}). "
            "Avvia Strata (Qwen4) oppure carica un modello GGUF locale."
        )
        yield {"type": "content", "text": f"⚠️ {err}"}
        yield {"type": "agent_done", "full_text": f"⚠️ {err}", "full_reasoning": "", "tool_events": [], "telemetry": None}
        return

    sup_target = resolve_supervisor_target(settings)
    if sup_mode == "openrouter" and not sup_target.get("configured"):
        # Fallback pulito verso inbox Cord.md se OpenRouter non ha ancora modello/chiave configurati
        sup_mode = "inbox"
        sup_fallback_note = (
            "ℹ️ API esterna (OpenRouter) non ancora configurata nelle Impostazioni → "
            "passo automaticamente alla modalità **Cord.md Inbox** (compatibile con Antigravity / Codex / CLI).\n\n"
        )
    else:
        sup_fallback_note = ""

    loop_id = run_id or datetime.now().strftime("loop_%Y%m%d_%H%M%S")
    loop_dir = RUNTIME_ROOT / loop_id
    inbox_dir = custom_inbox_dir or (loop_dir / "PI_HELP")
    inbox_dir.mkdir(parents=True, exist_ok=True)
    if SHARED_INBOX_DIR.exists() and SHARED_INBOX_DIR.resolve() != inbox_dir.resolve():
        for oldf in SHARED_INBOX_DIR.iterdir():
            if oldf.is_file() and re.match(r"^([HR]\d+|REPLY_H\d+|H\d+_REPLY)\.md$", oldf.name, re.IGNORECASE):
                try:
                    oldf.unlink()
                except OSError:
                    pass
    state_path = loop_dir / "LOOP_STATE.md"

    worker_label = str(worker_target.get("label") or worker_target.get("model_id") or "Worker")
    sup_label = (
        str(sup_target.get("label") or sup_target.get("model_id") or "OpenRouter")
        if sup_mode == "openrouter"
        else f"Cord.md Inbox ({inbox_dir})"
    )

    verified_progress: List[str] = []
    all_tool_events: List[Dict[str, Any]] = []
    transcript_parts: List[str] = []
    reasoning_parts: List[str] = []
    total_worker_tokens = 0
    worker_tps_samples: List[float] = []
    supervisor_calls = 0
    help_counter = 0
    corrections_on_blocker = 0
    last_blocker_sig = ""

    def emit(txt: str) -> Dict[str, Any]:
        transcript_parts.append(txt)
        return {"type": "content", "text": txt}

    if sup_fallback_note:
        yield emit(sup_fallback_note)

    banner = (
        f"### Loop Supervisionato avviato (`{sup_mode.upper()}`)\n"
        f"- **Worker:** `{worker_label}`\n"
        f"- **Supervisore:** `{sup_label}`\n"
        f"- **Stato compatto:** `{state_path}`\n"
        f"- **Canale Help (`Cord.md`):** `{inbox_dir}`\n\n"
    )
    yield emit(banner)

    _write_loop_state_md(
        state_path,
        goal=goal,
        supervisor_mode=sup_mode,
        worker_label=worker_label,
        supervisor_label=sup_label,
        inbox_dir=inbox_dir,
        worker_rounds=0,
        supervisor_calls=0,
        corrections_on_blocker=0,
        max_corrections=max_corr,
        current_blocker="",
        verified_progress=[],
        pending_help_id=None,
        status_label="RUNNING",
    )

    worker_system = (
        "Sei il WORKER operativo locale in un Agent Loop supervisionato (protocollo Cord.md).\n"
        f"Directory di lavoro principale: `{REPO_ROOT}`\n"
        "Regole obbligatorie:\n"
        "1. Lavora in autonomia usando i tool reali (`list_dir`, `read_file`, `grep_search`, `write_file`, `edit_file`, `run_command`).\n"
        "2. NON ripetere un comando/approccio già fallito senza nuove evidenze.\n"
        "3. Se sei bloccato, se un errore si ripete o serve una decisione critica dal Supervisore, fermati subito ed emetti esattamente:\n"
        "<HELP_REQUEST>\n"
        "Current step: <cosa stavi facendo>\n"
        "Specific question: <domanda precisa>\n"
        "Tried / relevant evidence: <comandi/errori reali visti>\n"
        "Blocked: yes\n"
        "</HELP_REQUEST>\n"
        "4. Quando il task è completo e VERIFICATO con test/build/comandi reali, scrivi un riepilogo conciso basato solo sulle evidenze osservate."
    ) + pc_agent.build_agent_system_addition(
        allow_web_search=allow_web_search,
        access_level=access_level,
        web_focus=False,
    )

    worker_messages: List[Dict[str, Any]] = [
        {"role": "system", "content": worker_system},
        {
            "role": "user",
            "content": (
                f"Obiettivo assegnato:\n{goal}\n\n"
                "Procedi subito con i tool necessari. Ricorda: usa <HELP_REQUEST>...</HELP_REQUEST> solo se ti blocchi o ti serve il Supervisore."
            ),
        },
    ]

    for round_idx in range(1, max_rounds + 1):
        yield {"type": "status", "message": f"Worker ({worker_label}) · Round {round_idx}/{max_rounds}..."}
        yield emit(f"#### ▶ Worker Round {round_idx} (`{worker_label}`)\n")

        round_text = ""
        round_tools: List[Dict[str, Any]] = []
        round_errors = 0
        hit_max_steps = False
        stopped_on_error = False
        error_halt_reason = ""
        raw_stream_chunks: List[str] = []

        async for ev in pc_agent.stream_agent_chat(
            server_url=worker_target["v1_url"],
            model_id=worker_target["model_id"],
            messages=worker_messages,
            temperature=temperature,
            max_tokens=max(max_tokens, 8192),
            reasoning_effort=reasoning_effort if worker_target.get("is_local_llama") else None,
            allow_web_search=allow_web_search,
            access_level=access_level,
            context_window=context_window,
            max_steps=60,
            stop_on_consecutive_errors=2,
            allow_subagents=False,
            extra_headers=worker_target["headers"],
            local_only=local_only,
        ):
            et = ev.get("type")
            if et == "reasoning" and ev.get("text"):
                reasoning_parts.append(ev["text"])
                yield ev
            elif et == "content" and ev.get("text"):
                raw_stream_chunks.append(ev["text"])
                # Non streammare tag raw <HELP_REQUEST> se parziali; li puliamo a fine round o subito se sicuri
                if "<HELP_REQUEST" not in "".join(raw_stream_chunks):
                    transcript_parts.append(ev["text"])
                    yield ev
            elif et in ("tool_call", "tool_result", "tool_progress", "plan_steps"):
                if et == "tool_result" and ev.get("ok") is False:
                    round_errors += 1
                yield ev
            elif et == "agent_done":
                round_text = ev.get("full_text") or "".join(raw_stream_chunks)
                round_tools = ev.get("tool_events") or []
                hit_max_steps = bool(ev.get("hit_max_steps"))
                stopped_on_error = bool(ev.get("stopped_on_error"))
                error_halt_reason = str(ev.get("error_halt_reason") or "")
                all_tool_events.extend(round_tools)
                tel = ev.get("telemetry") or {}
                total_worker_tokens += int(tel.get("completion_tokens") or 0)
                if tel.get("tokens_per_sec"):
                    worker_tps_samples.append(float(tel["tokens_per_sec"]))

        help_body, cleaned_worker_text = _extract_help_block(round_text)
        if "<HELP_REQUEST" in "".join(raw_stream_chunks) and cleaned_worker_text:
            yield emit(cleaned_worker_text + "\n")
        else:
            transcript_parts.append("\n")
            yield {"type": "content", "text": "\n"}

        if round_tools:
            ok_names = [f"`{t['name']}`" for t in round_tools if t.get("ok") is not False]
            fail_names = [f"`{t['name']}` (ERR)" for t in round_tools if t.get("ok") is False]
            verified_progress.append(f"Round {round_idx}: " + ", ".join((ok_names + fail_names)[:6]))

        is_final_review = (not help_body and not stopped_on_error and round_errors < 2 and not hit_max_steps)
        needs_help = bool(help_body) or stopped_on_error or round_errors >= 2 or hit_max_steps or (sup_mode == "inbox" and round_idx == 1)
        if needs_help:
            help_counter += 1
            help_id = f"H{help_counter}"
            if help_body:
                reason = help_body
            elif stopped_on_error:
                reason = error_halt_reason or f"Worker fermato su errori consecutivi (Round {round_idx})."
            elif hit_max_steps:
                reason = f"Worker ha raggiunto il limite di sicurezza (60 step, Round {round_idx})."
            elif round_errors >= 2:
                reason = f"Rilevati {round_errors} errori tool nel Round {round_idx}."
            else:
                reason = "Verifica finale Cord.md (Sez. 5): controlla output/script reali prima di chiudere. Rispondi VERIFIED_DONE se ok oppure indica correzione."

            sig = reason[:120].lower()
            if sig == last_blocker_sig:
                corrections_on_blocker += 1
            else:
                corrections_on_blocker = 1
                last_blocker_sig = sig

            tools_summary = "\n".join(
                f"- {t.get('name')} (ok={t.get('ok')}): {str(t.get('result_preview', ''))[:260]}"
                for t in round_tools[-6:]
            ) or "(nessun tool eseguito)"
            help_file_content = (
                f"HELP {help_id}\n"
                f"Kind: {'REVIEW_VERIFY' if is_final_review else 'BLOCKER_HELP'}\n"
                f"Current step: Round {round_idx} ({worker_label})\n"
                f"Specific question: {reason}\n"
                f"Tried / relevant evidence:\n{pc_agent._truncate(cleaned_worker_text or reason, 1100)}\n\n"
                f"Recent tool evidence:\n{tools_summary}\n"
                f"Blocked: {'no (verifica finale)' if is_final_review else 'yes'}\n"
            )
            help_path = _write_inbox_pair(inbox_dir, f"{help_id}.md", help_file_content)

            if corrections_on_blocker > max_corr:
                _write_loop_state_md(
                    state_path,
                    goal=goal,
                    supervisor_mode=sup_mode,
                    worker_label=worker_label,
                    supervisor_label=sup_label,
                    inbox_dir=inbox_dir,
                    worker_rounds=round_idx,
                    supervisor_calls=supervisor_calls,
                    corrections_on_blocker=corrections_on_blocker,
                    max_corrections=max_corr,
                    current_blocker=reason[:220],
                    verified_progress=verified_progress,
                    pending_help_id=help_id,
                    status_label="BLOCKED_MAX_CORRECTIONS",
                )
                yield emit(
                    f"\n🛑 **Limite `Cord.md` raggiunto (`{max_corr}` correzioni sullo stesso blocker, `{help_id}`)**.\n"
                    f"Richiesta salvata in `{help_path}`. Intervento manuale richiesto o cambio strategia.\n"
                )
                break

            _write_loop_state_md(
                state_path,
                goal=goal,
                supervisor_mode=sup_mode,
                worker_label=worker_label,
                supervisor_label=sup_label,
                inbox_dir=inbox_dir,
                worker_rounds=round_idx,
                supervisor_calls=supervisor_calls,
                corrections_on_blocker=corrections_on_blocker,
                max_corrections=max_corr,
                current_blocker=reason[:220],
                verified_progress=verified_progress,
                pending_help_id=help_id,
                status_label=f"WAITING_SUPERVISOR_{help_id}",
            )

            reply_text: Optional[str] = None
            if sup_mode == "openrouter":
                yield {"type": "status", "message": f"Supervisore OpenRouter ({sup_target['model_id']}) analizza {help_id}..."}
                supervisor_calls += 1
                sup_prompt = (
                    f"GOAL: {goal}\n"
                    f"STATE_FILE:\n{state_path.read_text(encoding='utf-8')}\n\n"
                    f"WORKER_HELP ({help_id}):\n{help_file_content}\n"
                    f"ULTIMO TOOL OUTPUT:\n"
                    + "\n".join(f"- {t['name']} ok={t['ok']}: {str(t.get('result_preview',''))[:400]}" for t in round_tools[-4:])
                )
                try:
                    raw_reply = await _call_supervisor_llm(sup_target, sup_prompt)
                    reply_text = f"REPLY {help_id}\n{raw_reply}"
                    _write_inbox_pair(inbox_dir, f"R{help_id[1:]}.md", reply_text)
                    yield emit(f"\n> **Supervisore OpenRouter (`{sup_target['model_id']}` · `{help_id}`):**\n> " + raw_reply.replace("\n", "\n> ") + "\n\n")
                except Exception as sup_err:
                    yield emit(f"\n⚠️ Errore chiamata Supervisore API: {sup_err}\n")
                    break
            else:
                yield {"type": "status", "message": f"In attesa di REPLY {help_id} su Cord.md Inbox ({inbox_dir.name})..."}
                yield emit(
                    f"\n⏸️ **Canale `Cord.md` aperto (`{help_id}`):**\n"
                    f"- Leggi richiesta: `{help_path}`\n"
                    f"- Scrivi risposta (`REPLY {help_id}...`) in: `{inbox_dir / ('R' + help_id[1:] + '.md')}` o dal pannello **Cord.md Loop** in chat (attesa fino a {inbox_wait_timeout_s}s)\n"
                )
                help_mtime = help_path.stat().st_mtime if help_path.exists() else time.time()
                reply_text = await _wait_for_external_reply(inbox_dir, help_id, timeout_s=inbox_wait_timeout_s, min_mtime=help_mtime)
                if not reply_text:
                    yield emit(f"\n⌛ Nessuna risposta esterna ricevuta entro {inbox_wait_timeout_s}s per `{help_id}`. Loop in pausa su `{state_path}`.\n")
                    break
                supervisor_calls += 1
                yield emit(f"\n> **Supervisore Esterno (`{help_id}` ricevuto):**\n> " + reply_text.replace("\n", "\n> ") + "\n\n")
                if is_final_review and "VERIFIED_DONE" in reply_text.upper():
                    verified_progress.append(f"Verifica finale Cord.md ({help_id}): VERIFIED_DONE")
                    break

            worker_messages.append({"role": "assistant", "content": cleaned_worker_text or reason})
            worker_messages.append({
                "role": "user",
                "content": f"{reply_text}\nApplica la correzione, verifica con un tool reale e continua.",
            })
            _write_loop_state_md(
                state_path,
                goal=goal,
                supervisor_mode=sup_mode,
                worker_label=worker_label,
                supervisor_label=sup_label,
                inbox_dir=inbox_dir,
                worker_rounds=round_idx,
                supervisor_calls=supervisor_calls,
                corrections_on_blocker=corrections_on_blocker,
                max_corrections=max_corr,
                current_blocker="",
                verified_progress=verified_progress,
                pending_help_id=None,
                status_label="RUNNING",
            )
            continue

        # Worker ha completato senza HELP_REQUEST -> Section 5 ("Finish on evidence")
        if sup_mode == "openrouter":
            yield {"type": "status", "message": f"Supervisore OpenRouter ({sup_target['model_id']}) verifica le prove finali..."}
            supervisor_calls += 1
            verify_prompt = (
                f"GOAL: {goal}\n"
                f"WORKER_CLAIMED_SUMMARY:\n{pc_agent._truncate(cleaned_worker_text, 2200)}\n\n"
                "TOOL_EVIDENCE:\n"
                + ("\n".join(f"- {t['name']} (ok={t.get('ok')}): {str(t.get('result_preview',''))[:350]}" for t in all_tool_events[-8:]) or "(nessun tool eseguito)")
                + "\n\nApplica Cord.md Sezione 5 ('Finish on evidence'): se i criteri sono verificati rispondi `VERIFIED_DONE` + 2 righe di esito; altrimenti dai 1 correzione mirata `observed problem -> next action -> verification`."
            )
            try:
                verdict = await _call_supervisor_llm(sup_target, verify_prompt, max_tokens=700)
                if "VERIFIED_DONE" in verdict.upper() or round_idx == max_rounds:
                    verified_progress.append(f"Verifica finale Supervisore ({sup_target['model_id']}): OK")
                    yield emit(f"\n> **Verifica Supervisore OpenRouter (`{sup_target['model_id']}`):**\n> " + verdict.replace("\n", "\n> ") + "\n")
                    break
                else:
                    yield emit(f"\n> **Review Supervisore OpenRouter (`{sup_target['model_id']}`):**\n> " + verdict.replace("\n", "\n> ") + "\n\n")
                    worker_messages.append({"role": "assistant", "content": cleaned_worker_text})
                    worker_messages.append({"role": "user", "content": f"Verifica supervisore non superata:\n{verdict}\nEsegui questo passo di verifica reale e riporta l'output."})
                    continue
            except Exception as ver_err:
                yield emit(f"\n⚠️ Verifica finale Supervisore saltata ({ver_err}).\n")
                break
        else:
            # Modalita inbox: registra fine lavoro e lascia evidenze pronte per Antigravity / Codex
            verified_progress.append(f"Worker terminato al round {round_idx} (pronto per eventuale review su {state_path})")
            break

    _write_loop_state_md(
        state_path,
        goal=goal,
        supervisor_mode=sup_mode,
        worker_label=worker_label,
        supervisor_label=sup_label,
        inbox_dir=inbox_dir,
        worker_rounds=round_idx if "round_idx" in locals() else 0,
        supervisor_calls=supervisor_calls,
        corrections_on_blocker=corrections_on_blocker,
        max_corrections=max_corr,
        current_blocker="" if not last_blocker_sig else last_blocker_sig,
        verified_progress=verified_progress,
        pending_help_id=None,
        status_label="FINISHED",
    )

    elapsed = round(max(0.05, time.perf_counter() - t0), 2)
    avg_tps = round(sum(worker_tps_samples) / len(worker_tps_samples), 1) if worker_tps_samples else round(total_worker_tokens / max(0.2, elapsed), 1)
    summary_footer = f"\n---\n📊 **Loop completato** in `{elapsed}s` · Chiamate Supervisore: `{supervisor_calls}` · Token worker: `{total_worker_tokens}` · Stato salvato in `{state_path}`\n"
    yield emit(summary_footer)

    yield {
        "type": "agent_done",
        "full_text": "".join(transcript_parts).strip(),
        "full_reasoning": "".join(reasoning_parts).strip(),
        "tool_events": all_tool_events,
        "telemetry": {
            "duration_s": elapsed,
            "ttft_s": None,
            "completion_tokens": total_worker_tokens,
            "prompt_tokens": 0,
            "tokens_per_sec": avg_tps,
        },
    }


def _parse_loop_state_fields(state_md: str) -> Dict[str, Any]:
    fields: Dict[str, Any] = {}
    for line in (state_md or "").splitlines():
        m = re.match(r"^- \*\*(.+?):\*\*\s*(.*)$", line.strip())
        if not m:
            continue
        k = m.group(1).strip().lower()
        v = m.group(2).strip().strip("`")
        if k == "updated":
            fields["updated"] = v
        elif k == "status":
            fields["status"] = v
        elif k == "goal":
            fields["goal"] = v
        elif k == "worker":
            fields["worker"] = v
        elif k.startswith("supervisor"):
            fields["supervisor"] = v
            sm = re.search(r"\(([^)]+)\)", k)
            if sm:
                fields["supervisor_mode"] = sm.group(1)
        elif k == "shared inbox":
            fields["inbox_dir"] = v
        elif k == "stats":
            fields["stats_raw"] = v
            rm = re.search(r"worker_rounds=(\d+)", v)
            cm = re.search(r"supervisor_calls=(\d+)", v)
            km = re.search(r"corrections=(\d+/\d+)", v)
            if rm:
                fields["worker_rounds"] = int(rm.group(1))
            if cm:
                fields["supervisor_calls"] = int(cm.group(1))
            if km:
                fields["corrections"] = km.group(1)
        elif k == "pending request":
            fields["pending_help_id"] = None if v.lower() == "none" else v
        elif k == "current blocker":
            fields["current_blocker"] = "" if v.lower() == "none" else v
    return fields


def get_latest_loop_snapshot(loop_id: Optional[str] = None) -> Dict[str, Any]:
    if not RUNTIME_ROOT.exists():
        return {"has_loop": False}
    dirs = [d for d in RUNTIME_ROOT.iterdir() if d.is_dir() and (d / "LOOP_STATE.md").exists()]
    if not dirs:
        return {"has_loop": False}
    target_dir: Optional[Path] = None
    if loop_id:
        cand = RUNTIME_ROOT / loop_id
        if cand.exists() and (cand / "LOOP_STATE.md").exists():
            target_dir = cand
    if target_dir is None:
        dirs.sort(key=lambda d: (d / "LOOP_STATE.md").stat().st_mtime, reverse=True)
        target_dir = dirs[0]

    state_path = target_dir / "LOOP_STATE.md"
    state_md = state_path.read_text(encoding="utf-8", errors="ignore")
    meta = _parse_loop_state_fields(state_md)
    raw_inbox = meta.get("inbox_dir")
    inbox_dir = Path(raw_inbox) if raw_inbox else (target_dir / "PI_HELP")
    if not inbox_dir.is_absolute():
        cand_repo = (REPO_ROOT / inbox_dir)
        inbox_dir = cand_repo if cand_repo.exists() else (target_dir / "PI_HELP")
    if not inbox_dir.exists() and (target_dir / "PI_HELP").exists():
        inbox_dir = target_dir / "PI_HELP"

    messages: List[Dict[str, Any]] = []
    if inbox_dir.exists() and inbox_dir.is_dir():
        pair_files: List[Tuple[int, int, Path]] = []
        for f in inbox_dir.iterdir():
            if not f.is_file() or f.suffix.lower() != ".md":
                continue
            m = re.match(r"^([HR])(\d+)\.md$", f.name, re.IGNORECASE)
            if m:
                kind_order = 0 if m.group(1).upper() == "H" else 1
                pair_files.append((int(m.group(2)), kind_order, f))
        pair_files.sort(key=lambda item: (item[0], item[1]))
        for num, _, f in pair_files:
            role = "worker_help" if f.name.upper().startswith("H") else "supervisor_reply"
            messages.append({
                "id": f.stem.upper(),
                "pair_index": num,
                "role": role,
                "filename": f.name,
                "path": str(f),
                "content": f.read_text(encoding="utf-8", errors="ignore").strip(),
                "updated_ts": round(f.stat().st_mtime, 2),
            })

    return {
        "has_loop": True,
        "loop_id": target_dir.name,
        "state_path": str(state_path),
        "inbox_dir": str(inbox_dir),
        "updated_ts": round(state_path.stat().st_mtime, 2),
        **meta,
        "messages": messages,
    }


def submit_loop_reply(help_id: str, reply_text: str, loop_id: Optional[str] = None) -> Dict[str, Any]:
    snap = get_latest_loop_snapshot(loop_id=loop_id)
    if not snap.get("has_loop"):
        raise FileNotFoundError("Nessun loop attivo trovato")
    hid = (help_id or snap.get("pending_help_id") or "H1").strip().upper()
    if not re.match(r"^H\d+$", hid):
        raise ValueError(f"help_id non valido: {hid}")
    body = (reply_text or "").strip()
    if not body:
        raise ValueError("Testo della risposta vuoto")
    if not body.upper().startswith(f"REPLY {hid}"):
        body = f"REPLY {hid}\n{body}"
    inbox_dir = Path(snap["inbox_dir"])
    written = _write_inbox_pair(inbox_dir, f"R{hid[1:]}.md", body + "\n")
    return {
        "success": True,
        "loop_id": snap["loop_id"],
        "help_id": hid,
        "reply_file": str(written),
    }
