"""Consulente AI via API per l'agente computer-use.

Quando l'agente locale rileva un loop o non riesce a sbloccarsi, chiede a un
modello API esterno (OpenRouter/OpenAI/custom, configurato in Impostazioni) una
diagnosi e un piano d'azione alternativo. Il consulente NON esegue azioni:
restituisce solo consigli che l'agente locale mette in pratica.

La chiave API non viene mai stampata nei log; l'utilizzo token viene registrato
nella Dashboard (tabella llm_usage).
"""
from __future__ import annotations

import json
import re
import time
from typing import Any, Dict, List

import httpx

ADVISOR_AGENT_ID = "computer-advisor"
ADVISOR_MODEL_LABEL = "computer-advisor"


def _is_truthy(val: Any, default: bool = True) -> bool:
    raw = str(val if val is not None else "").strip().lower()
    if not raw:
        return default
    return raw not in ("off", "0", "false", "no", "disabled")


def _normalize_base_url(raw: str) -> str:
    url = (raw or "").strip().rstrip("/")
    if not url:
        return ""
    if url.endswith("/chat/completions"):
        return url
    if not url.endswith("/v1"):
        url += "/v1"
    return url + "/chat/completions"


def _build_headers(api_key: str, base_url: str) -> Dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    if "openrouter.ai" in base_url.lower():
        headers["HTTP-Referer"] = "https://omnilocal.local"
        headers["X-Title"] = "OmniLocal AI Computer Advisor"
    return headers


def _compact_history(history: List[Dict[str, Any]], limit: int = 12) -> str:
    lines: List[str] = []
    for item in (history or [])[-limit:]:
        if not isinstance(item, dict):
            continue
        step = item.get("step", "?")
        action = item.get("action", {})
        result = str(item.get("result") or "")
        try:
            action_txt = json.dumps(action, ensure_ascii=False)
        except Exception:
            action_txt = str(action)
        if len(action_txt) > 260:
            action_txt = action_txt[:257] + "..."
        if len(result) > 220:
            result = result[:217] + "..."
        lines.append(f"- step {step}: azione={action_txt} -> esito={result}")
    return "\n".join(lines) or "- (nessuno step precedente)"


def _extract_json(text: str) -> Dict[str, Any]:
    raw = (text or "").strip()
    if not raw:
        return {}
    # Rimuove eventuali blocchi markdown o ragionamenti.
    raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, flags=re.DOTALL)
    candidates = [fence.group(1)] if fence else []
    candidates.append(raw)
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end > start:
        candidates.append(raw[start:end + 1])
    for cand in candidates:
        try:
            parsed = json.loads(cand)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            continue
    return {}


def _advice_from_response(text: str) -> Dict[str, Any]:
    parsed = _extract_json(text)
    diagnosis = str(parsed.get("diagnosi") or parsed.get("diagnosis") or "").strip()
    plan = parsed.get("piano") or parsed.get("plan") or parsed.get("passi") or []
    if isinstance(plan, str):
        plan = [plan]
    if not isinstance(plan, list):
        plan = []
    plan = [str(p).strip() for p in plan if str(p).strip()][:6]
    next_action = parsed.get("azione_consigliata") or parsed.get("next_action") or ""
    if isinstance(next_action, (dict, list)):
        try:
            next_action = json.dumps(next_action, ensure_ascii=False)
        except Exception:
            next_action = str(next_action)
    next_action = str(next_action).strip()
    fallback = re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL).strip()
    if not diagnosis and not plan:
        diagnosis = fallback[:500]
    parts: List[str] = []
    if diagnosis:
        parts.append(f"Diagnosi: {diagnosis}")
    if plan:
        parts.append("Piano consigliato: " + " | ".join(f"{i + 1}) {p}" for i, p in enumerate(plan)))
    if next_action:
        parts.append(f"Prossima azione suggerita: {next_action}")
    return {
        "diagnosis": diagnosis,
        "plan": plan,
        "next_action": next_action,
        "advice": " ".join(parts).strip()[:1200],
    }


