"""Helper puri estratti dal router chat per scomporre parsing SSE, contesto e finalizzazione (OL-18)."""

import json
import re
import time
from typing import Any, Callable, Dict, List, Optional, Tuple


def format_sse(payload: Dict[str, Any]) -> str:
    """Serializza un evento nel formato Server-Sent Events."""
    return f"data: {json.dumps(payload)}\n\n"


def resolve_reasoning_config(
    req_reasoning_effort: Optional[str],
    global_settings: Dict[str, Any],
) -> Tuple[str, str, str]:
    """Risolve (reasoning_effort, llama_reasoning_effort, directive) dando priorità all'override per-chat."""
    raw = (req_reasoning_effort or global_settings.get("reasoning_effort") or "medium").strip().lower()
    if raw not in ("off", "low", "medium", "high"):
        raw = "medium"

    if raw == "off":
        return (
            "off",
            "none",
            "\n[IMPORTANTE: Non effettuare alcun ragionamento preliminare né mostrare il processo di pensiero. "
            "Rispondi direttamente ed esclusivamente con la risposta finale.]",
        )
    if raw == "low":
        return (
            "low",
            "low",
            "\n[RAGIONAMENTO SINTETICO: Mantieni il processo di pensiero estremamente conciso (1 o 2 brevi frasi prima di rispondere).]",
        )
    if raw == "high":
        return (
            "high",
            "xhigh",
            "\n[RAGIONAMENTO PROFONDO: Esegui un processo di pensiero critico ed approfondito prima della risposta finale.]",
        )
    return ("medium", "medium", "")


def parse_upstream_sse_line(line: str) -> Optional[Dict[str, Any]]:
    """Parsa una riga SSE proveniente dal backend LLM (`data: ...`)."""
    if not line or not line.startswith("data: "):
        return None
    raw_data = line[6:].strip()
    if raw_data == "[DONE]":
        return {"kind": "done"}
    try:
        chunk = json.loads(raw_data)
    except Exception:
        return None
    return {"kind": "chunk", "chunk": chunk}


def filter_workspace_history(
    history_to_include: List[Dict[str, Any]],
    *,
    is_web_focus: bool,
    proj_id: Optional[str],
    is_correction_affirmative: bool,
    is_workspace_fn: Callable[[Dict[str, Any]], bool],
) -> List[Dict[str, Any]]:
    """Filtra i turni workspace solo per query web isolate senza progetto collegato."""
    if not (is_web_focus and not proj_id):
        return list(history_to_include)
    if is_correction_affirmative:
        return []

    filtered: List[Dict[str, Any]] = []
    idx = 0
    while idx < len(history_to_include):
        cur = history_to_include[idx]
        nxt = (
            history_to_include[idx + 1]
            if (
                idx + 1 < len(history_to_include)
                and cur.get("role") == "user"
                and history_to_include[idx + 1].get("role") == "assistant"
            )
            else None
        )
        if is_workspace_fn(cur) or (nxt and is_workspace_fn(nxt)):
            idx += 2 if nxt else 1
            continue
        filtered.append(cur)
        if nxt:
            filtered.append(nxt)
            idx += 2
        else:
            idx += 1
    return filtered


def estimate_messages_tokens(messages: List[Dict[str, Any]]) -> int:
    """Stima conservativa dei token di una lista di messaggi (~3.6 char/token)."""
    total_chars = 0
    for m in messages or []:
        total_chars += len(str(m.get("content") or "")) + 24
    return max(1, int(total_chars / 3.6))


def compact_conversation_history(
    history: List[Dict[str, Any]],
    *,
    context_window: int = 32768,
    keep_recent: int = 10,
    threshold_ratio: float = 0.72,
) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """Auto-compattazione della cronologia quando supera ~72% del contesto o >24 messaggi.

    Mantiene intatti gli ultimi `keep_recent` messaggi e sintetizza i turni piu' vecchi
    in un unico messaggio strutturato preservando richieste, file toccati e decisioni chiave.
    """
    if not history or len(history) <= keep_recent:
        return list(history), None

    est_tokens = estimate_messages_tokens(history)
    token_limit = max(2048, int(context_window * threshold_ratio))
    needs_compact = (est_tokens > token_limit) or (len(history) > 24)
    if not needs_compact:
        return list(history), None

    older = history[:-keep_recent]
    recent = history[-keep_recent:]
    summary_lines: List[str] = [
        f"[CONTESTO AUTO-COMPATTATO — {len(older)} messaggi precedenti sintetizzati per mantenere fluida la finestra di contesto]:"
    ]
    files_mentioned: List[str] = []
    for msg in older:
        role = msg.get("role") or "user"
        raw = re.sub(r"\s+", " ", str(msg.get("content") or "")).strip()
        if not raw:
            continue
        # Raccogli percorsi file chiave citati nei turni vecchi
        for fp in re.findall(r"[\w\-/\\]+\.(?:py|ts|tsx|js|jsx|json|md|html|css|sql|yaml|yml)\b", raw):
            if fp not in files_mentioned and len(files_mentioned) < 12:
                files_mentioned.append(fp)
        prefix = "Utente" if role == "user" else "Assistente"
        snippet = raw[:180] + ("…" if len(raw) > 180 else "")
        summary_lines.append(f"- {prefix}: {snippet}")
        if len(summary_lines) >= 18:
            break

    if files_mentioned:
        summary_lines.append(f"- File/moduli discussi: {', '.join(files_mentioned)}")

    compacted_text = "\n".join(summary_lines)[:3200]
    compacted_msg = {
        "role": "system",
        "content": compacted_text,
    }
    compacted = [compacted_msg] + list(recent)
    after_tokens = estimate_messages_tokens(compacted)
    info = {
        "compacted_messages": len(older),
        "kept_recent": len(recent),
        "before_tokens": est_tokens,
        "after_tokens": after_tokens,
        "summary_preview": compacted_text[:280],
    }
    return compacted, info


