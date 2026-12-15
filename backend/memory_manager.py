"""
OmniLocal AI - Persistent Semantic Cross-Chat & Cross-Project Memory Engine
Combina:
  1. Mem0-style: estrazione automatica asincrona + deduplica + Vector Embeddings locali in SQLite (`bge-small-en-v1.5` CPU + NumPy multilingua)
  2. Cognee-style light: auto-indicizzazione architetturale cross-progetto (`Mappa Progetto`) consultabile da qualsiasi chat
  3. Letta-style: Core Memory sempre attiva + Recall/Search semantico tra chat e progetti
100% locale, zero Docker/Neo4j/Qdrant esterni, 0 MB VRAM GPU usati per gli embeddings.
"""

import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
import numpy as np

import database
from ml_client import ml_client

logger = logging.getLogger("omnilocal.memory")

EMBED_DIM = 384
EMBED_MODEL_TAG = "bge-small-en-v1.5"

_STOPWORDS = {
    "della", "delle", "dello", "degli", "nella", "nelle", "nello", "negli",
    "sulla", "sulle", "sullo", "sugli", "come", "cosa", "quale", "quali",
    "quando", "dove", "perche", "perché", "anche", "allora", "quindi",
    "questo", "questa", "questi", "queste", "quello", "quella", "sono",
    "siamo", "essere", "avere", "fatto", "fare", "puoi", "vuoi", "voglio",
    "vorrei", "dimmi", "spiega", "ricordi", "ricorda", "che", "con", "per",
    "tra", "fra", "una", "uno", "gli", "loro", "mio", "mia", "tuo", "tua",
}

# Cluster semantici bilingui IT<->EN per richiamo affidabile su sinonimi e concetti tecnici
_CONCEPT_CLUSTERS = [
    ("auth", {"login", "accesso", "autenticazione", "auth", "jwt", "oauth", "token", "password", "credenziali", "sessione", "permessi"}),
    ("net", {"rete", "network", "porta", "porte", "port", "tailscale", "funnel", "ip", "lan", "firewall", "http", "https", "server", "api", "endpoint", "tunnel"}),
    ("db", {"database", "sqlite", "postgres", "postgresql", "sql", "tabella", "tabelle", "archivio", "storage", "persistenza", "dati", "query"}),
    ("ui", {"interfaccia", "frontend", "react", "vite", "tailwind", "schermata", "bottone", "pulsante", "css", "tema", "dark", "mobile", "apk", "android"}),
    ("gpu", {"gpu", "vram", "cuda", "nvidia", "tesla", "v100", "modello", "gguf", "llama", "quant", "contesto", "context", "token", "velocita", "tok", "dflash"}),
    ("sec", {"sicurezza", "security", "audit", "vulnerabilita", "rischio", "esposto", "esposizione", "criticita", "smb", "rdp", "ssl", "tls"}),
    ("media", {"immagine", "immagini", "foto", "genera", "flux", "krea", "diffusion", "galleria", "vision", "mmproj"}),
    ("mem", {"memoria", "ricordo", "ricordi", "preferenza", "identita", "regola", "progetto", "architettura", "mappa"}),
    ("code", {"codice", "python", "fastapi", "uvicorn", "typescript", "javascript", "flutter", "rust", "bug", "errore", "fix", "build", "git"}),
]


def _tokenize_query(text: str) -> set:
    return {
        t
        for t in re.findall(r"[a-z0-9àèéìòù]{3,}", (text or "").lower())
        if t not in _STOPWORDS
    }


def _fast_multilingual_vec(text: str) -> np.ndarray:
    """
    Vettore semantico ibrido 384-dim in NumPy puro (<0.2ms, zero dipendenze GPU):
    combina parole, radici, n-grammi di caratteri e cluster di sinonimi IT<->EN.
    """
    vec = np.zeros(EMBED_DIM, dtype=np.float32)
    clean = re.sub(r"[^a-z0-9àèéìòù_\-\./ ]+", " ", (text or "").lower()).strip()
    if not clean:
        return vec

    words = [w for w in clean.split() if len(w) >= 2 and w not in _STOPWORDS]
    for w in words:
        h_word = zlib.crc32(f"w:{w}".encode("utf-8")) % EMBED_DIM
        vec[h_word] += 2.0
        if len(w) >= 5:
            h_stem = zlib.crc32(f"s:{w[:5]}".encode("utf-8")) % EMBED_DIM
            vec[h_stem] += 1.4
        # Cluster semantici bilingui
        for cname, cwords in _CONCEPT_CLUSTERS:
            if w in cwords or any(w.startswith(cw[:5]) for cw in cwords if len(cw) >= 5):
                h_c = zlib.crc32(f"c:{cname}".encode("utf-8")) % EMBED_DIM
                vec[h_c] += 2.4
        # Char 3-grams per robustezza morfologica
        if len(w) >= 4:
            padded = f"<{w}>"
            for i in range(len(padded) - 2):
                g = padded[i:i + 3]
                h_g = zlib.crc32(f"g:{g}".encode("utf-8")) % EMBED_DIM
                vec[h_g] += 0.35

    norm = float(np.linalg.norm(vec))
    if norm > 1e-8:
        vec /= norm
    return vec


class _NeuralEmbedClient:
    """Wrapper su ml_client unificato (zero processi Python duplicati)."""

    def start_background(self):
        ml_client.start_background(on_ready=lambda: backfill_missing_embeddings())

    @property
    def is_ready(self) -> bool:
        return ml_client.embed_ready

    def encode_batch(self, texts: List[str]) -> Optional[List[bytes]]:
        if not texts or not self.is_ready:
            return None
        try:
            res = ml_client.request({"op": "embed", "texts": texts})
            vecs = res.get("vectors")
            if not isinstance(vecs, list) or len(vecs) != len(texts):
                return None
            return [np.asarray(v, dtype=np.float32).tobytes() for v in vecs]
        except Exception as e:
            logger.warning(f"Errore embedder unificato ({e}), passo a fallback NumPy.")
            return None


_EMBEDDER = _NeuralEmbedClient()


def get_embedding_status() -> Dict[str, Any]:
    return {
        "neural_ready": _EMBEDDER.is_ready,
        "neural_model": EMBED_MODEL_TAG if _EMBEDDER.is_ready else "numpy-multilingual-hybrid",
        "dim": EMBED_DIM,
    }


def _compute_embedding_blob(text: str) -> Tuple[bytes, str]:
    """Restituisce (bytes float32 384d, embed_model_tag) senza mai bloccare."""
    if _EMBEDDER.is_ready:
        batch = _EMBEDDER.encode_batch([text])
        if batch:
            return batch[0], EMBED_MODEL_TAG
    return _fast_multilingual_vec(text).tobytes(), "numpy-hybrid-384"


