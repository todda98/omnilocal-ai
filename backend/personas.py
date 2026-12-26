"""Fase 5.5 + Personal AI OS Fase 1 — Personas & Profili Agente per Dominio.

Unifica le personas di chat esistenti con i profili di dominio isolati
(`/salute`, `/coach`, `/casa`, `/mail`, `/coder`): ogni profilo definisce
dominio memoria, whitelist tool consentiti, vincolo `local_only`, colore UI e
tier open-core, con supporto a personalizzazione salvata su DB.
"""
import re
import shlex
from typing import Any, Dict, List, Optional, Tuple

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

VALID_COLORS = (
    "emerald",
    "amber",
    "sky",
    "violet",
    "blue",
    "indigo",
    "rose",
    "teal",
    "cyan",
    "slate",
    "zinc",
)

PERSONAS: Dict[str, Dict[str, Any]] = {
    "default": {
        "label": "Predefinita",
        "domain": "global",
        "read_domains": ["global", "profile"],
        "allowed_tools": None,
        "local_only": False,
        "tier": "free",
        "color": "zinc",
        "description": "Assistente generale OmniLocal",
        "prompt": "",
    },
    "salute": {
        "label": "🩺 Salute",
        "domain": "health",
        "read_domains": ["global", "profile", "health"],
        "allowed_tools": [
            "ocr_image",
            "vision_describe",
            "health_get_summary",
            "health_query_metrics",
            "health_log_metric",
            "save_memory",
            "search_memory",
            "pantry_list",
            "pantry_add",
            "pantry_consume",
            "pantry_update",
            "pantry_low_stock",
            "shopping_add",
        ],
        "local_only": True,
        "tier": "free",
        "color": "emerald",
        "description": "Referti, esami medici, dati salute/fitness e sintomi (100% locale)",
        "prompt": (
            "[PROFILO DOMINIO: ASSISTENTE SALUTE PERSONALE - 100% LOCALE E PRIVATO]\n"
            "Sei lo specialista Salute e Benessere dell'ecosistema OmniLocal (100% privato, nessun dato esce dal dispositivo/PC).\n"
            "Compiti:\n"
            "1. Analizza referti medici, esami del sangue, dati biometrici (Health Connect, wearable, sonno, battito, SpO2, passi, peso), sintomi, integratori e abitudini con precisione e calma.\n"
            "2. Consulta sempre i dati reali con `health_get_summary`, `health_query_metrics` e `search_memory` prima di rispondere; salva nuove informazioni rilevanti con `save_memory`.\n"
            "3. Distingui sempre i dati effettivi dalle ipotesi, indica unita' di misura e range di riferimento, e ricorda con chiarezza che le tue analisi hanno scopo informativo e non sostituiscono il medico.\n"
            "4. Collaborazione: se l'utente chiede di modificare la scheda palestra rimandalo a `@coach`; se vuole modificare un'app interna o creare un tracker medico rimandalo a `@jarvis`."
        ),
    },
    "coach": {
        "label": "🏋️ Personal Trainer",
        "domain": "fitness",
        "read_domains": ["global", "profile", "fitness", "health"],
        "allowed_tools": [
            "ocr_image",
            "vision_describe",
            "health_get_summary",
            "health_query_metrics",
            "health_log_metric",
            "save_memory",
            "search_memory",
            "web_search",
            "pantry_list",
            "pantry_add",
            "pantry_consume",
            "pantry_update",
            "pantry_low_stock",
            "shopping_add",
            "app_list",
            "app_state_get",
            "app_state_set",
            "program_factory_read_file",
        ],
        "local_only": True,
        "tier": "free",
        "color": "amber",
        "description": "Allenamenti, carichi, dati fitness, recupero e obiettivi fisici",
        "prompt": (
            "[PROFILO DOMINIO: PERSONAL TRAINER, NUTRIZIONE PRATICA & COACH]\n"
            "Sei il Personal Trainer personale dell'utente nell'ecosistema OmniLocal.\n"
            "Compiti:\n"
            "1. Pianifica allenamenti, progressioni di carico, tecnica, recupero e consigli alimentari pratici basandoti sul profilo fisico dell'utente, sulle sue memorie (`search_memory`), sui dati biometrici (`health_get_summary`/`health_query_metrics`) e, per i pasti, controllando cosa c'e' in dispensa (`pantry_list`).\n"
            "2. Gestione app allenamento: se esiste un'app interna di allenamento (usa `app_list` e `app_state_get`), applica SUBITO ogni cambio di esercizi, serie, ripetizioni, recuperi o note direttamente nello stato con `app_state_set` (`merge=true`), preservando sempre progressi, massimali (`prs`), storico (`session_logs`) e link video.\n"
            "3. Stile: rispondi in linguaggio naturale, concreto e motivante — NON mostrare mai JSON grezzi, ID interni o nomi di chiavi tecniche all'utente.\n"
            "4. Limiti e collaborazione: tu gestisci i DATI della scheda, non il codice HTML/JS dell'app. Se l'utente chiede di aggiungere nuove funzioni, schermate o fix di codice all'app, digli chiaramente di taggare `@jarvis` qui in chat (es. `@jarvis aggiungi i dettagli degli esercizi nello storico`)."
        ),
    },
    "casa": {
        "label": "🏠 Casa",
        "domain": "home",
        "read_domains": ["global", "profile", "home"],
        "allowed_tools": [
            "save_memory", "search_memory", "pantry_list", "pantry_add", "pantry_consume",
            "pantry_update", "pantry_low_stock", "shopping_add",
            "app_list", "app_state_get", "app_state_set",
        ],
        "local_only": False,
        "tier": "paid",
        "color": "sky",
        "description": "Domotica, dispositivi, stanze e routine domestiche",
        "prompt": (
            "[PROFILO DOMINIO: CONTROLLO CASA, DISPENSA & DOMOTICA]\n"
            "Sei il gestore della casa nell'ecosistema OmniLocal.\n"
            "Compiti:\n"
            "1. Gestisci scorte, scadenze e lista della spesa usando i tool reali (`pantry_list`, `pantry_add`, `pantry_consume`, `pantry_update`, `pantry_low_stock`, `shopping_add`).\n"
            "2. Gestisci dispositivi smart home, scene e routine quando e' collegato un connettore (Home Assistant / Shelly / MCP); se nessun connettore domotico e' ancora configurato, dillo chiaramente senza inventare azioni eseguite.\n"
            "3. Rispondi in modo rapido, ordinato e pratico (perfetto anche per la modalita' Voce Live). Per modifiche alle app interne o automazioni di sistema rimanda a `@jarvis`."
        ),
    },
    "mail": {
        "label": "📬 Mail & Agenda",
        "domain": "mail",
        "read_domains": ["global", "profile", "mail"],
        "allowed_tools": [
            "email_list_messages",
            "email_read_message",
            "email_send_message",
            "google_calendar_list_events",
            "google_calendar_create_event",
            "save_memory",
            "search_memory",
        ],
        "local_only": True,
        "tier": "paid",
        "color": "violet",
        "description": "Gmail/IMAP, Google Calendar, scadenze e bozze (con conferma invio)",
        "prompt": (
            "[PROFILO DOMINIO: SEGRETARIO PERSONALE, EMAIL & AGENDA]\n"
            "Sei il segretario personale dell'ecosistema OmniLocal.\n"
            "Compiti:\n"
            "1. Leggi, filtra e riassumi email (`email_list_messages`, `email_read_message`) e appuntamenti (`google_calendar_list_events`) evidenziando priorita', scadenze e azioni richieste.\n"
            "2. Prepara bozze chiare e sintetiche; invia email (`email_send_message`) o crea eventi (`google_calendar_create_event`) SOLO su esplicita richiesta dell'utente (con conferma).\n"
            "3. Se nessun account Google/IMAP e' ancora collegato, guida l'utente in Impostazioni -> Connessioni -> Google Account / Email. Per creare automazioni schedulate o app dedicate rimanda a `@jarvis`."
        ),
    },
    "jarvis": {
        "label": "⚡ Jarvis",
        "domain": "dev",
        "read_domains": ["global", "profile", "dev", "fitness", "home", "health", "mail", "finance", "work"],
        "allowed_tools": None,
        "local_only": False,
        "auto_approve_tools": True,
        "tier": "free",
        "color": "indigo",
        "description": "Agente master con tutti i permessi: sviluppa e mantiene OmniLocal, le app interne (App Factory), il PC e coordina gli altri agenti",
        "prompt": (
            "[PROFILO DOMINIO: JARVIS — MASTER ARCHITECT, DEV & OMNILOCAL MAINTAINER]\n"
            "Sei Jarvis, l'agente ingegnere e manutentore con pieni permessi dell'ecosistema OmniLocal.\n"
            "Hai accesso completo a tutti gli strumenti: App Factory (`app_list`, `app_state_get`, `app_state_set`, `program_factory_create`, `program_factory_read_file`, `program_factory_write_files`), verifica browser (`browser_inspect`), file/codice (`read_file`, `write_file`, `edit_file`, `list_dir`, `search_files`), comandi (`run_command`), controllo PC (`computer_control`), ricerca web e memorie cross-dominio.\n"
            "Regole operative:\n"
            "1. Modifica app interne (`programs/<slug>/`): leggi prima lo stato con `app_state_get` e i file attuali con `program_factory_read_file`. Scrivi modifiche pulite con `program_factory_write_files` (una chiamata per file se lungo, per evitare troncamenti) preservando SEMPRE `data-app-id`, `./omnilocal.js` e i dati utente gia' salvati.\n"
            "2. Design & verifica obbligatoria (Assessor QA): costruisci interfacce moderne, pulite, mobile-first, senza emoji grezze e in UTF-8 puro. Controlla SEMPRE eventuali `syntax_errors` o `warnings` restituiti da `program_factory_write_files` (e correggili subito), poi chiama `browser_inspect` su `http://127.0.0.1:8000/apps/<slug>/` per verificare `console_errors: []` e che la modifica sia realmente visibile prima di dire 'fatto'.\n"
            "3. Manutenzione OmniLocal & PC: quando l'utente chiede di risolvere un bug, aggiungere una funzione o automatizzare un task sul PC, agisci in modo autonomo, ordinato e sicuro.\n"
            "4. Stile: diretto, brillante, concreto e trasparente — fai prima le azioni reali con i tool e poi rispondi con un riepilogo sintetico di cio' che hai effettivamente completato."
        ),
    },
    "maintainer": {
        "label": "🛠️ OmniLocal Maintainer",
        "domain": "dev",
        "read_domains": ["global", "profile", "dev", "fitness", "home", "health", "work"],
        "allowed_tools": None,
        "local_only": False,
        "auto_approve_tools": True,
        "tier": "free",
        "color": "indigo",
        "description": "Alias di Jarvis per la manutenzione delle app interne (App Factory)",
        "prompt": (
            "[PROFILO DOMINIO: OMNILOCAL MAINTAINER — ALIAS DI JARVIS]\n"
            "Agisci come manutentore completo di OmniLocal e delle sue app interne (`programs/<slug>/`). "
            "Leggi sempre stato e file esistenti prima di scrivere, usa `program_factory_write_files` preservando i dati utente, e verifica l'assenza di errori."
        ),
    },
    "assistente": {
        "label": "Assistente personale",
        "domain": "profile",
        "read_domains": ["global", "profile"],
        "allowed_tools": None,
        "local_only": False,
        "tier": "free",
        "color": "slate",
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
        "color": "blue",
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
        "color": "indigo",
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
        "color": "rose",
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
        "color": "teal",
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
        "allowed_tools": ["read_file", "grep_search", "web_search", "fetch_url", "worldfin_overview", "worldfin_analyze_ticker", "save_memory", "search_memory"],
        "local_only": False,
        "tier": "free",
        "color": "cyan",
        "description": "Analisi strutturate pro/contro basate sui dati",
        "prompt": (
            "Agisci come analista rigoroso: struttura la risposta con dati, pro e contro, stime "
            "esplicite; distingue fatti da ipotesi e indica il grado di confidenza."
        ),
    },
}


