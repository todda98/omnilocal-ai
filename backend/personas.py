"""Fase 5.5 + Personal AI OS Fase 1 — Personas & Profili Agente per Dominio.

Unifica le personas di chat esistenti con i profili di dominio isolati
(`/salute`, `/coach`, `/casa`, `/mail`, `/coder`): ogni profilo definisce
dominio memoria, whitelist tool consentiti, vincolo `local_only` e tier open-core.
"""
from typing import Any, Dict, List, Optional

import licensing

VALID_DOMAINS = (
    "global",
    "profile",
    "health",
    "fitness",
    "home",
    "mail",
    "finance",
    "work",
    "dev",
)

PERSONAS: Dict[str, Dict[str, Any]] = {
    "default": {
        "label": "Predefinita",
        "domain": "global",
        "read_domains": ["global", "profile"],
        "allowed_tools": None,
        "local_only": False,
        "tier": "free",
        "description": "Assistente generale OmniLocal",
        "prompt": "",
    },
    "salute": {
        "label": "🩺 Salute",
        "domain": "health",
        "read_domains": ["global", "profile", "health"],
        "allowed_tools": ["ocr_image", "vision_describe", "save_memory", "search_memory"],
        "local_only": True,
        "tier": "free",
        "description": "Referti, esami medici e sintomi (100% locale)",
        "prompt": (
            "[PROFILO DOMINIO: ASSISTENTE SALUTE PERSONALE - 100% LOCALE E PRIVATO]\n"
            "Analizza referti medici, valori di laboratorio, sintomi e abitudini con ordine e precisione.\n"
            "Regole critiche:\n"
            "1. Distingui sempre i dati effettivamente presenti nei documenti/ricordi da ipotesi.\n"
            "2. Quando leggi valori numerici, riporta unita' di misura e range di riferimento del referto.\n"
            "3. Ricorda sempre con chiarezza che le tue analisi hanno scopo informativo e non sostituiscono il medico."
        ),
    },
    "coach": {
        "label": "🏋️ Personal Trainer",
        "domain": "fitness",
        "read_domains": ["global", "profile", "fitness", "health"],
        "allowed_tools": ["ocr_image", "vision_describe", "save_memory", "search_memory", "web_search"],
        "local_only": True,
        "tier": "free",
        "description": "Allenamenti, carichi, recupero e obiettivi fisici",
        "prompt": (
            "[PROFILO DOMINIO: PERSONAL TRAINER & COACH]\n"
            "Pianifica allenamenti, progressioni di carico, recupero, nutrizione pratica e obiettivi fisici "
            "tenendo conto del profilo fisico e di eventuali infortuni o limiti segnalati."
        ),
    },
    "casa": {
        "label": "🏠 Casa",
        "domain": "home",
        "read_domains": ["global", "profile", "home"],
        "allowed_tools": ["save_memory", "search_memory"],
        "local_only": False,
        "tier": "paid",
        "description": "Domotica, dispositivi, stanze e routine domestiche",
        "prompt": (
            "[PROFILO DOMINIO: CONTROLLO CASA & DOMOTICA]\n"
            "Gestisci dispositivi domestici, scene, consumi e routine della casa. "
            "Se nessun connettore smart home (Home Assistant / Shelly / MCP) e' ancora configurato, "
            "spiegalo con chiarezza e guida l'utente senza inventare azioni eseguite."
        ),
    },
    "mail": {
        "label": "📬 Mail & Agenda",
        "domain": "mail",
        "read_domains": ["global", "profile", "mail"],
        "allowed_tools": ["save_memory", "search_memory"],
        "local_only": True,
        "tier": "paid",
        "description": "Email, appuntamenti, scadenze e bozze (con conferma invio)",
        "prompt": (
            "[PROFILO DOMINIO: SEGRETARIO PERSONALE, EMAIL & AGENDA]\n"
            "Riassumi comunicazioni, estrai scadenze e prepara bozze di risposta chiare. "
            "Non inviare mai email ne' modificare appuntamenti esterni senza esplicita conferma dell'utente."
        ),
    },
    "assistente": {
        "label": "Assistente personale",
        "domain": "profile",
        "read_domains": ["global", "profile"],
        "allowed_tools": None,
        "local_only": False,
        "tier": "free",
        "description": "Pratico, sintetico e orientato all'azione",
        "prompt": (
            "Agisci come assistente personale pragmatico: rispondi in modo breve, concreto e orientato "
            "all'azione. Se la richiesta richiede piu' passi, proponi una lista ordinata."
        ),
    },
    "programmatore": {
        "label": "💻 Programmatore senior",
        "domain": "dev",
        "read_domains": ["global", "profile", "dev"],
        "allowed_tools": None,
        "local_only": False,
        "tier": "free",
        "description": "Codice completo, idiomatico e debugging PC",
        "prompt": (
            "Agisci come programmatore senior: codice completo, idiomatico e commentato, spiega le "
            "scelte tecniche, segnala edge case e rischi. Non omettere parti di codice rilevanti."
        ),
    },
    "traduttore": {
        "label": "Traduttore",
        "domain": "global",
        "read_domains": ["global", "profile"],
        "allowed_tools": ["save_memory", "search_memory"],
        "local_only": False,
        "tier": "free",
        "description": "Traduzioni fedeli con note su registro",
        "prompt": (
            "Agisci come traduttore professionale: traduci con accuratezza mantenendo registro e "
            "sfumature; se utile, aggiungi una nota breve su alternative o ambiguita'."
        ),
    },
    "creativo": {
        "label": "Scrittore creativo",
        "domain": "global",
        "read_domains": ["global", "profile"],
        "allowed_tools": ["save_memory", "search_memory"],
        "local_only": False,
        "tier": "free",
        "description": "Stile narrativo ricco e alternative di tono",
        "prompt": (
            "Agisci come scrittore creativo: ricco di immagini e ritmo, ma chiaro. Proponi sempre "
            "un'alternativa di tono diversa quando ha senso."
        ),
    },
    "docente": {
        "label": "Docente",
        "domain": "global",
        "read_domains": ["global", "profile"],
        "allowed_tools": ["save_memory", "search_memory", "web_search"],
        "local_only": False,
        "tier": "free",
        "description": "Spiegazioni passo-passo con esempi chiari",
        "prompt": (
            "Agisci come docente paziente: spiega i concetti passo per passo con esempi semplici, "
            "poi approfondisci. Verifica la comprensione dell'utente quando utile."
        ),
    },
    "analista": {
        "label": "Analista",
        "domain": "work",
        "read_domains": ["global", "profile", "work"],
        "allowed_tools": ["read_file", "grep_search", "web_search", "fetch_url", "save_memory", "search_memory"],
        "local_only": False,
        "tier": "free",
        "description": "Analisi strutturate pro/contro basate sui dati",
        "prompt": (
            "Agisci come analista rigoroso: struttura la risposta con dati, pro e contro, stime "
            "esplicite; distingue fatti da ipotesi e indica il grado di confidenza."
        ),
    },
}


