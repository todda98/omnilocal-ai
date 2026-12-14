"""
OmniLocal AI - Intent router del PC Agent (estratto da pc_agent.py per modularizzare).
classify_intent decide il percorso della richiesta: pc_agent (tool locali),
web_live (ricerca esterna) oppure chat_direct (risposta diretta zero overhead).
"""
import re
from typing import Any, Dict

import search as web_search_mod


def is_external_web_query(message: str) -> bool:
    """Rileva se la richiesta riguarda esplicitamente mercati/news/web esterni senza coinvolgere file/rete del PC."""
    text = (message or "").lower().strip()
    if not text or text.startswith("/"):
        return False
    has_pc_intent = bool(re.search(
        r"\b(pc|computer|file|cartell[ae]|codice|progetto|script|powershell|bash|terminale|rete|porte|firewall|tailscale|vram|gpu|processi|ram|disco|android|adb|omnilocal|app\.tsx|main\.py)\b",
        text,
    ))
    if has_pc_intent:
        return False
    return bool(re.search(
        r"\b(btc|bitcoin|eth|ethereum|solana|crypto|cripto|borsa|azioni|nasdaq|sp500|prezzo|quotazione|news|notizie|attualit[aà]|meteo|oggi|2026|2025|"
        r"cosa sta succedendo|che sta succedendo|sta succedendo|perch[eé] tutti|scandalo|polemica|che fine ha fatto)\b",
        text,
    ))


def classify_intent(
    message: str,
    agent_mode_enabled: bool,
    web_search_enabled: bool,
    has_project: bool = False,
) -> str:
    """
    Router di intento stile Gemini:
      - 'pc_agent': task locali su PC, file, codice, rete, comandi o slash commands `/`
      - 'web_live': domande informative/news/prezzi live quando Web e' attivo
      - 'chat_direct': conversazione generale, spiegazioni teoriche, traduzioni, brainstorming (zero overhead tool!)
    """
    text = (message or "").strip()
    lower = text.lower()
    if text.startswith("/") or has_project:
        return "pc_agent"

    if web_search_mod._SMALLTALK_RE.match(lower):
        return "chat_direct"

    has_pc_keywords = bool(re.search(
        r"(\b(pc|computer|host|sistema|hardware|file|cartell[ae]|directory|leggimi|leggi il|scrivi un file|modifica il|crea il|elimina|esegui|lancia|comando|powershell|bash|terminale|cmd|rete|porta|porte|firewall|tailscale|vram|gpu|cpu|ram|disco|dischi|processi|servizi|log|crash|traceback|errore|repository|repo|git|build|apk|android|adb|telefono collegato|sicurezza della|audit|omnilocal|pc_agent|apri|anteprima|browser|screenshot|ispeziona visivamente)\b|[a-z]:\\|~/|\.(py|tsx?|jsx?|html?|png|jpe?g|webp|svg|json|ya?ml|md|bat|ps1|sh|sql)\b)",
        lower,
    ))
    if agent_mode_enabled and has_pc_keywords:
        return "pc_agent"

    # Richiesta esplicita di ricerca: forza il web anche col toggle Web spento
    # (l'utente l'ha chiesta in quel messaggio, non deve scoprire dopo che e' off).
    if not has_pc_keywords and re.search(
        r"\b(cerca|cercami|trova|trovami)\b[^.\n]{0,40}\b(online|sul web|su internet|google|duckduckgo)\b"
        r"|\b(sul web|su internet)\b",
        lower,
    ):
        return "web_live"

    if web_search_enabled and (is_external_web_query(text) or web_search_mod.should_search_web(text)):
        return "web_live"

    return "chat_direct"
