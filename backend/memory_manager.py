"""
OmniLocal AI - Persistent Cross-Chat & Cross-Project Memory Engine
Ispirato a Mem0 (estrazione automatica + deduplica fatti) e Letta (Core Memory + Recall Cross-Session).
Funziona al 100% in locale su SQLite + llama-server con latenza zero sul TTFT.
"""

import json
import logging
import re
from typing import Any, Dict, List, Optional

import httpx

import database

logger = logging.getLogger("omnilocal.memory")

_STOPWORDS = {
    "della", "delle", "dello", "degli", "nella", "nelle", "nello", "negli",
    "sulla", "sulle", "sullo", "sugli", "come", "cosa", "quale", "quali",
    "quando", "dove", "perche", "perché", "anche", "allora", "quindi",
    "questo", "questa", "questi", "queste", "quello", "quella", "sono",
    "siamo", "essere", "avere", "fatto", "fare", "puoi", "vuoi", "voglio",
    "vorrei", "dimmi", "spiega", "ricordi", "ricorda", "che", "con", "per",
    "tra", "fra", "una", "uno", "gli", "loro", "mio", "mia", "tuo", "tua",
}


def _tokenize_query(text: str) -> set:
    return {
        t
        for t in re.findall(r"[a-z0-9àèéìòù]{3,}", (text or "").lower())
        if t not in _STOPWORDS
    }


