"""Fase 5.1 — Smart router: sceglie il modello/piu' adatto alla richiesta.

Euristica leggera e veloce (nessuna chiamata LLM) che classifica la richiesta
in un tier — vision, codice, contesto lungo, conversazione veloce — e propone
un modello dall'elenco disponibile. Usata da:
  - endpoint POST /api/smart-route (anteprima/spiegazione della scelta)
  - chat: se l'impostazione `smart_router` e' "on", il modello suggerito
    sovrascrive quello attivo solo per la singola richiesta.
"""
import re
from typing import Any, Dict, List, Optional

# --- classificazione euristiche ------------------------------------------------

CODE_RE = re.compile(
    r"(```|\bbug\b|\bstack\s*trace|\btraceback\b|\bexception\b|\brefactor\b|"
    r"\bcodice\b|\bcode\b|\bscript\b|\bfunzione\b|\bimplementa\b|\bdebug\b|"
    r"\bcompila\b|\bregex\b|\bapi\b|\bsql\b|\bpython\b|\bjavascript\b|\btypescript\b)",
    re.IGNORECASE,
)
VISION_NAME_RE = re.compile(r"(vision|vl\b|-vl|llava|omni|img|image)", re.IGNORECASE)
CODE_NAME_RE = re.compile(r"(coder|codestral|deepseek-coder|starcoder|codeqwen|qwen.*coder)", re.IGNORECASE)
CASUAL_RE = re.compile(
    r"^\s*(ciao|hey|salve|hello+|hi\b|come (sta|stai|stai?)|chi sei|che (ore|giorno)|grazie|thanks|ok\b|perfetto|ottimo)\b",
    re.IGNORECASE,
)

LONG_CONTEXT_CHARS = 6000


def classify_query(message: str, has_images: bool = False) -> str:
    """Restituisce il tier della richiesta: vision | code | long_context | casual | default."""
    if has_images:
        return "vision"
    msg = message or ""
    if CODE_RE.search(msg):
        return "code"
    if len(msg) > LONG_CONTEXT_CHARS:
        return "long_context"
    if len(msg) < 120 and CASUAL_RE.search(msg):
        return "casual"
    return "default"


def _name_of(m: Dict[str, Any]) -> str:
    return str(m.get("name") or m.get("id") or "")


def _pick(models: List[Dict[str, Any]], score, fallback_active: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Modello con score massimo; a parita' preferisce l'attivo."""
    best: Optional[Dict[str, Any]] = None
    best_score = -1.0
    for m in models:
        s = float(score(m))
        if m.get("active"):
            s += 0.5
        if s > best_score:
            best_score = s
            best = m
    if best is None and fallback_active:
        return fallback_active
    return best


def route_query(
    message: str,
    models: Optional[List[Dict[str, Any]]] = None,
    has_images: bool = False,
    strata_instances: Optional[List[Dict[str, Any]]] = None,
    current_model_id: str = "",
) -> Dict[str, Any]:
    """Classifica la richiesta e propone un modello.

    Ritorna: {tier, reason, suggested_model_id, suggested_name, provider_hint}.
    `provider_hint` = "strata" se ha senso delegare a Strata (vision), altrimenti "".
    """
    tier = classify_query(message, has_images=has_images)
    models = models or []
    active = next((m for m in models if m.get("active")), None)
    if active is None and current_model_id:
        active = next((m for m in models if str(m.get("id")) == current_model_id), None)

    # Strata con supporta vision: preferenza per le richieste con immagini
    strata_vision = any(s.get("supports_vision") for s in (strata_instances or []))
    if tier == "vision":
        if strata_vision:
            return {
                "tier": tier,
                "reason": "Rilevata immagine: uso Strata con visione nativa.",
                "suggested_model_id": "",
                "suggested_name": "Strata (vision)",
                "provider_hint": "strata",
            }
        pick = _pick(models, lambda m: 2.0 if VISION_NAME_RE.search(_name_of(m)) else 0.0, active)
        if pick and VISION_NAME_RE.search(_name_of(pick)):
            return {
                "tier": tier,
                "reason": "Rilevata immagine: modello con capacita' vision.",
                "suggested_model_id": str(pick.get("id") or ""),
                "suggested_name": _name_of(pick),
                "provider_hint": "",
            }
        return {
            "tier": tier,
            "reason": "Immagini presenti ma nessun modello vision dedicato: mantengo il modello attivo.",
            "suggested_model_id": str((pick or active or {}).get("id") or ""),
            "suggested_name": _name_of(pick or active or {}),
            "provider_hint": "",
        }

    if tier == "code":
        pick = _pick(models, lambda m: 2.0 if CODE_NAME_RE.search(_name_of(m)) else 0.0, active)
        if pick and CODE_NAME_RE.search(_name_of(pick)):
            return {
                "tier": tier,
                "reason": "Richiesta di codice: modello specializzato.",
                "suggested_model_id": str(pick.get("id") or ""),
                "suggested_name": _name_of(pick),
                "provider_hint": "",
            }
        return {
            "tier": tier,
            "reason": "Richiesta di codice, nessun modello coder dedicato: mantengo il modello attivo.",
            "suggested_model_id": str((pick or active or {}).get("id") or ""),
            "suggested_name": _name_of(pick or active or {}),
            "provider_hint": "",
        }

    if tier == "long_context":
        pick = _pick(
            models,
            lambda m: float(m.get("context_tokens") or m.get("vram_mb") or 0) / 1000.0,
            active,
        )
        return {
            "tier": tier,
            "reason": "Testo molto lungo: modello con contesto massimo.",
            "suggested_model_id": str((pick or active or {}).get("id") or ""),
            "suggested_name": _name_of(pick or active or {}),
            "provider_hint": "",
        }

    if tier == "casual":
        pick = _pick(models, lambda m: -float(m.get("vram_mb") or 10_000) / 10_000.0, active)
        return {
            "tier": tier,
            "reason": "Chiaciera veloce: modello leggero per risposta immediata.",
            "suggested_model_id": str((pick or active or {}).get("id") or ""),
            "suggested_name": _name_of(pick or active or {}),
            "provider_hint": "",
        }

    return {
        "tier": tier,
        "reason": "Nessuna caratteristica speciale: modello attivo corrente.",
        "suggested_model_id": str((active or {}).get("id") or ""),
        "suggested_name": _name_of(active or {}),
        "provider_hint": "",
    }