def advise_computer_agent(
    goal: str,
    history: List[Dict[str, Any]],
    *,
    window_title: str = "",
    last_result: str = "",
    step: int = 0,
    max_steps: int = 0,
    timeout_s: float = 30.0,
) -> Dict[str, Any]:
    """Chiama il modello API configurato e restituisce diagnosi + piano.

    Non solleva eccezioni: in caso di errore ritorna {"ok": False, "error": ...}
    così l'agente locale può continuare con le regole di autocorrezione.
    """
    try:
        import database
        cfg = database.get_settings()
    except Exception as exc:
        return {"ok": False, "error": f"impostazioni non leggibili: {exc}"}

    if not _is_truthy(cfg.get("computer_advisor_enabled"), default=True):
        return {"ok": False, "error": "consulente API disattivato nelle impostazioni"}

    provider = str(cfg.get("computer_advisor_provider") or "api").strip().lower()
    if provider not in ("api", "strata", "local"):
        provider = "api"
    try:
        import llm_providers
    except Exception as exc:
        return {"ok": False, "error": f"provider non disponibili: {exc}"}

    cfg_for_target = dict(cfg)
    cfg_for_target["llm_provider"] = provider
    try:
        import llama_manager as llama_mgr
    except Exception:
        llama_mgr = None
    if llama_mgr is None and provider == "local":
        class _DummyManager:
            server_url = "http://127.0.0.1:8080"
            current_model_info: Dict[str, Any] = {}

            @staticmethod
            def check_health() -> bool:
                return False

        llama_mgr = _DummyManager()
    try:
        target = llm_providers.resolve_active_llm_target(cfg_for_target, llama_mgr)
    except Exception as exc:
        return {"ok": False, "error": f"provider {provider} non risolvibile: {exc}"}

    base = str(target.get("v1_url") or "").strip()
    model = str(target.get("model_id") or "").strip()
    endpoint = _normalize_base_url(base)
    api_key = (cfg.get("api_key") or "").strip() if provider == "api" else ""
    secret_for_mask = api_key or (str(cfg.get("strata_api_key") or "").strip() if provider == "strata" else "")
    is_local_endpoint = endpoint.startswith("http://127.0.0.1") or endpoint.startswith("http://localhost")
    if not endpoint or not model:
        return {"ok": False, "error": f"provider {provider} non configurato (URL o modello mancante)"}
    if provider == "api" and not api_key and not is_local_endpoint:
        return {"ok": False, "error": "chiave API non configurata"}
    if provider == "api":
        headers = _build_headers(api_key, base)
    else:
        headers = dict(target.get("headers") or {})
        headers.setdefault("Content-Type", "application/json")

    system_prompt = (
        "Sei un consulente esperto di automazione desktop/browser. Un agente locale sta eseguendo "
        "un task su Windows e si è bloccato ripetendo azioni senza effetto. Analizza la cronologia "
        "e indica una strategia DIVERSA e concreta per completare il task. Non inventare dati: se "
        "il sito non collabora suggerisci un'alternativa (un altro sito, una scorciatoia da tastiera, "
        "oppure web_search/fetch_url). Non proporre mai azioni distruttive, acquisti o invio di denaro. "
        "Rispondi SOLO con JSON valido con questa forma: "
        '{"diagnosi": "breve causa del blocco", "piano": ["passo 1", "passo 2", "passo 3"], '
        '"azione_consigliata": "prossima singola azione concreta"}'
    )
    user_prompt = (
        f"Obiettivo del task: {goal}\n"
        f"Step corrente: {step}/{max_steps or '?'}\n"
        f"Finestra attiva: {window_title or 'sconosciuta'}\n"
        f"Ultimo esito: {str(last_result or '')[:400]}\n"
        f"Cronologia recente:\n{_compact_history(history)}"
    )

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.2,
        "max_tokens": 550,
        "stream": False,
    }
    started = time.time()
    try:
        with httpx.Client(timeout=timeout_s) as client:
            resp = client.post(endpoint, headers=headers, json=payload)
        elapsed_ms = int((time.time() - started) * 1000)
        if resp.status_code != 200:
            err_text = resp.text[:220].replace(secret_for_mask, "***") if secret_for_mask else resp.text[:220]
            return {"ok": False, "error": f"HTTP {resp.status_code}: {err_text}", "elapsed_ms": elapsed_ms}
        data = resp.json()
        choices = data.get("choices") if isinstance(data, dict) else None
        content = ""
        if isinstance(choices, list) and choices:
            msg = choices[0].get("message") or {}
            content = str(msg.get("content") or "")
        usage = data.get("usage") if isinstance(data, dict) else None
        prompt_tokens = int((usage or {}).get("prompt_tokens") or 0)
        completion_tokens = int((usage or {}).get("completion_tokens") or 0)
        try:
            from features.stats import service as stats_service
            stats_service.record_usage("default", {
                "agent_id": ADVISOR_AGENT_ID,
                "model": f"advisor:{provider}:{model}",
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "duration_ms": elapsed_ms,
            })
        except Exception:
            pass
        info = _advice_from_response(content)
        if not info.get("advice"):
            return {"ok": False, "error": "risposta del consulente vuota", "elapsed_ms": elapsed_ms}
        return {
            "ok": True,
            "provider": provider,
            "model": model,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "elapsed_ms": elapsed_ms,
            **info,
        }
    except Exception as exc:
        elapsed_ms = int((time.time() - started) * 1000)
        msg = str(exc)
        if secret_for_mask:
            msg = msg.replace(secret_for_mask, "***")
        return {"ok": False, "error": f"{type(exc).__name__}: {msg[:200]}", "elapsed_ms": elapsed_ms}