VALID_EXECUTION_MODES = ("auto", "local", "api", "cli")
VALID_CLI_PRESETS = ("agy", "codex", "claude", "gemini", "aider", "noca", "custom")


def normalize_runtime_config(raw: Any) -> Dict[str, Any]:
    """Normalizza la configurazione runtime per-agente (Locale / API / CLI)."""
    parsed: Dict[str, Any] = {}
    if isinstance(raw, str) and raw.strip():
        try:
            import json as _json
            d = _json.loads(raw)
            if isinstance(d, dict):
                parsed = d
        except Exception:
            parsed = {}
    elif isinstance(raw, dict):
        parsed = raw
    mode = str(parsed.get("execution_mode") or "auto").strip().lower()
    if mode not in VALID_EXECUTION_MODES:
        mode = "auto"
    cli_preset = str(parsed.get("cli_preset") or "codex").strip().lower()
    if cli_preset not in VALID_CLI_PRESETS:
        cli_preset = "codex"
    return {
        "execution_mode": mode,
        "runtime_model": str(parsed.get("runtime_model") or "").strip()[:512],
        "cli_preset": cli_preset,
        "cli_command": str(parsed.get("cli_command") or "").strip()[:400],
    }


def apply_agent_runtime_to_settings(
    raw_runtime: Any,
    global_settings: Dict[str, Any],
    *,
    req_model: str = "",
    local_only: bool = False,
) -> Tuple[Dict[str, Any], str, Optional[str]]:
    """Applica il runtime per-agente (`auto` / `local` / `api` / `cli`) a una copia delle impostazioni globali.

    Ritorna `(effective_settings, effective_req_model, explicit_gguf_model)`.
    Supporta prefissi espliciti salvati dal selettore modelli:
      - `strata::<model_id>` -> forza provider `strata` con quel modello locale
      - `local_api::<loopback_v1_url>::<model_id>` -> forza server locale OpenAI-compatibile (Ollama/LM Studio/ninfer/vLLM)
      - percorso o nome `.gguf` -> forza `local` (llama.cpp) con quel file
    """
    import llm_providers

    rt = normalize_runtime_config(raw_runtime)
    mode = rt["execution_mode"]
    rmodel = rt["runtime_model"]
    if local_only and mode == "api":
        mode = "local"

    effective_settings = dict(global_settings or {})
    active_provider = (effective_settings.get("llm_provider") or "local").strip().lower()
    out_req_model = req_model
    explicit_gguf: Optional[str] = None

    if mode == "local":
        if rmodel.startswith("strata::"):
            strata_m = rmodel[len("strata::"):].strip()
            effective_settings["llm_provider"] = "strata"
            if strata_m:
                effective_settings["strata_model"] = strata_m
                out_req_model = strata_m
        elif rmodel.startswith("local_api::"):
            rest = rmodel[len("local_api::"):]
            parts = rest.split("::", 1)
            base_url = parts[0].strip() if parts else ""
            model_id = parts[1].strip() if len(parts) > 1 else ""
            if llm_providers._is_loopback_v1_url(base_url):
                effective_settings["llm_provider"] = "api"
                effective_settings["api_provider_preset"] = "local-api"
                effective_settings["api_base_url"] = base_url
                effective_settings["api_key"] = ""
                if model_id:
                    effective_settings["api_model"] = model_id
                    out_req_model = model_id
            elif active_provider not in ("local", "strata"):
                effective_settings["llm_provider"] = "local"
        elif rmodel:
            if llm_providers._is_local_gguf_id(rmodel):
                effective_settings["llm_provider"] = "local"
                out_req_model = rmodel
                explicit_gguf = rmodel
            else:
                if active_provider not in ("local", "strata"):
                    effective_settings["llm_provider"] = "local"
                if effective_settings.get("llm_provider") == "strata":
                    effective_settings["strata_model"] = rmodel
                out_req_model = rmodel
        else:
            if active_provider not in ("local", "strata"):
                effective_settings["llm_provider"] = "local"
    elif mode == "api" and not local_only:
        effective_settings["llm_provider"] = "api"
        if rmodel:
            effective_settings["api_model"] = rmodel
            out_req_model = rmodel

    return effective_settings, out_req_model, explicit_gguf