def _mirror_memory_v2(
    item: Dict[str, Any],
    confidence: float = 0.85,
    source_type: str = "explicit",
    owner_id: str = "default",
    domain: str = "global",
) -> None:
    """Fase E: doppia scrittura del ricordo v1 appena salvato nella v2.

    Stesso ``public_id`` dell'id v1, embedding E5 se disponibile (altrimenti
    backfill pigro al primo uso live). Errori solo loggati: il salvataggio v1
    e' gia' riuscito e non deve esserne compromesso.
    """
    try:
        settings = database.get_settings() or {}
        if (str(settings.get("memory_v2_shadow", "on")).lower() == "off"
                and str(settings.get("memory_v2_live", "off")).lower() != "on"):
            return
        pid = str(item.get("id") or "")
        if not pid or not (item.get("content") or "").strip():
            return
        import memory_v2

        scope_type = "project" if (item.get("scope") == "project" and item.get("project_id")) else "global"
        category = str(item.get("category") or "fact").lower()
        clean_domain = (domain or "global").strip().lower() or "global"
        sensitivity = (
            "sensitive"
            if clean_domain in ("health", "mail")
            else ("personal" if clean_domain in ("fitness", "home", "profile") else "normal")
        )
        with database.get_connection() as conn:
            memory_v2.ensure_memory_v2_schema(conn)
            existing = memory_v2.get_memory_v2(conn, pid)
            if (existing
                    and " ".join(str(existing.get("content") or "").split()) == " ".join(str(item["content"]).split())
                    and int(existing.get("importance") or 3) == int(item.get("importance") or 3)
                    and str(existing.get("keywords") or "") == str(item.get("keywords") or "")
                    and str(existing.get("domain") or "global") == clean_domain):
                return
            if existing:
                memory_v2.delete_memory_v2(conn, pid, hard=True, actor="mirror")
            memory_v2.create_memory_v2(
                conn,
                item["content"],
                public_id=pid,
                layer=memory_v2._layer_for_v1_category(category, scope_type),
                category=category,
                scope_type=scope_type,
                project_id=item.get("project_id"),
                owner_id=(owner_id or "default").strip() or "default",
                domain=clean_domain,
                keywords=item.get("keywords") or "",
                importance=int(item.get("importance") or 3),
                confidence=confidence,
                status="active",
                source_type=source_type,
                source_conv_id=item.get("source_conv_id"),
                sensitivity=sensitivity,
                embedder=_get_v2_embedder(),
                actor="mirror",
                deduplicate=False,
            )
    except Exception as e:
        logger.warning("mirror v2 fallito (ignorato): %s", e)


def store_memory(
    content: str,
    category: str = "fact",
    scope: str = "global",
    project_id: Optional[str] = None,
    keywords: str = "",
    importance: int = 3,
    source_conv_id: Optional[str] = None,
    v2_confidence: float = 0.85,
    v2_source_type: str = "explicit",
    owner_id: str = "default",
    domain: str = "global",
) -> Dict[str, Any]:
    """Salva o aggiorna un ricordo calcolando subito il vettore semantico locale.

    Fase E: dopo il salvataggio v1, il ricordo viene specchiato nella v2
    (stesso id) con confidenza/sorgente dichiarate dal chiamante: esplicito
    dall'utente = 0.85/`explicit`, estratto automaticamente = 0.65/`inferred`.
    """
    embed_input = f"{content} {keywords}".strip()
    emb_bytes, emb_tag = _compute_embedding_blob(embed_input)
    item = database.add_or_update_memory(
        content=content,
        category=category,
        scope=scope,
        project_id=project_id,
        keywords=keywords,
        importance=importance,
        source_conv_id=source_conv_id,
        embedding=emb_bytes,
        embed_model=emb_tag,
    )
    _mirror_memory_v2(
        item,
        confidence=v2_confidence,
        source_type=v2_source_type,
        owner_id=owner_id,
        domain=domain,
    )
    return item


def list_v2_candidates(limit: int = 100) -> List[Dict[str, Any]]:
    """Fase E (UI candidati): ricordi v2 in attesa (candidate/rejected)."""
    import memory_v2

    with database.get_connection() as conn:
        memory_v2.ensure_memory_v2_schema(conn)
        rows = conn.execute(
            """
            SELECT public_id, layer, category, scope_type, project_id, agent_id,
                   subject, content, keywords, importance, confidence, status,
                   source_type, source_conv_id, sensitivity, created_at, updated_at
            FROM memory_items
            WHERE status IN ('candidate', 'rejected')
            ORDER BY updated_at DESC LIMIT ?
            """,
            (int(limit),),
        ).fetchall()
        out = []
        for r in rows:
            out.append({k: r[k] for k in r.keys()})
        return out


def get_v2_history(public_id: str, limit: int = 100) -> List[Dict[str, Any]]:
    """Fase E (storia): eventi di audit v2 per un ricordo."""
    import memory_v2

    with database.get_connection() as conn:
        memory_v2.ensure_memory_v2_schema(conn)
        item = memory_v2.get_memory_v2(conn, public_id)
        if not item:
            return []
        rows = conn.execute(
            """
            SELECT e.event_type, e.actor, e.before_json, e.after_json, e.created_at
            FROM memory_events e JOIN memory_items m ON m.id = e.memory_id
            WHERE m.public_id = ? ORDER BY e.id DESC LIMIT ?
            """,
            (public_id, int(limit)),
        ).fetchall()
        return [{k: r[k] for k in r.keys()} for r in rows]


def backfill_missing_embeddings(limit: int = 120) -> int:
    """Aggiorna in background i ricordi che non hanno ancora il vettore bge-small-en-v1.5."""
    if not _EMBEDDER.is_ready:
        return 0
    rows = database.list_memories_needing_embedding(EMBED_MODEL_TAG, limit=limit)
    if not rows:
        return 0
    texts = [f"{r['content']} {r.get('keywords') or ''}".strip() for r in rows]
    updated = 0
    for start in range(0, len(rows), 16):
        chunk_rows = rows[start:start + 16]
        chunk_texts = texts[start:start + 16]
        vecs = _EMBEDDER.encode_batch(chunk_texts)
        if not vecs:
            break
        for r, vb in zip(chunk_rows, vecs):
            database.update_memory_embedding(r["id"], vb, EMBED_MODEL_TAG)
            updated += 1
    if updated:
        logger.info(f"Backfill semantico completato su {updated} ricordi ({EMBED_MODEL_TAG}).")
    return updated


