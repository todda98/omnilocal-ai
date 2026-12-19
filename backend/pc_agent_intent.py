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
        r"\b(pc|computer|file|cartell[ae]|codice|progetto|script|powershell|bash|terminale|rete|porte|firewall|tailscale|vram|gpu|processi|ram|disco|android|adb|omnilocal|app\.tsx|main\.py|paint|disegn\w*|mouse|tastiera|desktop|finestra)\b",
        text,
    ))
    if has_pc_intent:
        return False
    return bool(re.search(
        r"\b(btc|bitcoin|eth|ethereum|solana|crypto|cripto|borsa|azioni|nasdaq|sp500|prezzo|quotazione|news|notizie|attualit[aà]|meteo|oggi|2026|2025|"
        r"cosa sta succedendo|che sta succedendo|sta succedendo|perch[eé] tutti|scandalo|polemica|che fine ha fatto)\b",
        text,
    ))


def wants_computer_control(message: str) -> bool:
    """True solo se l'utente chiede esplicitamente il controllo del PC (mouse/tastiera/GUI).

    In chat normale il modello non deve mai ricevere il tool `computer_control` per
    iniziativa propria: lo si abilita solo quando il messaggio chiede di agire sul
    desktop o di usare l'agente PC/computer.
    """
    text = (message or "").lower().strip()
    if not text:
        return False
    return bool(re.search(
        r"\b(computer_control|"
        r"controll[ao] (il )?(pc|computer)|controllo (del )?(pc|computer)|"
        r"usa (l['’]|il )?agente (pc|computer|del pc)|modalit[aà] agente (pc|computer)|agente (pc|computer)|"
        r"usa (il )?(mouse|tastiera|desktop)|muovi il mouse|"
        r"clicc[ao]|doppio clic|digita (su|in|nel)|premi (il )?(tasto|invio|enter)|"
        r"apri (paint|blocco note|notepad|calcolatrice|calculator|esplora file|chrome|edge|firefox|browser|word|excel|powerpoint|vscode|visual studio code))\b"
        r"|\b(apri|avvia|lancia)\b[^.\n]{0,50}\b(e|poi|e poi)\b[^.\n]{0,30}\b(clicca|digita|disegna|scrivi|seleziona|compila|premi|chiudi)\b"
        r"|\bdisegna (su|in|con) (paint|il (desktop|computer|pc)|lo schermo)\b"
        r"|\bdisegn\w*\b[^.\n]{0,60}\b(paint|desktop|schermo|tela|foglio di paint)\b",
        text,
    ))


def has_pantry_intent(message: str) -> bool:
    """True se la richiesta riguarda la Dispensa di casa o la lista della spesa."""
    text = (message or "").lower().strip()
    if not text:
        return False
    return bool(re.search(
        r"\b(dispensa|pantry|frigo|frigorifero|freezer|congelatore|scort[ae]|scadenz[ae]|in scadenza|scadut[oaie]|"
        r"lista della spesa|lista spesa|shopping list|spesa da fare|da comprare|ricomprare|esaurit[oaie])\b"
        r"|\b(aggiung\w*|metti|inserisc\w*|caric\w*|registr\w*|consum\w*|scal\w*|togli|rimuov\w*|usat[oa]|finit[oa])\b"
        r"[^.\n]{0,50}\b(in dispensa|nella dispensa|in frigo|nel frigo|in freezer|nel freezer|alla spesa|lista spesa|lista della spesa)\b",
        text,
    ))