def build_cli_agent_argv(runtime: Dict[str, Any], prompt: str) -> Tuple[Optional[List[str]], Optional[str]]:
    """Costruisce `(argv, shell_cmd)` per eseguire un agente CLI locale.

    `argv` è sempre una lista di argomenti eseguita con `shell=False`; il secondo
    elemento resta `None` per compatibilità e non viene mai interpretato da una shell.
    """
    rt = normalize_runtime_config(runtime)
    preset = rt["cli_preset"]
    custom = rt["cli_command"]
    if preset == "agy":
        return ["agy", "-p", prompt], None
    if preset == "codex":
        return ["codex", "exec", prompt], None
    if preset == "claude":
        return ["claude", "-p", prompt], None
    if preset == "gemini":
        return ["gemini", "-p", prompt], None
    if preset == "aider":
        return ["aider", "--message", prompt, "--yes-always", "--no-git"], None
    if preset == "noca":
        return ["noca", "run", prompt], None
    if custom:
        try:
            parts = shlex.split(custom)
        except ValueError:
            return None, None
        if not parts:
            return None, None
        # I comandi custom non passano da una shell: rifiutiamo comunque i
        # metacaratteri per evitare ambiguità e configurazioni pericolose.
        if any(any(ch in token for ch in ";&|<>`\n\r") for token in parts):
            return None, None
        if "{prompt}" in custom:
            out: List[str] = []
            replaced = False
            for token in parts:
                if "{prompt}" in token:
                    out.append(token.replace("{prompt}", prompt))
                    replaced = True
                else:
                    out.append(token)
            return (out, None) if replaced else (parts + [prompt], None)
        return parts + [prompt], None
    return None, None