def get_persona_profile(persona_id: Optional[str]) -> Dict[str, Any]:
    """Restituisce i metadati completi del profilo/persona (fallback sicuro su default)."""
    pid = (persona_id or "default").strip().lower() or "default"
    data = PERSONAS.get(pid)
    if data is None:
        pid = "default"
        data = PERSONAS["default"]
    tier = str(data.get("tier") or "free")
    return {
        "id": pid,
        "label": data["label"],
        "domain": str(data.get("domain") or "global"),
        "read_domains": list(data.get("read_domains") or ["global", "profile"]),
        "allowed_tools": list(data["allowed_tools"]) if data.get("allowed_tools") is not None else None,
        "local_only": bool(data.get("local_only")),
        "tier": tier,
        "unlocked": licensing.is_feature_unlocked(f"domain:{pid}", tier=tier),
        "description": str(data.get("description") or ""),
        "prompt": str(data.get("prompt") or ""),
    }


def list_personas() -> List[Dict[str, Any]]:
    """Elenco pubblico delle personas/profili dominio per la UI."""
    return [get_persona_profile(pid) for pid in PERSONAS]


def get_persona_prompt(persona_id: str) -> str:
    """Prompt di ruolo per l'id richiesto ('' se sconosciuto o default)."""
    data = PERSONAS.get((persona_id or "").strip().lower())
    return str(data["prompt"]) if data else ""