def index_all_projects_to_memory(force_scan: bool = False) -> Dict[str, Any]:
    """
    Cognee-style light Cross-Project Indexer:
    indicizza architettura, stack e moduli chiave di TUTTI i progetti in `memories`
    con scope='global', rendendoli interrogabili da qualsiasi chat o altro progetto.
    """
    import projects_manager

    try:
        projects = projects_manager.scan_and_sync_projects() if force_scan else database.list_db_projects()
        if not projects:
            projects = projects_manager.scan_and_sync_projects()
    except Exception as e:
        logger.warning(f"Errore lettura progetti per indicizzazione memoria: {e}")
        projects = database.list_db_projects()

    indexed = 0
    for p in projects:
        p_id = p.get("id")
        p_name = p.get("name") or "Progetto"
        p_path = p.get("path") or ""
        stack = p.get("tech_stack") or []
        desc = (p.get("description") or "").strip()

        key_modules: List[str] = []
        git_note = ""
        folder = Path(p_path) if p_path else None
        if folder and folder.is_dir():
            try:
                for entry in sorted(folder.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
                    if entry.name.startswith(".") or entry.name in projects_manager.IGNORED_DIRS:
                        continue
                    if entry.is_dir():
                        key_modules.append(f"{entry.name}/")
                        for sub in sorted(entry.iterdir(), key=lambda x: x.name.lower())[:5]:
                            if sub.is_file() and sub.suffix.lower() in (".py", ".ts", ".tsx", ".js", ".dart", ".rs", ".go", ".md"):
                                key_modules.append(f"{entry.name}/{sub.name}")
                    elif entry.suffix.lower() in (".py", ".ts", ".tsx", ".js", ".json", ".md", ".yaml", ".yml", ".toml"):
                        key_modules.append(entry.name)
                    if len(key_modules) >= 14:
                        break
            except Exception:
                pass
            git = projects_manager.get_git_details(folder)
            if git and git.get("branch"):
                git_note = f", branch={git['branch']}"

        parts = [f"Mappa Progetto '{p_name}' ({p_path}): stack=[{', '.join(stack)}]"]
        if key_modules:
            parts.append(f"moduli=[{', '.join(key_modules[:12])}]")
        if desc:
            parts.append(f"desc='{desc[:160]}'")
        content = ", ".join(parts) + git_note

        kw = " ".join(
            [p_name]
            + [str(s) for s in stack]
            + [m.replace("/", " ") for m in key_modules[:8]]
            + sorted(_tokenize_query(desc))[:6]
        )
        store_memory(
            content=content,
            category="project",
            scope="global",
            project_id=p_id,
            keywords=kw[:220],
            importance=4,
        )
        indexed += 1

    return {"indexed_projects": indexed}


def startup_memory_services():
    """Avvia indicizzazione cross-progetto senza bloccare FastAPI o caricare PyTorch all'avvio."""

    def _init_projects():
        time.sleep(1.5)
        try:
            res = index_all_projects_to_memory(force_scan=False)
            logger.info(f"Indicizzazione cross-progetto iniziale: {res}")
        except Exception as e:
            logger.warning(f"Errore indicizzazione progetti iniziale: {e}")

    threading.Thread(target=_init_projects, daemon=True).start()


def resolve_memory_domain(text: str, fallback_domain: str = "global") -> str:
    """Determina il dominio in cui salvare un ricordo: `@tag` esplicito > dominio attivo > auto-classificazione."""
    import personas as personas_mod

    mentioned = personas_mod.detect_explicit_agent_mention(text or "")
    if mentioned:
        return str(personas_mod.get_persona_profile(mentioned).get("domain") or "global")

    fb = (fallback_domain or "global").strip().lower() or "global"
    if fb not in ("global", "profile"):
        return fb

    auto_dom, score, _ = personas_mod.classify_domain_from_text(text or "")
    if score >= 2 and auto_dom != "global":
        return auto_dom
    return fb


def detect_cross_domain_memory_handoff(
    query: str,
    *,
    owner_id: str = "default",
    candidate_domains: Tuple[str, ...] = ("health", "fitness", "home", "mail"),
) -> Optional[Dict[str, Any]]:
    """Cerca nei domini personali se la domanda in chat generica intercetta un ricordo di dominio."""
    q = (query or "").strip()
    if len(q) < 4:
        return None
    try:
        import memory_v2
        import personas as personas_mod

        q_tokens = _tokenize_query(q)
        emb = _V2_EMBEDDER  # usa solo se gia' caldo in memoria per latenza < 5ms
        with database.get_connection() as conn:
            memory_v2.ensure_memory_v2_schema(conn)
            hits = memory_v2.search_memory_v2(
                conn,
                q,
                mode="chat",
                owner_id=owner_id,
                domains=list(candidate_domains),
                include_all_projects=True,
                limit=6,
                record_access=False,
                embedder=emb,
            )
            # Se E5 e' freddo/assente e FTS non ha trovato, fallback leggero su overlap token per i ricordi personali
            if not hits and q_tokens:
                rows = conn.execute(
                    f"""
                    SELECT public_id, domain, content, keywords, importance
                    FROM memory_items
                    WHERE status = 'active' AND owner_id = ?
                      AND domain IN ({','.join('?' for _ in candidate_domains)})
                    ORDER BY updated_at DESC LIMIT 80
                    """,
                    (owner_id, *candidate_domains),
                ).fetchall()
                fallback_hits = []
                for r in rows:
                    txt = f"{r['content']} {r['keywords'] or ''}"
                    m_toks = _tokenize_query(txt)
                    overlap = len(q_tokens & m_toks)
                    if overlap >= 1:
                        fallback_hits.append({
                            "public_id": r["public_id"],
                            "domain": r["domain"],
                            "content": r["content"],
                            "score": float(overlap) + (int(r["importance"] or 3) * 0.1),
                            "overlap": overlap,
                        })
                if fallback_hits:
                    fallback_hits.sort(key=lambda x: x["score"], reverse=True)
                    top = fallback_hits[0]
                    dom = str(top.get("domain") or "global")
                    if dom in candidate_domains:
                        return {
                            "domain": dom,
                            "persona_id": personas_mod.persona_for_domain(dom),
                            "score": top["score"],
                            "reason": f"ricordo {dom}",
                            "content_preview": str(top.get("content") or "")[:90],
                        }
                return None

        if not hits:
            return None
        domain_scores: Dict[str, float] = {}
        top_by_domain: Dict[str, Dict[str, Any]] = {}
        for h in hits:
            dom = str(h.get("domain") or "global")
            if dom not in candidate_domains:
                continue
            txt_toks = _tokenize_query(f"{h.get('content', '')} {h.get('keywords', '')}")
            overlap = len(q_tokens & txt_toks) if q_tokens else 0
            adm = h.get("admission") or {}
            fts_rank = float(adm.get("fts") or 0.0)
            vec_sim = float(adm.get("vector") or 0.0)
            if overlap == 0 and fts_rank <= 0.0 and vec_sim < 0.80:
                continue
            w = float(h.get("score") or 0.0) + (overlap * 0.45) + (fts_rank * 0.5)
            domain_scores[dom] = domain_scores.get(dom, 0.0) + w
            if dom not in top_by_domain:
                top_by_domain[dom] = h
        if not domain_scores:
            return None
        best_dom, best_score = max(domain_scores.items(), key=lambda kv: kv[1])
        return {
            "domain": best_dom,
            "persona_id": personas_mod.persona_for_domain(best_dom),
            "score": round(best_score, 3),
            "reason": f"ricordo {best_dom}",
            "content_preview": str((top_by_domain[best_dom] or {}).get("content") or "")[:90],
        }
    except Exception as e:
        logger.debug("detect_cross_domain_memory_handoff ignorato: %s", e)
        return None


def capture_explicit_memory_fast(
    user_message: str,
    conv_id: Optional[str] = None,
    project_id: Optional[str] = None,
    owner_id: str = "default",
    domain: str = "global",
) -> Dict[str, Any]:
    """
    Cattura istantanea (<1ms) di istruzioni esplicite di memoria prima ancora che il modello risponda.
    """
    text = (user_message or "").strip()
    lower = text.lower()
    saved: List[str] = []
    deleted = 0

    if not text or len(text) < 4:
        return {"saved": saved, "deleted": deleted}

    # 1. Cancellazione esplicita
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

    # 2. Nome / identita' esplicita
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
                used_sono = bool(re.search(rf"\bsono\s+{re.escape(cand)}\b", text, re.IGNORECASE)) and not re.search(
                    r"\b(?:mi\s+chiamo|il\s+mio\s+nome\s+[eè]|chiamami)\b", text, re.IGNORECASE
                )
                if not used_sono or (cand[0].isupper() and len(cand) <= 20):
                    fact = f"L'utente si chiama {cand}"
                    store_memory(
                        content=fact,
                        category="identity",
                        scope="global",
                        keywords=f"nome utente {cand.lower()} identita",
                        importance=5,
                        source_conv_id=conv_id,
                        owner_id=owner_id,
                        domain="profile",
                    )
                    saved.append(fact)

        # Nome assegnato dall'utente all'assistente AI (es. "ti chiami Nova", "da oggi il tuo nome è Jarvis")
        m_bot_name = re.search(
            r"\b(?:da\s+oggi\s+)?(?:ti\s+chiami|il\s+tuo\s+nome\s+(?:[eè]|sar[aà])|ti\s+chiamer[oò]|chiamati|chiamarti)\s+([A-Za-zÀ-ÖØ-öø-ÿ0-9_-]{2,28})\b",
            text,
            re.IGNORECASE,
        )
        if m_bot_name:
            bot_cand = m_bot_name.group(1).strip(" .,!?")
            bad_bot = {
                "come", "cosi", "così", "anche", "sempre", "ancora", "solo", "non", "però",
                "assistente", "ai", "cosa", "quale", "nome", "bene", "male", "tu", "poi",
            }
            if bot_cand.lower() not in bad_bot:
                database.delete_memories_matching("L'assistente AI si chiama")
                bot_fact = f"L'assistente AI si chiama {bot_cand}"
                store_memory(
                    content=bot_fact,
                    category="identity",
                    scope="global",
                    keywords=f"nome assistente identita {bot_cand.lower()}",
                    importance=5,
                    source_conv_id=conv_id,
                )
                saved.append(bot_fact)

    # 3. Istruzioni dirette o `@agente <fatto>`
    is_question = "?" in text or bool(re.match(r"^\s*(?:chi|come|cosa|quale|quando|quanto|dove|perch[eé])\b", lower))
    if not is_question:
        m_rem = re.search(
            r"\b(?:ricordati(?:\s+che|\s+sempre(?:\s+che)?)?|ricorda(?:\s+che|\s+sempre(?:\s+che)?)?|tieni\s+a\s+mente(?:\s+che)?|non\s+dimenticare(?:\s+che)?|memorizza(?:\s+che)?|salva\s+in\s+memoria(?:\s+che)?|annota(?:\s+che)?)\s+(.{4,260})",
            text,
            re.IGNORECASE,
        )
        m_tag_fact = None
        if not m_rem:
            # Tag generico a qualsiasi agente/persona nota (id fisso, alias o nome
            # proprio personalizzato tipo @TheRock / @therock): la risoluzione
            # passa da detect_explicit_agent_mention, non da una lista fissa.
            import personas as _personas_mod

            if _personas_mod.detect_explicit_agent_mention(text):
                m_tag_fact = re.match(
                    r"^\s*@[a-zA-Z0-9_-]{2,28}\b[\s,:;-]+(.{6,260})$",
                    text,
                    re.IGNORECASE,
                )
        if m_rem or m_tag_fact:
            raw_fact = (m_rem.group(1) if m_rem else m_tag_fact.group(1)).strip(" .!?\n\t")
            raw_fact = re.sub(r"^(?:che|di)\s+", "", raw_fact, flags=re.IGNORECASE).strip()
            # Evita di salvare richieste di azione/comando taggate (es. "@casa accendi la luce")
            is_imperative_cmd = bool(
                m_tag_fact
                and re.match(r"^(?:dimmi|spiega|calcola|trova|cerca|riassumi|accendi|spegni|apri|chiudi|scrivi|prepara|controlla|fammi|crea)\b", raw_fact.lower())
            )
            if len(raw_fact) >= 4 and not is_imperative_cmd:
                is_pref = bool(re.search(r"\b(preferisc|rispond|stile|lingua|sempre|mai|usa\s+sempre)\b", raw_fact.lower()))
                cat = "preference" if is_pref else ("rule" if "sempre" in raw_fact.lower() or "mai" in raw_fact.lower() else "fact")
                fact_text = raw_fact[0].upper() + raw_fact[1:]
                target_domain = resolve_memory_domain(f"{text} {fact_text}", fallback_domain=domain)
                store_memory(
                    content=fact_text,
                    category=cat,
                    scope="project" if (project_id and "questo progetto" in lower) else "global",
                    project_id=project_id if (project_id and "questo progetto" in lower) else None,
                    keywords=" ".join(sorted(_tokenize_query(fact_text))[:10]),
                    importance=5,
                    source_conv_id=conv_id,
                    owner_id=owner_id,
                    domain=target_domain,
                )
                saved.append(fact_text)

        m_pref = re.search(
            r"\b(?:preferisco\s+(?:che\s+)?|da\s+oggi\s+(?:usa|rispondi|scrivi)|rispondimi\s+sempre)\s+(.{5,200})",
            text,
            re.IGNORECASE,
        )
        if m_pref and not m_rem and not m_tag_fact:
            pref_body = text.strip(" .!?\n\t")
            if len(pref_body) <= 220:
                store_memory(
                    content=pref_body[0].upper() + pref_body[1:],
                    category="preference",
                    scope="global",
                    keywords=" ".join(sorted(_tokenize_query(pref_body))[:10]),
                    importance=4,
                    source_conv_id=conv_id,
                    owner_id=owner_id,
                    domain=resolve_memory_domain(pref_body, fallback_domain=domain),
                )
                saved.append(pref_body)

        # 4. Info dichiarative su di sé dentro un dominio personale attivo
        #    (es. blocco anagrafico/fisico dato al @coach): senza un salvataggio
        #    deterministico qui, l'estrazione LLM asincrona puo' perderle e la
        #    sezione "Ricordi" del profilo resta vuota.
        clean_domain = (domain or "global").strip().lower()
        if (
            not saved
            and clean_domain in ("fitness", "health", "profile")
            and not is_question
            and 40 <= len(text) <= 600
            and not re.match(r"^\s*(dimmi|spiega|calcola|trova|cerca|riassumi|accendi|spegni|apri|chiudi|scrivi|prepara|controlla|fammi|crea|come\s+va)\b", lower)
            and re.search(r"\b(mi\s+alleno|allenament|peso|alto|altezza|nato|non\s+(ho|mangio|bevo|amo)|il\s+mio|la\s+mia|sono|ho\s+\d+|in intolleranz|intolleranz|allergi|preferisco|di\s+solito|ogni\s+giorno|settimana)\b", lower)
        ):
            fact_text = text.strip(" .!?\n\t")[:500]
            store_memory(
                content=fact_text[0].upper() + fact_text[1:],
                category="fact",
                scope="global",
                keywords=" ".join(sorted(_tokenize_query(fact_text))[:10]),
                importance=4,
                source_conv_id=conv_id,
                owner_id=owner_id,
                domain=clean_domain,
            )
            saved.append(fact_text)

    return {"saved": saved, "deleted": deleted}


def search_memories_semantic(
    query: str,
    project_id: Optional[str] = None,
    limit: int = 20,
    include_project_maps: bool = True,
) -> List[Dict[str, Any]]:
    """
    Ricerca semantica ibrida (bge-small-en-v1.5 neurale + NumPy multilingua + token overlap)
    su tutti i ricordi salvati in app_data.db.
    """
    rows = database.list_memories(limit=500, include_embeddings=True)
    if not rows:
        return []

    q_tokens = _tokenize_query(query)
    q_fast_vec = _fast_multilingual_vec(query)
    q_neural_vec: Optional[np.ndarray] = None
    if _EMBEDDER.is_ready and (query or "").strip():
        enc = _EMBEDDER.encode_batch([query])
        if enc:
            q_neural_vec = np.frombuffer(enc[0], dtype=np.float32)

    scored: List[Tuple[float, Dict[str, Any]]] = []
    for idx, mem in enumerate(rows):
        cat = (mem.get("category") or "fact").lower()
        if not include_project_maps and cat == "project" and (mem.get("content") or "").startswith("Mappa Progetto "):
            continue

        mem_text = f"{mem.get('content', '')} {mem.get('keywords', '')} {mem.get('project_name') or ''}"
        m_tokens = _tokenize_query(mem_text)
        overlap = len(q_tokens & m_tokens) if q_tokens else 0

        # Similarita' coseno neurale (se presente il vettore bge-small-en-v1.5)
        neural_sim = 0.0
        raw_blob = mem.get("embedding")
        if q_neural_vec is not None and raw_blob and mem.get("embed_model") == EMBED_MODEL_TAG:
            try:
                m_vec = np.frombuffer(raw_blob, dtype=np.float32)
                if m_vec.shape == q_neural_vec.shape:
                    neural_sim = max(0.0, float(np.dot(q_neural_vec, m_vec)))
            except Exception:
                neural_sim = 0.0

        # Similarita' semantica veloce multilingua (sempre disponibile in <0.2ms)
        m_fast_vec = _fast_multilingual_vec(mem_text)
        fast_sim = max(0.0, float(np.dot(q_fast_vec, m_fast_vec))) if np.any(q_fast_vec) else 0.0

        imp = int(mem.get("importance") or 3)
        proj_bonus = 1.5 if (project_id and mem.get("project_id") == project_id) else 0.0
        recency_bonus = max(0.0, 1.0 - (idx * 0.015))
        score = (neural_sim * 7.5) + (fast_sim * 5.0) + (overlap * 2.2) + (imp * 0.6) + proj_bonus + recency_bonus

        mem_clean = {k: v for k, v in mem.items() if k != "embedding"}
        mem_clean["score"] = round(score, 3)
        mem_clean["neural_sim"] = round(neural_sim, 3)
        scored.append((score, mem_clean))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [m for _, m in scored[:limit]]


_V2_EMBEDDER = None
_V2_EMBEDDER_TRIED = False


def _get_v2_embedder():
    """Embedder E5 (cache locale, CPU) per la Memoria v2, caricato una sola volta.

    Se sentence-transformers/torch o il modello in cache non sono disponibili,
    ritorna None una sola volta (loggato): la ricerca v2 degrada a FTS-only.
    """
    global _V2_EMBEDDER, _V2_EMBEDDER_TRIED
    if _V2_EMBEDDER is not None or _V2_EMBEDDER_TRIED:
        return _V2_EMBEDDER
    _V2_EMBEDDER_TRIED = True
    try:
        import memory_v2

        emb = memory_v2.SentenceTransformerEmbedder(
            device="cpu", dtype="float32", local_files_only=True,
            revision="614241f622f53c4eeff9890bdc4f31cfecc418b3",
        )
        emb.encode_query("test")  # forza il caricamento ora: fail-fast
        _V2_EMBEDDER = emb
        logger.info("memory_v2 E5 embedder pronto (cpu, local_only)")
    except Exception as e:
        logger.warning("memory_v2 E5 non disponibile, degrado FTS-only: %s", e)
        _V2_EMBEDDER = None
    return _V2_EMBEDDER


def _memory_v2_live_context(
    query: str,
    project_id: Optional[str] = None,
    web_focus: bool = False,
    owner_id: str = "default",
    domains: Optional[List[str]] = None,
) -> Optional[str]:
    """Contesto v2 primario (Fase B live). None -> il chiamante usa il v1.

    Attivo solo con ``memory_v2_live=on``. Se la v2 non trova nulla o fallisce,
    ritorna None: il fallback v1 garantisce che la chat non perda mai contesto
    per colpa del trial. Ogni esito e' loggato come lo shadow.
    """
    try:
        settings = database.get_settings() or {}
        if str(settings.get("memory_v2_live", "off")).lower() != "on":
            return None
        import memory_v2

        t0 = time.time()
        emb = _get_v2_embedder()
        is_personal_domain = bool(domains and any(d in ("health", "fitness", "home", "mail") for d in domains))
        with database.get_connection() as conn:
            if emb is not None:
                # Una tantum: embeddings E5 per i ricordi importati da v1
                # (senza, il percorso vettoriale v2 non ha candidati).
                try:
                    memory_v2.backfill_memory_embeddings(conn, emb)
                    conn.commit()
                except Exception as be:
                    logger.warning("memory_v2 backfill E5 fallito (ignorato): %s", be)
            ctx = memory_v2.build_memory_context_v2(
                conn, query, debug=True, mode="chat", project_id=project_id,
                owner_id=owner_id, domains=domains,
                include_all_projects=(not is_personal_domain),
                record_access=False, embedder=emb,
                top1_vector_threshold=0.81,
            )
        logger.info("memory_v2_live query=%r ms=%.1f ctx_chars=%d e5=%s",
                    str(query)[:160], (time.time() - t0) * 1000, len(ctx), bool(emb))
        _rerank_shadow_v2(query, project_id=project_id)  # Fase D: solo log, mai altera ctx
        if not ctx:
            return None
        if not web_focus and not is_personal_domain:
            try:
                summaries = database.list_recent_conversation_summaries(limit=5)
            except Exception:
                summaries = []
            if summaries:
                lines = ["Riassunto Sessioni Recenti (Altre Chat e Progetti):"]
                for s in summaries:
                    lines.append(f"- {s.get('title') or 'Chat'}: {s.get('summary')}")
                ctx = ctx + "\n" + "\n".join(lines)
        return ctx
    except Exception as e:
        logger.warning("memory_v2_live fallito, fallback v1: %s", e)
        return None


# Warm-up in background: il caricamento E5 (~20s la prima volta) non deve
# ricadere sul primo turno chat dopo un riavvio.
threading.Thread(target=_get_v2_embedder, daemon=True, name="v2-e5-warmup").start()


_V2_RERANKER = None
_V2_RERANKER_TRIED = False


class _BgeRerankerScorer:
    """Fase D: cross-encoder BGE locale (CPU), punteggi sigmoid come in A.3."""

    def __init__(self, snapshot: str):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        # Shadow in background: non saturare la CPU della chat (misurato fino
        # a ~20s/turno a piena potenza). 2 thread + sequenza 256 nello score.
        try:
            torch.set_num_threads(2)
        except Exception:
            pass
        self._torch = torch
        self._tok = AutoTokenizer.from_pretrained(snapshot, local_files_only=True)
        self._model = AutoModelForSequenceClassification.from_pretrained(
            snapshot, local_files_only=True).eval()

    def score(self, query: str, texts: List[str]) -> List[float]:
        torch = self._torch
        pairs = [[query, t] for t in texts]
        out: List[float] = []
        with torch.no_grad():
            for i in range(0, len(pairs), 16):
                enc = self._tok(pairs[i:i + 16], padding=True, truncation=True,
                                max_length=256, return_tensors="pt")
                logits = self._model(**enc).logits.squeeze(-1)
                probs = torch.sigmoid(logits).reshape(-1).tolist()
                out.extend(float(x) for x in probs)
        return out


def _resolve_bge_snapshot() -> Optional[str]:
    import glob

    patterns = [
        r"C:\Users\Matteo\memory_v2_bench\model_cache\models--BAAI--bge-reranker-v2-m3\snapshots\*",
        os.path.expanduser("~/.cache/huggingface/hub/models--BAAI--bge-reranker-v2-m3/snapshots/*"),
    ]
    for pat in patterns:
        for d in sorted(glob.glob(pat)):
            if os.path.isfile(os.path.join(d, "config.json")):
                return d
    return None


def _get_v2_reranker():
    """Singleton pigro del reranker BGE; None (loggato una volta) se non disponibile."""
    global _V2_RERANKER, _V2_RERANKER_TRIED
    if _V2_RERANKER is not None or _V2_RERANKER_TRIED:
        return _V2_RERANKER
    _V2_RERANKER_TRIED = True
    try:
        snapshot = _resolve_bge_snapshot()
        if not snapshot:
            raise RuntimeError("snapshot BGE non trovato nelle cache locali")
        _V2_RERANKER = _BgeRerankerScorer(snapshot)
        logger.info("memory_v2 reranker BGE pronto (cpu, local_only): %s", snapshot)
    except Exception as e:
        logger.warning("memory_v2 reranker BGE non disponibile, shadow D spento: %s", e)
        _V2_RERANKER = None
    return _V2_RERANKER


def _f2_shadow_decision(scored: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Decisione F2 (A.3) sui punteggi reranker: veto 0.1, rescue 0.0005.

    ``scored`` = [{public_id, rr, admitted}]. Pure/testabile.
    """
    vetoed = [s["public_id"] for s in scored if s.get("admitted") and float(s.get("rr", 0.0)) < 0.1]
    rescue_pool = [s for s in scored if not s.get("admitted") and float(s.get("rr", 0.0)) >= 0.0005]
    rescue = max(rescue_pool, key=lambda s: float(s["rr"])) if rescue_pool else None
    return {"vetoed": vetoed, "rescue": rescue}


_RERANK_SHADOW_BUSY = False


def _rerank_shadow_v2(query: str, project_id: Optional[str] = None) -> None:
    """Wrapper asincrono dello shadow D: mai bloccare il turno chat.

    BGE su CPU puo' impiegare secondi per turno (misurato fino a ~27s per
    pool larghi su mappe lunghe): lo shadow gira in un thread daemon, al
    massimo uno alla volta (gli altri turni saltano il log, non la chat).
    """
    global _RERANK_SHADOW_BUSY
    if _RERANK_SHADOW_BUSY:
        return
    _RERANK_SHADOW_BUSY = True

    def _run():
        global _RERANK_SHADOW_BUSY
        try:
            _rerank_shadow_v2_inner(query, project_id=project_id)
        finally:
            _RERANK_SHADOW_BUSY = False

    threading.Thread(target=_run, daemon=True, name="v2-rerank-shadow").start()


def _rerank_shadow_v2_inner(query: str, project_id: Optional[str] = None) -> None:
    """Fase D shadow: punteggia ammessi+pool allargato e logga la decisione F2.

    Non altera mai il contesto: serve al confronto v1/v2/v2+reranker.
    Disattivabile con ``memory_v2_rerank_shadow=off``.
    """
    try:
        settings = database.get_settings() or {}
        if str(settings.get("memory_v2_rerank_shadow", "on")).lower() == "off":
            return
        scorer = _get_v2_reranker()
        if scorer is None:
            return
        import memory_v2

        t0 = time.time()
        emb = _get_v2_embedder()
        with database.get_connection() as conn:
            admitted = memory_v2.search_memory_v2(
                conn, query, mode="chat", project_id=project_id,
                include_all_projects=True, record_access=False, embedder=emb,
                top1_vector_threshold=0.81)
            wider = memory_v2.search_memory_v2(
                conn, query, mode="chat", project_id=project_id,
                include_all_projects=True, record_access=False, embedder=emb,
                min_relevance=0.0, limit=20, token_budget=100000)
        admitted_ids = {str(i.get("public_id") or i.get("id")) for i in admitted}
        pool: Dict[str, Any] = {}
        for it in list(admitted) + list(wider):
            pid = str(it.get("public_id") or it.get("id") or "")
            if pid and pid not in pool:
                pool[pid] = it
        if not pool:
            logger.info("memory_v2_rerank_shadow query=%r n=0 ms=%.1f", str(query)[:160], (time.time() - t0) * 1000)
            return
        pool = dict(list(pool.items())[:12])  # tetto costo CPU: ammessi prima, poi pool
        texts = [str(it.get("content") or "") for it in pool.values()]
        scores = scorer.score(query, texts)
        scored = [
            {"public_id": pid, "rr": round(float(scores[i]), 4), "admitted": pid in admitted_ids}
            for i, pid in enumerate(pool.keys())
        ]
        dec = _f2_shadow_decision(scored)
        logger.info(
            "memory_v2_rerank_shadow query=%r ms=%.1f vetoed=%s rescue=%s items=%s",
            str(query)[:160], (time.time() - t0) * 1000, dec["vetoed"],
            (dec["rescue"] or {}).get("public_id"), scored,
        )
    except Exception as e:
        logger.warning("memory_v2_rerank_shadow fallito (ignorato): %s", e)


# Niente warm-up del reranker all'avvio: BGE fp32 (~2,2 GB di pesi) resta
# residente solo dopo il primo turno shadow (caricamento pigro nel thread
# shadow). Precaricarlo competeva per il commit di memoria con l'avvio di
# Qwen-Omni nei turni Live (errore Windows 1455 "file di paging troppo piccolo").


def _shadow_memory_v2(query: str, project_id: Optional[str] = None) -> None:
    """Fase B live-trial (2026-12-13): esegue la ricerca v2 in shadow e la logga.

    Non altera il contesto v1 restituito dalla chat: serve al confronto sul
    traffico reale (ricontrollo programmato). Disattivabile con la chiave
    impostazione ``memory_v2_shadow=off`` (letta a ogni chiamata). Qualsiasi
    errore viene solo loggato: il percorso v1 non deve risentirne.
    """
    try:
        settings = database.get_settings() or {}
        if str(settings.get("memory_v2_shadow", "on")).lower() == "off":
            return
        import memory_v2

        t0 = time.time()
        with database.get_connection() as conn:
            items = memory_v2.search_memory_v2(
                conn,
                query,
                mode="chat",
                project_id=project_id,
                include_all_projects=True,
                record_access=False,
            )
        elapsed_ms = (time.time() - t0) * 1000
        summary = [
            {
                "id": it.get("public_id") or it.get("id"),
                "via": (it.get("admission") or {}).get("via"),
                "content": str(it.get("content") or "")[:120],
            }
            for it in items
        ]
        logger.info(
            "memory_v2_shadow query=%r n=%d ms=%.1f items=%s",
            str(query)[:160], len(items), elapsed_ms, summary,
        )
    except Exception as e:  # shadow: mai propagare al percorso chat v1
        logger.warning("memory_v2_shadow fallito (ignorato): %s", e)


def build_memory_context(
    query: str,
    conv_id: Optional[str] = None,
    project_id: Optional[str] = None,
    web_focus: bool = False,
    max_facts: int = 24,
    max_summaries: int = 5,
    owner_id: str = "default",
    domains: Optional[List[str]] = None,
) -> str:
    """
    Costruisce il blocco di memoria persistente cross-chat & cross-progetto unendo:
    1. Core Memory (identita', preferenze, regole permanenti)
    2. Top ricordi semanticamente pertinenti (bge-small-en-v1.5 + NumPy multilingua)
    3. Mappe architetturali dei progetti & riassunti delle sessioni recenti

    Fase B live (2026-12-13): se ``memory_v2_live=on`` e la ricerca v2 trova
    ricordi pertinenti, il contesto primario e' quello v2; in caso contrario
    (vuoto, errore, flag off) si prosegue con il percorso v1 qui sotto.
    """
    v2_ctx = _memory_v2_live_context(
        query,
        project_id=project_id,
        web_focus=web_focus,
        owner_id=owner_id,
        domains=domains,
    )
    if v2_ctx:
        return v2_ctx
    is_personal_domain = bool(domains and any(d in ("health", "fitness", "home", "mail") for d in domains))
    if is_personal_domain:
        # Nei domini personali isolati evita il fallback v1 cross-chat non filtrato per dominio
        return ""
    all_memories = database.list_memories(limit=500, include_embeddings=True)
    summaries = [] if web_focus else database.list_recent_conversation_summaries(exclude_conv_id=conv_id, limit=max_summaries)

    if not all_memories and not summaries:
        return ""

    q_tokens = _tokenize_query(query)
    q_fast_vec = _fast_multilingual_vec(query)
    q_neural_vec: Optional[np.ndarray] = None
    if _EMBEDDER.is_ready and (query or "").strip():
        enc = _EMBEDDER.encode_batch([query])
        if enc:
            q_neural_vec = np.frombuffer(enc[0], dtype=np.float32)

    asks_cross_recall = bool(
        re.search(
            r"\b(ricordi|ricorda|altra chat|altre chat|altro progetto|altri progetti|quale progetto|quali progetti|ieri|prima|avevo detto|abbiamo fatto|di cosa|parlavamo|tutto quello che|sai di me|mi chiamo)\b",
            (query or "").lower(),
        )
    )

    core_items: List[Dict[str, Any]] = []
    project_maps: List[Tuple[float, Dict[str, Any]]] = []
    ranked_items: List[Tuple[float, Dict[str, Any]]] = []

    for idx, mem in enumerate(all_memories):
        cat = (mem.get("category") or "fact").lower()
        imp = int(mem.get("importance") or 3)
        scope = mem.get("scope") or "global"
        mem_proj = mem.get("project_id")
        content = mem.get("content") or ""

        if web_focus and cat in ("project", "episode") and imp < 5:
            m_tokens = _tokenize_query(f"{content} {mem.get('keywords', '')}")
            if not (q_tokens & m_tokens):
                continue

        is_core = (cat in ("identity", "preference", "rule") and imp >= 4) or (imp >= 5 and scope == "global")
        if is_core:
            core_items.append(mem)
            continue

        mem_text = f"{content} {mem.get('keywords', '')} {mem.get('project_name') or ''}"
        m_tokens = _tokenize_query(mem_text)
        overlap = len(q_tokens & m_tokens) if q_tokens else 0

        neural_sim = 0.0
        raw_blob = mem.get("embedding")
        if q_neural_vec is not None and raw_blob and mem.get("embed_model") == EMBED_MODEL_TAG:
            try:
                m_vec = np.frombuffer(raw_blob, dtype=np.float32)
                if m_vec.shape == q_neural_vec.shape:
                    neural_sim = max(0.0, float(np.dot(q_neural_vec, m_vec)))
            except Exception:
                neural_sim = 0.0

        fast_sim = max(0.0, float(np.dot(q_fast_vec, _fast_multilingual_vec(mem_text)))) if np.any(q_fast_vec) else 0.0
        proj_bonus = 2.0 if (project_id and mem_proj == project_id) else 0.0
        recency_bonus = max(0.0, 1.5 - (idx * 0.02))
        recall_bonus = 1.5 if asks_cross_recall else 0.0

        score = (neural_sim * 7.5) + (fast_sim * 5.0) + (overlap * 2.5) + imp + proj_bonus + recency_bonus + recall_bonus
        if cat == "project" and content.startswith("Mappa Progetto "):
            project_maps.append((score, mem))
        else:
            ranked_items.append((score, mem))

    ranked_items.sort(key=lambda pair: pair[0], reverse=True)
    project_maps.sort(key=lambda pair: pair[0], reverse=True)

    selected_core = core_items[:12]
    remaining_budget = max(0, max_facts - len(selected_core))
    # Riserva fino a 6 slot per le mappe progetto più pertinenti (quando non siamo in pure web_focus)
    pm_quota = 0 if web_focus else min(6, len(project_maps), max(2, remaining_budget // 2))
    selected_maps = [m for _, m in project_maps[:pm_quota]]
    selected_extra = [m for _, m in ranked_items[:max(0, remaining_budget - len(selected_maps))]]

    if not selected_core and not selected_extra and not selected_maps and not summaries:
        return ""

    lines: List[str] = [
        "\n\n[MEMORIA PERSISTENTE GLOBALE SEMANTICA (ATTIVA TRA TUTTE LE CHAT E TUTTI I PROGETTI)]",
        "Usa questi fatti, ricordi semantici e mappe dei progetti come conoscenza reale acquisita:",
    ]

    if selected_core:
        lines.append("• Profilo Utente, Identita' & Regole Permanenti:")
        for m in selected_core:
            tag = f"[Progetto: {m['project_name']}] " if m.get("project_name") else ""
            lines.append(f"  - {tag}{m['content']}")

    if selected_extra:
        lines.append("• Ricordi Pertinenti (Ricerca Semantica Cross-Chat & Cross-Progetto):")
        for m in selected_extra:
            tag = f"[{m['project_name']}] " if m.get("project_name") else ""
            lines.append(f"  - {tag}{m['content']}")

    if selected_maps:
        lines.append("• Mappa Progetti Indicizzati (Conoscenza Cross-Progetto):")
        for m in selected_maps:
            lines.append(f"  - {m['content']}")

    if summaries:
        lines.append("• Riassunto Sessioni Recenti (Altre Chat e Progetti):")
        for s in summaries:
            proj_lbl = f"Progetto '{s['project_name']}'" if s.get("project_name") else f"Chat '{s.get('title')}'"
            lines.append(f"  - {proj_lbl}: {s['summary']}")

    _shadow_memory_v2(query, project_id=project_id)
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
    headers: Optional[Dict[str, str]] = None,
    owner_id: str = "default",
    domain: str = "global",
):
    """
    Estrazione automatica asincrona stile Mem0 eseguita DOPO la fine dello streaming SSE.
    """
    u_txt = (user_message or "").strip()
    a_txt = (assistant_message or "").strip()
    if len(u_txt) < 4 or (len(u_txt) < 16 and re.match(r"^(ciao|hola|salve|ok|grazie|bene|perfetto|si|no)[\s!?.]*$", u_txt.lower())):
        return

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
        "- Identità utente (nome, ruolo, lingue, dispositivi, sistema, GPU, percorsi/progetti principali) e nome/identità assegnata dall'utente all'assistente AI\n"
        "- Preferenze e regole di lavoro (stile risposte, convenzioni, porte, stack preferiti)\n"
        "- Decisioni architetturali o scoperte importanti di un progetto (NON errori transitori o prezzi/notizie volatili di crypto/news)\n"
        f"\nContesto sessione: {proj_hint} | Titolo chat: {conv_title}\n"
        f"Ricordi già in memoria (non duplicare identici):\n{existing_block}\n\n"
        f"MESSAGGIO UTENTE:\n{u_txt[:1500]}\n\n"
        f"RISPOSTA ASSISTENTE:\n{a_txt[:1800]}\n\n"
        "Rispondi ESCLUSIVAMENTE con un JSON valido con questa struttura esatta:\n"
        "{\n"
        "  \"facts\": [\n"
        '    {"content": "Fatto sintetico in italiano", "category": "identity|preference|project|fact|rule", "scope": "global|project", "domain": "global|profile|health|fitness|home|mail|work|dev", "importance": 1-5, "keywords": "parole chiave"}\n'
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
                headers=headers,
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
            if re.search(r"(\$\d|\€\d|bitcoin oggi|prezzo attuale|variazione 24)", fact_txt.lower()):
                continue
            raw_scope = str(item.get("scope") or "global").lower()
            scope = "project" if (raw_scope == "project" and project_id) else "global"
            llm_dom = str(item.get("domain") or "").strip().lower()
            # Il dominio del profilo attivo vince su quello proposto dall'LLM:
            # un fatto dato al @coach deve finire in 'fitness' (e comparire nei
            # suoi ricordi), anche se l'estrazione lo classifica 'profile'.
            active_dom = (domain or "global").strip().lower()
            if active_dom not in ("global", "profile"):
                valid_llm_dom = active_dom
            else:
                valid_llm_dom = llm_dom if llm_dom in ("health", "fitness", "home", "mail", "work", "dev", "profile") else domain
            final_dom = resolve_memory_domain(f"{u_txt} {fact_txt}", fallback_domain=valid_llm_dom)
            store_memory(
                content=fact_txt,
                category=str(item.get("category") or "fact"),
                scope=scope,
                project_id=project_id if scope == "project" else None,
                keywords=str(item.get("keywords") or ""),
                importance=int(item.get("importance") or 3),
                source_conv_id=conv_id,
                v2_confidence=0.65,
                v2_source_type="inferred",
                owner_id=owner_id,
                domain=final_dom,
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
        logger.warning(f"Memoria v1: estrazione automatica fallita su {server_url}: {e}")
        if len(u_txt) >= 18 and not re.search(r"\b(btc|bitcoin|meteo|prezzo oggi)\b", u_txt.lower()):
            fallback_sum = f"Richiesta: {u_txt[:110].replace(chr(10), ' ')}"
            database.upsert_conversation_summary(
                conversation_id=conv_id,
                summary=fallback_sum,
                title=conv_title,
                project_id=project_id,
            )