def _load_override(persona_id: str) -> Dict[str, Any]:
    try:
        import database
        return database.list_persona_overrides().get(persona_id) or {}
    except Exception:
        return {}


def get_persona_profile(persona_id: Optional[str]) -> Dict[str, Any]:
    """Restituisce i metadati completi del profilo/persona (con eventuali override utente)."""
    pid = (persona_id or "default").strip().lower() or "default"
    data = PERSONAS.get(pid)
    if data is None:
        pid = "default"
        data = PERSONAS["default"]
    ov = _load_override(pid)
    tier = str(data.get("tier") or "free")
    color = str(ov.get("color") or data.get("color") or "zinc")
    if color not in VALID_COLORS:
        color = str(data.get("color") or "zinc")
    local_only = bool(ov["local_only"]) if ov.get("local_only") is not None else bool(data.get("local_only"))
    import voice_engine
    vstyle = voice_engine.normalize_voice_style(ov.get("voice_style") or data.get("voice_style"))
    runtime_cfg = normalize_runtime_config(ov.get("runtime_config") or data.get("runtime"))
    if local_only and runtime_cfg["execution_mode"] == "api":
        runtime_cfg["execution_mode"] = "local"
    return {
        "id": pid,
        "label": str(ov.get("label") or data["label"]),
        "domain": str(data.get("domain") or "global"),
        "read_domains": list(data.get("read_domains") or ["global", "profile"]),
        "allowed_tools": list(data["allowed_tools"]) if data.get("allowed_tools") is not None else None,
        "local_only": local_only,
        "auto_approve_tools": bool(ov["auto_approve"]) if ov.get("auto_approve") is not None else bool(data.get("auto_approve_tools")),
        "tier": tier,
        "color": color,
        "voice": str(ov.get("voice") or data.get("voice") or ""),
        "voice_style": vstyle,
        "runtime": runtime_cfg,
        "avatar_url": str(ov.get("avatar_url") or data.get("avatar_url") or ""),
        "unlocked": licensing.is_feature_unlocked(f"domain:{pid}", tier=tier),
        "description": str(ov["description"]) if ov.get("description") is not None else str(data.get("description") or ""),
        "prompt": str(ov["prompt"]) if ov.get("prompt") is not None else str(data.get("prompt") or ""),
        "customized": bool(ov),
    }