def is_confirmation_reply(message: str) -> bool:
    """True se l'utente risponde con una breve conferma/diniego a una bozza o azione del turno precedente."""
    text = (message or "").lower().strip()
    if not text or len(text) > 64:
        return False
    return bool(re.match(
        r"^[\s,\.!\?]*(s[ìi]|si|ok|okay|va bene|bene|perfetto|confermo|conferma|esatto|certo|d['’]accordo|"
        r"vai|procedi|fallo|fatto|yes|confirm|sure|go ahead|do it|annulla|no|non confermo|cancel)"
        r"([\s,\.!\?]+(confermo|conferma|aggiungi|procedi|vai|pure|grazie|grazie mille|ok|s[ìi]|si|please))*[\s,\.!\?]*$",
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
      - 'pc_agent': task locali su PC, file, codice, rete, app personali (dispensa/spesa/finanze) o slash commands `/`
      - 'web_live': domande informative/news/prezzi live quando Web e' attivo
      - 'chat_direct': conversazione generale, spiegazioni teoriche, traduzioni, brainstorming (zero overhead tool!)
    """
    text = (message or "").strip()
    lower = text.lower()
    if text.startswith("/") or has_project:
        return "pc_agent"

    if web_search_mod._SMALLTALK_RE.match(lower):
        return "chat_direct"

    has_personal_os_keywords = has_pantry_intent(lower) or bool(re.search(
        r"\b(finanz[ae]|spes[ae] del mese|quanto ho speso|budget mensil|transazion[ei]|estratto conto|expense_tracker)\b",
        lower,
    ))
    if agent_mode_enabled and has_personal_os_keywords:
        return "pc_agent"

    has_pc_keywords = bool(re.search(
        r"(\b(pc|computer|host|sistema|hardware|file|cartell[ae]|directory|leggimi|leggi il|scrivi un file|modifica il|crea il|elimina|esegui|lancia|comando|powershell|bash|terminale|cmd|rete|porta|porte|firewall|tailscale|vram|gpu|cpu|ram|disco|dischi|processi|servizi|log|crash|traceback|errore|repository|repo|git|build|apk|android|adb|telefono collegato|sicurezza della|audit|omnilocal|pc_agent|apri|anteprima|browser|screenshot|ispeziona visivamente|paint|disegn\w*|dipin\w*|mouse|tastiera|desktop|finestra|clicca|digita|luminosit[àa]|blocco note|notepad|calcolatrice|esplora file|wallpaper|tema[^.\n]{0,15}(chiar[oa]|scur[oa]|dark)|modalit[àa][^.\n]{0,15}(chiar[oa]|scur[oa]|dark)|(alza|abbassa|imposta|metti|porta|cambia|muta|silenzi\w*)[^.\n]{0,30}(volume|audio|luminosit[àa]|tema|sfondo))\b|[a-z]:\\|~/|\.(py|tsx?|jsx?|html?|png|jpe?g|webp|svg|json|ya?ml|md|bat|ps1|sh|sql)\b)",
        lower,
    ))
    if agent_mode_enabled and has_pc_keywords:
        return "pc_agent"

    # Richiesta esplicita di ricerca (anche in linguaggio naturale tipo
    # "ciao ho bisogno che mi cerchi un volo ... per domani"): forza il web
    # anche col toggle Web spento, perche' l'utente l'ha chiesta in quel messaggio.
    explicit_web_search = re.search(
        r"\b(cerca|cercami|cerchi|trova|trovami|guarda online|cerca su internet|cerca sul web|sul web|"
        r"su internet|google|duckduckgo)\b",
        lower,
    )
    explicit_live_info_request = re.search(
        r"\b(cerca|cercami|cerchi|trova|trovami|guarda|dammi|verifica|controlla)\b[^.\n]{0,60}"
        r"\b(vol[oi]|voli aerei|bigliett[oi]|tren[oi]|autobus|hotel|alberg[ohi]|alloggio|vacanz[ae]|viaggio|"
        r"prezz[oi]|orari[oi]|disponibilit[aà]|offerte?|sconti?|risultati|partite?|classifica|notizie|news)\b"
        r"|\b(vol[oi]|bigliett[oi]|tren[oi]|hotel|alberg[ohi])\b[^.\n]{0,50}"
        r"\b(per (domani|oggi|stasera|dopodomani|questa settimana|weekend)|da [a-zàèéìòù']+ a [a-zàèéìòù']+)\b",
        lower,
    )
    if not has_pc_keywords and (explicit_web_search or explicit_live_info_request):
        return "web_live"

    if web_search_enabled and (is_external_web_query(text) or web_search_mod.should_search_web(text)):
        return "web_live"

    return "chat_direct"