def serialize_history_messages(filtered_history: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Converte i messaggi DB filtrati nel formato chat OpenAI-compatibile preservando eventuali tool summary."""
    result: List[Dict[str, Any]] = []
    for msg in filtered_history:
        msg_content = str(msg.get("content") or "")
        if msg.get("role") == "assistant" and not msg_content.strip() and msg.get("reasoning_content"):
            r_excerpt = str(msg.get("reasoning_content") or "").strip()[-700:]
            msg_content = f"[Nota dal turno precedente — solo ragionamento interno]:\n{r_excerpt}"
        tev = msg.get("tool_events") or []
        if msg.get("role") == "assistant" and tev:
            touched_items: List[str] = []
            for ev in tev[-8:]:
                if not isinstance(ev, dict):
                    continue
                tname = ev.get("name") or ev.get("tool") or ""
                args = ev.get("arguments") or {}
                target_val = args.get("path") or args.get("target") or args.get("command") or ""
                if tname:
                    touched_items.append(f"{tname}({str(target_val)[:90]})" if target_val else str(tname))
            if touched_items:
                msg_content = f"{msg_content}\n[Tool/file usati nel turno: {', '.join(touched_items)}]"
        result.append({"role": msg["role"], "content": msg_content})
    return result


def finalize_turn_output(
    *,
    collected_content: List[str],
    collected_reasoning: List[str],
    reasoning_effort: str,
    response_telemetry: Optional[Dict[str, Any]],
    stream_start_t: float,
    first_tok_t: Optional[float],
    non_agent_comp_tokens: int,
    non_agent_prompt_tokens: int,
    non_agent_tps: Optional[float],
    trim_fn: Callable[[str], str],
    now_t: Optional[float] = None,
) -> Tuple[str, Optional[str], Dict[str, Any], Optional[str]]:
    """Calcola contenuto finale, reasoning normalizzato, telemetria e eventuale fallback di testo vuoto."""
    full_text = trim_fn("".join(collected_content).strip())
    if reasoning_effort == "off":
        full_text = re.sub(r"<think>.*?</think>", "", full_text, flags=re.DOTALL).strip()
        full_reasoning: Optional[str] = None
    else:
        full_reasoning = "".join(collected_reasoning).strip() if collected_reasoning else None

    fallback_notice_delta: Optional[str] = None
    if not full_text and full_reasoning:
        full_text = (
            "⚠️ Il modello ha completato il ragionamento interno ma non ha generato una risposta visibile. "
            'Apri "Mostra pensiero" qui sopra per leggerlo oppure premi "Rigenera".'
        )
        fallback_notice_delta = full_text

    if response_telemetry is None:
        end_t = now_t if now_t is not None else time.perf_counter()
        dur_s = round(max(0.05, end_t - stream_start_t), 2)
        comp_tokens = non_agent_comp_tokens
        if comp_tokens == 0:
            est_chars = len(full_text) + len(full_reasoning or "")
            comp_tokens = max(1, est_chars // 4) if est_chars else 0
        tps_val = non_agent_tps if non_agent_tps is not None else round(comp_tokens / max(0.1, dur_s), 1)
        resolved_telemetry: Dict[str, Any] = {
            "duration_s": dur_s,
            "ttft_s": first_tok_t,
            "completion_tokens": comp_tokens,
            "prompt_tokens": non_agent_prompt_tokens,
            "tokens_per_sec": tps_val,
        }
    else:
        resolved_telemetry = response_telemetry

    return full_text, full_reasoning, resolved_telemetry, fallback_notice_delta