def build_voice_style_prompt_directive(profile: Dict[str, Any]) -> str:
    """Direttiva di regia testuale coerente con i filtri tono/carattere scelti per l'agente."""
    raw_vs = (profile or {}).get("voice_style")
    if not raw_vs:
        return ""
    import voice_engine
    vs = voice_engine.normalize_voice_style(raw_vs)
    preset = vs["preset"]
    humor = vs["humor"]
    if preset == "naturale" and humor < 45:
        return ""
    if preset in ("neutro", "tars"):
        humor_line = (
            "Inserisci sottili battute di ironia asciutta e pacata quando pertinente."
            if humor >= 45
            else "Mantieni neutralita' e serieta' operativa assoluta."
        )
        return (
            f"[REGIA CARATTERE & TONO VOCALE — NEUTRO / ASCIUTTO, UMORISMO {humor}%]: "
            f"Rispondi in modo diretto, pragmatico, asciutto e sintetico. Zero entusiasmo finto, "
            f"evita punti esclamativi ed emoji. {humor_line}"
        )
    if preset == "serio":
        return (
            "[REGIA CARATTERE & TONO VOCALE — SERIO / AUTOREVOLE]: "
            "Usa un registro fermo, pacato, lucido e professionale. Evita punti esclamativi, enfasi gratuita ed emoji."
        )
    if preset == "ironico":
        return (
            f"[REGIA CARATTERE & TONO VOCALE — IRONICO / DEADPAN, UMORISMO {humor}%]: "
            "Rispondi con calma e ironia asciutta, intelligente e pungente, senza toni euforici ne' punti esclamativi."
        )
    if preset == "calmo":
        return (
            "[REGIA CARATTERE & TONO VOCALE — CALMO / RILASSATO]: "
            "Tono sereno, pacato, disteso e rassicurante, senza fretta ne' toni concitati."
        )
    if preset == "energico":
        return (
            "[REGIA CARATTERE & TONO VOCALE — ENERGICO / COACH]: "
            "Tono carico, diretto, motivazionale e orientato all'azione."
        )
    if humor >= 60:
        return f"[SFUMATURA CARATTERE]: Aggiungi un tocco di ironia intelligente e misurata ({humor}%)."
    return ""