def capture_explicit_memory_fast(
    user_message: str,
    conv_id: Optional[str] = None,
    project_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Cattura istantanea (<1ms) di istruzioni esplicite di memoria prima ancora che il modello risponda.
    Evita race condition se l'utente apre subito una nuova chat o un altro progetto 2 secondi dopo.
    """
    text = (user_message or "").strip()
    lower = text.lower()
    saved: List[str] = []
    deleted = 0

    if not text or len(text) < 4:
        return {"saved": saved, "deleted": deleted}

    # 1. Cancellazione esplicita ("dimentica ...", "cancella il ricordo di ...")
    m_forget = re.search(
        r"\b(?:dimentica|scorda|cancella(?:\s+dalla\s+memoria|\s+il\s+ricordo(?:\s+di)?)?|non\s+ricordare(?:\s+pi[uù])?)\s+(.{3,120})",
        text,
        re.IGNORECASE,
    )
    if m_forget and not re.search(r"\bse\s+(?:ti|lo)\b", lower):
        target = re.sub(r"^(?:che|il|la|lo|i|gli|le|di)\s+", "", m_forget.group(1).strip(" .!?\n\t"), flags=re.IGNORECASE)
        if len(target) >= 3:
            deleted = database.delete_memories_matching(target)
            return {"saved": saved, "deleted": deleted}

    # 2. Nome / identita' esplicita (ma NON ipotetica tipo "Se ti do un nome" o interrogativa "Come mi chiamo?")
    if "?" not in text and not re.match(r"^\s*(?:se\s+|come\s+|quale\s+|chi\s+)", lower):
        m_name = re.search(
            r"\b(?:mi\s+chiamo|il\s+mio\s+nome\s+[eè]|chiamami|sono)\s+([A-ZÀÈÉÌÒÙa-zàèéìòù][A-Za-zÀ-ÖØ-öø-ÿ0-9_\-]{1,32})\b",
            text,
            re.IGNORECASE,
        )
        if m_name:
            cand = m_name.group(1).strip(" .,!?")
            bad_cands = {
                "qui", "pronto", "nuovo", "stanco", "online", "offline", "un", "una", "il", "la",
                "lo", "su", "da", "in", "per", "molto", "troppo", "abbastanza", "tornato",
                "appena", "curioso", "sicuro", "convinto", "indeciso", "felice", "preoccupato",
            }
            if cand.lower() not in bad_cands and len(cand) >= 2:
                # Se usa "sono <nome>" accetta solo se maiuscolo o seguito da virgola/fine/ricorda
                used_sono = bool(re.search(rf"\bsono\s+{re.escape(cand)}\b", text, re.IGNORECASE)) and not re.search(
                    r"\b(?:mi\s+chiamo|il\s+mio\s+nome\s+[eè]|chiamami)\b", text, re.IGNORECASE
                )
                if not used_sono or (cand[0].isupper() and len(cand) <= 20):
                    fact = f"L'utente si chiama {cand}"
                    database.add_or_update_memory(
                        content=fact,
                        category="identity",
                        scope="global",
                        keywords=f"nome utente {cand.lower()} identita",
                        importance=5,
                        source_conv_id=conv_id,
                    )
                    saved.append(fact)

    # 3. Istruzioni dirette ("ricordati che ...", "tieni a mente ...", "memorizza ...", "preferisco ...")
    if "?" not in text:
        m_rem = re.search(
            r"\b(?:ricordati(?:\s+che|\s+sempre(?:\s+che)?)?|ricorda(?:\s+che|\s+sempre(?:\s+che)?)?|tieni\s+a\s+mente(?:\s+che)?|non\s+dimenticare(?:\s+che)?|memorizza(?:\s+che)?|salva\s+in\s+memoria(?:\s+che)?|annota(?:\s+che)?)\s+(.{4,260})",
            text,
            re.IGNORECASE,
        )
        if m_rem:
            raw_fact = m_rem.group(1).strip(" .!?\n\t")
            raw_fact = re.sub(r"^(?:che|di)\s+", "", raw_fact, flags=re.IGNORECASE).strip()
            if len(raw_fact) >= 4:
                is_pref = bool(re.search(r"\b(preferisc|rispond|stile|lingua|sempre|mai|usa\s+sempre)\b", raw_fact.lower()))
                cat = "preference" if is_pref else ("rule" if "sempre" in raw_fact.lower() or "mai" in raw_fact.lower() else "fact")
                fact_text = raw_fact[0].upper() + raw_fact[1:]
                database.add_or_update_memory(
                    content=fact_text,
                    category=cat,
                    scope="project" if (project_id and "questo progetto" in lower) else "global",
                    project_id=project_id if (project_id and "questo progetto" in lower) else None,
                    keywords=" ".join(sorted(_tokenize_query(fact_text))[:10]),
                    importance=5,
                    source_conv_id=conv_id,
                )
                saved.append(fact_text)

        m_pref = re.search(
            r"\b(?:preferisco\s+(?:che\s+)?|da\s+oggi\s+(?:usa|rispondi|scrivi)|rispondimi\s+sempre)\s+(.{5,200})",
            text,
            re.IGNORECASE,
        )
        if m_pref and not m_rem:
            pref_body = text.strip(" .!?\n\t")
            if len(pref_body) <= 220:
                database.add_or_update_memory(
                    content=pref_body[0].upper() + pref_body[1:],
                    category="preference",
                    scope="global",
                    keywords=" ".join(sorted(_tokenize_query(pref_body))[:10]),
                    importance=4,
                    source_conv_id=conv_id,
                )
                saved.append(pref_body)

    return {"saved": saved, "deleted": deleted}


def build_memory_context(
    query: str,
    conv_id: Optional[str] = None,
    project_id: Optional[str] = None,
    web_focus: bool = False,
    max_facts: int = 24,
    max_summaries: int = 5,
) -> str:
    """
    Costruisce il blocco di memoria persistente cross-chat & cross-progetto in <2ms.
    - Include SEMPRE i fatti Core (identità, preferenze, regole permanenti, importanza >= 4).
    - Classifica gli altri fatti (anche provenienti da altri progetti e altre chat) per pertinenza con la query.
    - Include i riassunti delle sessioni recenti tra tutte le chat e tutti i progetti (salvo in web_focus puro).
    """
    all_memories = database.list_memories(limit=300)
    summaries = [] if web_focus else database.list_recent_conversation_summaries(exclude_conv_id=conv_id, limit=max_summaries)

    if not all_memories and not summaries:
        return ""

    q_tokens = _tokenize_query(query)
    asks_cross_recall = bool(
        re.search(
            r"\b(ricordi|ricorda|altra chat|altre chat|altro progetto|altri progetti|ieri|prima|avevo detto|abbiamo fatto|di cosa|parlavamo|tutto quello che|sai di me|mi chiamo)\b",
            (query or "").lower(),
        )
    )

    core_items: List[Dict[str, Any]] = []
    ranked_items: List[tuple] = []

    for idx, mem in enumerate(all_memories):
        cat = (mem.get("category") or "fact").lower()
        imp = int(mem.get("importance") or 3)
        scope = mem.get("scope") or "global"
        mem_proj = mem.get("project_id")

        if web_focus and cat in ("project", "episode") and imp < 5:
            # In ricerche web/news esterne evita rumore tecnico locale salvo identità/preferenze
            m_tokens = _tokenize_query(f"{mem.get('content', '')} {mem.get('keywords', '')}")
            if not (q_tokens & m_tokens):
                continue

        is_core = (cat in ("identity", "preference", "rule") and imp >= 4) or (imp >= 5 and scope == "global")
        if is_core:
            core_items.append(mem)
            continue

        m_tokens = _tokenize_query(f"{mem.get('content', '')} {mem.get('keywords', '')} {mem.get('project_name') or ''}")
        overlap = len(q_tokens & m_tokens) if q_tokens else 0
        proj_bonus = 2.5 if (project_id and mem_proj == project_id) else 0.0
        recency_bonus = max(0.0, 1.5 - (idx * 0.02))
        recall_bonus = 1.5 if asks_cross_recall else 0.0
        score = (overlap * 3.0) + imp + proj_bonus + recency_bonus + recall_bonus
        ranked_items.append((score, mem))

    ranked_items.sort(key=lambda pair: pair[0], reverse=True)
    selected_core = core_items[:12]
    remaining_budget = max(0, max_facts - len(selected_core))
    selected_extra = [m for _, m in ranked_items[:remaining_budget]]

    if not selected_core and not selected_extra and not summaries:
        return ""

    lines: List[str] = [
        "\n\n[MEMORIA PERSISTENTE GLOBALE (ATTIVA TRA TUTTE LE CHAT E TUTTI I PROGETTI)]",
        "Usa questi fatti e ricordi reali delle sessioni passate come conoscenza acquisita (senza ripetere meccanicamente la lista se non richiesto):",
    ]

    if selected_core:
        lines.append("• Profilo Utente, Identita' & Regole Permanenti:")
        for m in selected_core:
            tag = f"[Progetto: {m['project_name']}] " if m.get("project_name") else ""
            lines.append(f"  - {tag}{m['content']}")

    if selected_extra:
        lines.append("• Conoscenze Salvate (Cross-Chat & Cross-Progetto):")
        for m in selected_extra:
            tag = f"[{m['project_name']}] " if m.get("project_name") else ""
            lines.append(f"  - {tag}{m['content']}")

    if summaries:
        lines.append("• Riassunto Sessioni Recenti (Altre Chat e Progetti):")
        for s in summaries:
            proj_lbl = f"Progetto '{s['project_name']}'" if s.get("project_name") else f"Chat '{s.get('title')}'"
            lines.append(f"  - {proj_lbl}: {s['summary']}")

    return "\n".join(lines)


def _strip_json_fences(raw: str) -> str:
    text = (raw or "").strip()
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    m = re.search(r"\{.*\}", text, flags=re.DOTALL)
    return m.group(0) if m else text


async def extract_and_store_memories_async(
    conv_id: str,
    conv_title: str,
    project_id: Optional[str],
    project_name: Optional[str],
    user_message: str,
    assistant_message: str,
    server_url: str,
    model_id: str,
):
    """
    Estrazione automatica asincrona stile Mem0 eseguita DOPO la fine dello streaming SSE.
    Estrae fatti durevoli (identità, preferenze, hardware, scelte tecniche, obiettivi cross-progetto)
    e aggiorna il riassunto della conversazione corrente per la continuità tra chat e progetti.
    """
    u_txt = (user_message or "").strip()
    a_txt = (assistant_message or "").strip()
    if len(u_txt) < 4 or (len(u_txt) < 16 and re.match(r"^(ciao|hola|salve|ok|grazie|bene|perfetto|si|no)[\s!?.]*$", u_txt.lower())):
        return

    # Evita di estrarre memoria da errori di connessione temporanei
    if "⚠️" in a_txt and ("errore connessione" in a_txt.lower() or "non pronto" in a_txt.lower()):
        return

    existing_preview = [
        f"[{m['category']}] {m['content']}"
        for m in database.list_memories(limit=25)
    ]
    existing_block = "\n".join(existing_preview) if existing_preview else "(nessuno)"
    proj_hint = f"Progetto attivo: '{project_name}' (id={project_id})" if project_id else "Chat generale (nessun progetto)"

    prompt = (
        "Sei il modulo di Memoria Persistente di OmniLocal AI (stile Mem0).\n"
        "Analizza SOLO questo turno di conversazione ed estrai esclusivamente fatti DUREVOLI utili nelle chat e nei progetti futuri:\n"
        "- Identità utente (nome, ruolo, lingue, dispositivi, sistema, GPU, percorsi/progetti principali)\n"
        "- Preferenze e regole di lavoro (stile risposte, convenzioni, porte, stack preferiti)\n"
        "- Decisioni architetturali o scoperte importanti di un progetto (NON errori transitori o prezzi/notizie volatili di crypto/news)\n"
        f"\nContesto sessione: {proj_hint} | Titolo chat: {conv_title}\n"
        f"Ricordi già in memoria (non duplicare identici):\n{existing_block}\n\n"
        f"MESSAGGIO UTENTE:\n{u_txt[:1500]}\n\n"
        f"RISPOSTA ASSISTENTE:\n{a_txt[:1800]}\n\n"
        "Rispondi ESCLUSIVAMENTE con un JSON valido con questa struttura esatta:\n"
        "{\n"
        '  "facts": [\n'
        '    {"content": "Fatto sintetico in italiano", "category": "identity|preference|project|fact|rule", "scope": "global|project", "importance": 1-5, "keywords": "parole chiave"}\n'
        "  ],\n"
        '  "forget": ["eventuali concetti che l\'utente ha chiesto di dimenticare"],\n'
        '  "session_summary": "1 frase concisa (max 25 parole) sullo stato attuale di questa chat/progetto"\n'
        "}\n"
        "Se non ci sono fatti nuovi durevoli, usa \"facts\": []."
    )

    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(
                f"{server_url}/v1/chat/completions",
                json={
                    "model": model_id or "local-model",
                    "messages": [
                        {"role": "system", "content": "Restituisci solo JSON valido, nessun testo extra."},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.1,
                    "max_tokens": 450,
                    "reasoning_effort": "none",
                    "chat_template_kwargs": {"preserve_thinking": False},
                },
            )
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code}")
        raw_content = resp.json()["choices"][0]["message"].get("content", "")
        parsed = json.loads(_strip_json_fences(raw_content))

        for fg in parsed.get("forget") or []:
            if isinstance(fg, str) and len(fg.strip()) >= 3:
                database.delete_memories_matching(fg.strip())

        for item in parsed.get("facts") or []:
            if not isinstance(item, dict):
                continue
            fact_txt = str(item.get("content") or "").strip()
            if len(fact_txt) < 6:
                continue
            # Evita di memorizzare quotazioni crypto/meteo effimere
            if re.search(r"(\$\d|\€\d|bitcoin oggi|prezzo attuale|variazione 24)", fact_txt.lower()):
                continue
            raw_scope = str(item.get("scope") or "global").lower()
            scope = "project" if (raw_scope == "project" and project_id) else "global"
            database.add_or_update_memory(
                content=fact_txt,
                category=str(item.get("category") or "fact"),
                scope=scope,
                project_id=project_id if scope == "project" else None,
                keywords=str(item.get("keywords") or ""),
                importance=int(item.get("importance") or 3),
                source_conv_id=conv_id,
            )

        summary = str(parsed.get("session_summary") or "").strip()
        if summary:
            database.upsert_conversation_summary(
                conversation_id=conv_id,
                summary=summary,
                title=conv_title,
                project_id=project_id,
            )
    except Exception as e:
        logger.debug(f"Background memory extraction fallback: {e}")
        # Fallback deterministico leggero per riassunto cross-sessione
        if len(u_txt) >= 18 and not re.search(r"\b(btc|bitcoin|meteo|prezzo oggi)\b", u_txt.lower()):
            fallback_sum = f"Richiesta: {u_txt[:110].replace(chr(10), ' ')}"
            database.upsert_conversation_summary(
                conversation_id=conv_id,
                summary=fallback_sum,
                title=conv_title,
                project_id=project_id,
            )