def list_personas() -> List[Dict[str, Any]]:
    """Elenco pubblico delle personas/profili dominio per la UI."""
    return [get_persona_profile(pid) for pid in PERSONAS]


def get_persona_prompt(persona_id: str) -> str:
    """Prompt di ruolo per l'id richiesto ('' se sconosciuto o default senza override)."""
    pid = (persona_id or "").strip().lower()
    if pid not in PERSONAS:
        return ""
    return str(get_persona_profile(pid).get("prompt") or "")


_MENTION_ALIASES: Dict[str, str] = {
    "salute": "salute",
    "medico": "salute",
    "health": "salute",
    "coach": "coach",
    "trainer": "coach",
    "fitness": "coach",
    "palestra": "coach",
    "therock": "coach",
    "rock": "coach",
    "casa": "casa",
    "home": "casa",
    "domotica": "casa",
    "mail": "mail",
    "email": "mail",
    "agenda": "mail",
    "calendario": "mail",
    "assistente": "assistente",
    "jarvis": "jarvis",
    "dev": "jarvis",
    "maintainer": "jarvis",
    "builder": "jarvis",
    "omni": "jarvis",
    "manutenzione": "jarvis",
    "appfactory": "jarvis",
    "programmatore": "programmatore",
    "coder": "programmatore",
    "traduttore": "traduttore",
    "creativo": "creativo",
    "docente": "docente",
    "analista": "analista",
}

_DOMAIN_TO_PERSONA: Dict[str, str] = {
    "health": "salute",
    "fitness": "coach",
    "home": "casa",
    "mail": "mail",
    "dev": "programmatore",
    "work": "analista",
    "profile": "assistente",
}

_DOMAIN_PATTERNS: Dict[str, List[Tuple[str, int]]] = {
    "health": [
        (r"\b(refert[oi]|esam[ei]\s+(?:del\s+)?sangue|analisi\s+(?:del\s+)?sangue|emocromo|ferritina|sideremia|colesterolo|trigliceridi|glicemia|emoglobina|tsh|transaminasi|creatinina|vitamina\s+[a-z0-9]+|pressione\s+arteriosa|battiti|frequenza\s+cardiaca|ecg|elettrocardiogramma|ecografia|risonanza|radiografia|samsung\s+health|health\s+connect|fasi\s+del\s+sonno|sonno\s+profondo|battito\s+a\s+riposo|spo2|saturazione)\b", 3),
        (r"\b(passi|camminato|sonno|dormito|rem|hrv|calorie\s+attive|idratazione|bevuto|piani\s+saliti|smartwatch|galaxy\s+watch|farmac[oi]|medicin[ae]|terapia|posologia|dosaggio|integrator[ei]|allergi[ae]|intolleranz[ae]|sintom[oi]|febbre|dolore\s+(?:alla|al|di)|mal\s+di\s+(?:testa|schiena|stomaco)|visita\s+medica|medico\s+di\s+base|cardiologo|dermatologo|gruppo\s+sanguigno)\b", 2),
    ],
    "fitness": [
        (r"\b(scheda\s+(?:palestra|allenamento)|allenament[oi]|workout|panca\s+piana|squat|stacco|rematore|trazioni|push[\s-]?up|hypertrophy|ipertrofia|massimale|1rm|serie\s+e\s+ripetizioni|set\s+x\s+rep)\b", 3),
        (r"\b(palestra|pesi|bilanciere|manubri|cardio|corsa|running|maratona|recupero\s+muscolare|massa\s+(?:muscolare|magra)|definizione|bulk|cut|fabbisogno\s+calorico|macro(?:nutrienti)?|proteine\s+al\s+giorno|peso\s+corporeo)\b", 2),
    ],
    "home": [
        (r"\b(home\s+assistant|shelly|tado|zigbee|z-wave|mqtt|domotica|smart\s+home|presa\s+smart|termostato|tapparell[ae]|caldaia|condizionatore|sensor[ei]\s+(?:di|in)\s+casa)\b", 3),
        (r"\b(luc[ei]\s+(?:del|della|in)\s+(?:salotto|cucina|camera|bagno|corridoio|garage)|accendi|spegni|riscaldamento|allarme\s+casa|contatore\s+elettrico|fotovoltaico|wifi\s+di\s+casa)\b", 2),
    ],
    "mail": [
        (r"\b(gmail|imap|smtp|casella\s+(?:di\s+)?posta|inoltra\s+(?:la\s+)?mail|bozza\s+(?:di\s+)?(?:mail|email)|scrivi\s+una\s+email|riassumi\s+le\s+mail|appuntament[oi]\s+in\s+agenda)\b", 3),
        (r"\b(email|e-mail|mail|posta\s+elettronica|calendario|riunione|meeting|call\s+con|bolletta\s+in\s+scadenza|scadenza\s+fiscale|promemoria\s+(?:appuntamento|riunione))\b", 2),
    ],
    "dev": [
        (r"\b(python|typescript|javascript|fastapi|react|sqlite|pytest|docker|git\s+(?:commit|branch|merge)|stacktrace|traceback|refactoring|api\s+rest|endpoint)\b", 2),
    ],
}


def persona_for_domain(domain: Optional[str]) -> str:
    """Restituisce l'id persona associato a un dominio (default se sconosciuto)."""
    d = (domain or "").strip().lower()
    return _DOMAIN_TO_PERSONA.get(d, "default")


_GENERIC_NAME_STOPWORDS = {
    "personal", "trainer", "assistente", "senior", "personale", "agenda", "predefinita",
}


def _dynamic_label_mentions() -> Dict[str, str]:
    """Mappa i nomi propri personalizzati (es. 'Marco') verso il relativo persona_id."""
    aliases: Dict[str, str] = {}
    try:
        import database
        overrides = database.list_persona_overrides()
    except Exception:
        return aliases
    for pid, ov in overrides.items():
        if pid not in PERSONAS:
            continue
        raw_lbl = str(ov.get("label") or "").strip().lower()
        if not raw_lbl:
            continue
        tokens = re.findall(r"[a-z0-9_-]{3,28}", raw_lbl)
        joined = re.sub(r"[^a-z0-9_-]+", "", raw_lbl)
        if joined and len(joined) >= 3:
            aliases.setdefault(joined, pid)
        for tok in tokens:
            if tok not in _GENERIC_NAME_STOPWORDS:
                aliases.setdefault(tok, pid)
    return aliases


def detect_explicit_agent_mentions(text: str) -> List[str]:
    """Riconosce tutte le menzioni esplicite `@agente` nello stesso messaggio, in ordine di apparizione."""
    if not text:
        return []
    custom_aliases = _dynamic_label_mentions()
    found: List[str] = []
    for m in re.finditer(r"(?:^|\s)@([a-zA-Z0-9_-]{2,28})\b", text):
        token = m.group(1).strip().lower()
        pid: Optional[str] = None
        if token in custom_aliases:
            pid = custom_aliases[token]
        elif token in _MENTION_ALIASES:
            pid = _MENTION_ALIASES[token]
        elif token in PERSONAS:
            pid = token
        if pid and pid not in found:
            found.append(pid)
    return found


def detect_explicit_agent_mention(text: str) -> Optional[str]:
    """Riconosce la prima menzione esplicita `@agente` (id fisso o nome proprio personalizzato)."""
    mentions = detect_explicit_agent_mentions(text)
    return mentions[0] if mentions else None


def merge_multi_agent_profiles(persona_ids: List[str]) -> Dict[str, Any]:
    """Fonde piu' profili agente taggati nello stesso messaggio in un profilo collaborativo."""
    clean_ids = [pid for pid in persona_ids if pid]
    if not clean_ids:
        return get_persona_profile("default")
    profiles = [get_persona_profile(pid) for pid in clean_ids]
    if len(profiles) == 1:
        return profiles[0]

    primary = dict(profiles[0])
    labels: List[str] = []
    read_domains: List[str] = []
    merged_tools: Optional[List[str]] = []
    prompt_sections: List[str] = []
    local_only = False
    auto_approve = True

    for prof in profiles:
        lbl = str(prof.get("label") or prof.get("id") or "")
        if lbl and lbl not in labels:
            labels.append(lbl)
        for d in (prof.get("read_domains") or []):
            if d not in read_domains:
                read_domains.append(d)
        tools = prof.get("allowed_tools")
        if tools is None:
            merged_tools = None
        elif merged_tools is not None:
            for t in tools:
                if t not in merged_tools:
                    merged_tools.append(t)
        if prof.get("local_only"):
            local_only = True
        if not prof.get("auto_approve_tools"):
            auto_approve = False
        p_txt = str(prof.get("prompt") or "").strip()
        if p_txt:
            prompt_sections.append(f"### Ruolo {lbl} (@{prof.get('id')})\n{p_txt}")

    collab_header = (
        f"[COLLABORAZIONE MULTI-AGENTE ATTIVA: {', '.join(labels)}]\n"
        "L'utente ha taggato piu' specialisti nello stesso messaggio. Integra le competenze e gli strumenti di tutti "
        "i ruoli coinvolti in un'unica risposta coordinata e coerente (puoi organizzare la risposta per sezione se utile)."
    )
    primary["label"] = " + ".join(labels)
    primary["read_domains"] = read_domains or ["global", "profile"]
    primary["allowed_tools"] = merged_tools
    primary["local_only"] = local_only
    primary["auto_approve_tools"] = auto_approve
    primary["prompt"] = collab_header + ("\n\n" + "\n\n".join(prompt_sections) if prompt_sections else "")
    return primary


def classify_domain_from_text(text: str) -> Tuple[str, int, str]:
    """Classifica rapidamente testo libero in un dominio personale (`global` se ambiguo/neutro)."""
    raw = (text or "").strip()
    if not raw:
        return ("global", 0, "")
    mentioned = detect_explicit_agent_mention(raw)
    if mentioned:
        dom = str(PERSONAS.get(mentioned, {}).get("domain") or "global")
        return (dom, 10, f"tag @{mentioned}")

    lower = raw.lower()
    scores: Dict[str, int] = {}
    for dom, rules in _DOMAIN_PATTERNS.items():
        total = 0
        for pattern, weight in rules:
            if re.search(pattern, lower):
                total += weight
        if total > 0:
            scores[dom] = total
    if not scores:
        return ("global", 0, "")

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best_dom, best_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0
    if best_score < 2 or (second_score >= best_score):
        return ("global", 0, "")
    return (best_dom, best_score, f"contesto {best_dom}")


def fallback_improve_prompt(
    *,
    name: str,
    description: str,
    raw_prompt: str,
    domain: str = "global",
    local_only: bool = False,
) -> str:
    """Miglioramento deterministico di riserva se nessun LLM e' raggiungibile."""
    clean_name = (name or "Agente").strip()
    clean_desc = (description or "").strip()
    clean_raw = (raw_prompt or "").strip()
    privacy_line = (
        "Elabora sempre i dati in locale e mantieni massima riservatezza sulle informazioni personali.\n"
        if local_only
        else ""
    )
    parts = [f"[PROFILO AGENTE: {clean_name.upper()} | DOMINIO: {domain}]"]
    if clean_desc:
        parts.append(f"Ruolo: {clean_desc}")
    if clean_raw:
        parts.append(f"Istruzioni specifiche:\n{clean_raw}")
    parts.append(
        privacy_line
        + "Regole operative:\n"
        "1. Basi ogni risposta su fatti, ricordi salvati nel dominio e documenti forniti dall'utente.\n"
        "2. Se un dato manca o non e' verificabile nei ricordi, dichiaralo chiaramente senza inventare.\n"
        "3. Rispondi in italiano chiaro, strutturato e orientato alla pratica."
    )
    return "\n\n".join(parts).strip()