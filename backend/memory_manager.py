"""
OmniLocal AI - Persistent Semantic Cross-Chat & Cross-Project Memory Engine
Combina:
  1. Mem0-style: estrazione automatica asincrona + deduplica + Vector Embeddings locali in SQLite (`bge-small-en-v1.5` CPU + NumPy multilingua)
  2. Cognee-style light: auto-indicizzazione architetturale cross-progetto (`Mappa Progetto`) consultabile da qualsiasi chat
  3. Letta-style: Core Memory sempre attiva + Recall/Search semantico tra chat e progetti
100% locale, zero Docker/Neo4j/Qdrant esterni, 0 MB VRAM GPU usati per gli embeddings.
"""

import asyncio
import json
import logging
import math
import os
import re
import subprocess
import sys
import threading
import time
import uuid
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
    "del", "dei", "sul", "sui", "nel", "nei", "dal", "dai", "col", "coi",
    "non", "piu", "più", "gia", "già", "poi", "ora", "qui", "qua", "solo",
    "ogni", "senza", "dopo", "prima", "bene", "tutto", "tutti", "tutta",
    "tutte", "altro", "altra", "altri", "altre",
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

        _GENERIC_HANDOFF_STOPWORDS = {
            "codice", "code", "app", "file", "html", "css", "js", "errore", "error",
            "completo", "incompleto", "completa", "modifica", "modificare", "funziona",
            "prova", "test", "nuovo", "nuova", "problema", "sistema", "pagina",
        }
        q_tokens = _tokenize_query(q) - _GENERIC_HANDOFF_STOPWORDS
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
                    # Un solo token condiviso e' troppo debole per scambiare
                    # il profilo attivo (es. trainer palestra che parte dal nulla).
                    if overlap >= 2:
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
            coverage = float(adm.get("coverage") or 0.0)
            # Cancello di pertinenza per il cambio profilo: serve sempre almeno 2 token
            # significativi in comune (evita falsi positivi su frasi brevi di 1-2 parole).
            if overlap < 2:
                continue
            w = float(h.get("score") or 0.0) + (overlap * 0.45) + (coverage * 0.5)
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
    save_facts: bool = True,
) -> Dict[str, Any]:
    """
    Cattura istantanea (<1ms) di istruzioni esplicite di memoria prima ancora che il modello risponda.

    Con ``save_facts=False`` gestisce solo le richieste di cancellazione ("dimentica ..."):
    utile prima del recupero memoria, per non far rientrare nel contesto del turno
    i fatti appena salvati dal messaggio corrente (auto-echo).
    """
    text = (user_message or "").strip()
    lower = text.lower()
    saved: List[str] = []
    saved_items: List[Dict[str, Any]] = []
    deleted = 0

    def _record_saved(res_obj: Any, fallback_content: str, fallback_cat: str, fallback_scope: str, fallback_domain: str) -> None:
        saved.append(fallback_content)
        mid = res_obj.get("id") if isinstance(res_obj, dict) else None
        saved_items.append({
            "id": mid or "",
            "content": (res_obj.get("content") if isinstance(res_obj, dict) else None) or fallback_content,
            "category": (res_obj.get("category") if isinstance(res_obj, dict) else None) or fallback_cat,
            "scope": (res_obj.get("scope") if isinstance(res_obj, dict) else None) or fallback_scope,
            "domain": (res_obj.get("domain") if isinstance(res_obj, dict) else None) or fallback_domain,
        })

    if not text or len(text) < 4:
        return {"saved": saved, "saved_items": saved_items, "deleted": deleted}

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
            return {"saved": saved, "saved_items": saved_items, "deleted": deleted}

    if not save_facts:
        return {"saved": saved, "saved_items": saved_items, "deleted": deleted}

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
                    res_m = store_memory(
                        content=fact,
                        category="identity",
                        scope="global",
                        keywords=f"nome utente {cand.lower()} identita",
                        importance=5,
                        source_conv_id=conv_id,
                        owner_id=owner_id,
                        domain="profile",
                    )
                    _record_saved(res_m, fact, "identity", "global", "profile")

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
                res_m = store_memory(
                    content=bot_fact,
                    category="identity",
                    scope="global",
                    keywords=f"nome assistente identita {bot_cand.lower()}",
                    importance=5,
                    source_conv_id=conv_id,
                )
                _record_saved(res_m, bot_fact, "identity", "global", "global")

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
                mem_scope = "project" if (project_id and "questo progetto" in lower) else "global"
                res_m = store_memory(
                    content=fact_text,
                    category=cat,
                    scope=mem_scope,
                    project_id=project_id if mem_scope == "project" else None,
                    keywords=" ".join(sorted(_tokenize_query(fact_text))[:10]),
                    importance=5,
                    source_conv_id=conv_id,
                    owner_id=owner_id,
                    domain=target_domain,
                )
                _record_saved(res_m, fact_text, cat, mem_scope, target_domain)

        m_pref = re.search(
            r"\b(?:preferisco\s+(?:che\s+)?|da\s+oggi\s+(?:usa|rispondi|scrivi)|rispondimi\s+sempre)\s+(.{5,200})",
            text,
            re.IGNORECASE,
        )
        if m_pref and not m_rem and not m_tag_fact:
            pref_body = text.strip(" .!?\n\t")
            if len(pref_body) <= 220:
                pref_dom = resolve_memory_domain(pref_body, fallback_domain=domain)
                res_m = store_memory(
                    content=pref_body[0].upper() + pref_body[1:],
                    category="preference",
                    scope="global",
                    keywords=" ".join(sorted(_tokenize_query(pref_body))[:10]),
                    importance=4,
                    source_conv_id=conv_id,
                    owner_id=owner_id,
                    domain=pref_dom,
                )
                _record_saved(res_m, pref_body[0].upper() + pref_body[1:], "preference", "global", pref_dom)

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
            # Esclude idee/desideri futuri e ipotesi: non sono fatti durevoli e
            # salvarli verbatim li farebbe rientrare come "ricordo" inutile.
            and not re.search(r"\b(in\s+futuro|in\s+un\s+futuro|vorrei|sarebbe|piacerebbe|magari|idea|se\s+(?:un\s+giorno|fossi|avr[oò]|sar[oò])|al\s+momento\s+non\s+hai)\b", lower)
        ):
            fact_text = text.strip(" .!?\n\t")[:500]
            res_m = store_memory(
                content=fact_text[0].upper() + fact_text[1:],
                category="fact",
                scope="global",
                keywords=" ".join(sorted(_tokenize_query(fact_text))[:10]),
                importance=4,
                source_conv_id=conv_id,
                owner_id=owner_id,
                domain=clean_domain,
            )
            _record_saved(res_m, fact_text[0].upper() + fact_text[1:], "fact", "global", clean_domain)

    return {"saved": saved, "saved_items": saved_items, "deleted": deleted}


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
_V2_EMBEDDER_LOCK = threading.Lock()


def _get_v2_embedder():
    """Embedder E5 (cache locale, CPU) per la Memoria v2, caricato una sola volta.

    Se sentence-transformers/torch o il modello in cache non sono disponibili,
    ritorna None una sola volta (loggato): la ricerca v2 degrada a FTS-only.
    """
    global _V2_EMBEDDER, _V2_EMBEDDER_TRIED
    if _V2_EMBEDDER is not None or _V2_EMBEDDER_TRIED:
        return _V2_EMBEDDER
    with _V2_EMBEDDER_LOCK:
        if _V2_EMBEDDER is not None or _V2_EMBEDDER_TRIED:
            return _V2_EMBEDDER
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
        finally:
            _V2_EMBEDDER_TRIED = True
    return _V2_EMBEDDER


_CROSS_RECALL_RE = re.compile(
    r"\b(ricordi|ricorda|altra chat|altre chat|altro progetto|altri progetti|quale progetto|quali progetti|ieri|prima|avevo detto|abbiamo fatto|di cosa|parlavamo|tutto quello che|sai di me|mi chiamo)\b"
)


def _asks_cross_recall(query: str) -> bool:
    """True se la query chiede esplicitamente di recuperare ricordi passati."""
    return bool(_CROSS_RECALL_RE.search((query or "").lower()))


def _memory_v2_live_context(
    query: str,
    project_id: Optional[str] = None,
    web_focus: bool = False,
    owner_id: str = "default",
    domains: Optional[List[str]] = None,
) -> Tuple[bool, Optional[str]]:
    """Contesto v2 primario (Fase B live). Ritorna ``(ran, ctx)``.

    - ``(False, None)``: v2 non eseguita (flag off) o fallita -> il chiamante
      puo' usare il fallback v1;
    - ``(True, None)``: v2 eseguita ma senza ricordi pertinenti -> il chiamante
      NON deve ripiegare su v1 (che non filtra per pertinenza e inonderebbe il
      prompt di memorie irrilevanti);
    - ``(True, ctx)``: contesto v2 da usare.
    """
    try:
        settings = database.get_settings() or {}
        if str(settings.get("memory_v2_live", "on")).lower() == "off":
            return False, None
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
            intent = _detect_query_intent(query)
            boosts = _INTENT_TYPE_BOOSTS.get(intent) or None
            ctx = memory_v2.build_memory_context_v2(
                conn, query, mode="chat", project_id=project_id,
                owner_id=owner_id, domains=domains,
                include_all_projects=(not is_personal_domain),
                record_access=False, embedder=emb,
                top1_vector_threshold=0.81,
                type_boosts=boosts,
            )
        elapsed_ms = (time.time() - t0) * 1000
        logger.info("memory_v2_live query=%r intent=%s boost=%s ms=%.1f ctx_chars=%d e5=%s",
                    str(query)[:160], intent,
                    ",".join(f"{k}:{v}" for k, v in (boosts or {}).items()) or "-",
                    elapsed_ms, len(ctx), bool(emb))
        database.record_memory_metric(
            "live_query", intent=intent, latency_ms=elapsed_ms,
            ctx_chars=len(ctx),
            meta={"e5": bool(emb), "boost": boosts or {}, "personal": is_personal_domain},
        )
        _rerank_shadow_v2(query, project_id=project_id)  # Fase D: solo log, mai altera ctx
        # I riassunti delle altre chat sono pesanti: li alleghiamo solo quando
        # l'utente chiede esplicitamente un richiamo cross-chat/cross-progetto.
        summaries_block = ""
        if not web_focus and not is_personal_domain and _asks_cross_recall(query):
            try:
                summaries = database.list_recent_conversation_summaries(limit=2)
            except Exception:
                summaries = []
            if summaries:
                lines = ["Riassunto Sessioni Recenti (Altre Chat e Progetti):"]
                for s in summaries:
                    lines.append(f"- {s.get('title') or 'Chat'}: {s.get('summary')}")
                summaries_block = "\n".join(lines)
        if ctx and summaries_block:
            ctx = ctx + "\n" + summaries_block
        elif summaries_block:
            ctx = summaries_block
        return True, (ctx or None)
    except Exception as e:
        logger.warning("memory_v2_live fallito, fallback v1: %s", e)
        return False, None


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

    hub_cache = os.environ.get("HF_HUB_CACHE") or os.path.expanduser("~/.cache/huggingface/hub")
    patterns = [
        os.path.join(hub_cache, "models--BAAI--bge-reranker-v2-m3", "snapshots", "*"),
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
            elapsed_ms = (time.time() - t0) * 1000
            logger.info("memory_v2_rerank_shadow query=%r n=0 ms=%.1f", str(query)[:160], elapsed_ms)
            database.record_memory_metric("rerank_shadow", latency_ms=elapsed_ms,
                                         meta={"pool": 0})
            return
        pool = dict(list(pool.items())[:12])  # tetto costo CPU: ammessi prima, poi pool
        texts = [str(it.get("content") or "") for it in pool.values()]
        scores = scorer.score(query, texts)
        scored = [
            {"public_id": pid, "rr": round(float(scores[i]), 4), "admitted": pid in admitted_ids}
            for i, pid in enumerate(pool.keys())
        ]
        dec = _f2_shadow_decision(scored)
        elapsed_ms = (time.time() - t0) * 1000
        logger.info(
            "memory_v2_rerank_shadow query=%r ms=%.1f vetoed=%s rescue=%s items=%s",
            str(query)[:160], elapsed_ms, dec["vetoed"],
            (dec["rescue"] or {}).get("public_id"), scored,
        )
        database.record_memory_metric(
            "rerank_shadow", latency_ms=elapsed_ms,
            meta={"pool": len(scored), "vetoed": dec["vetoed"],
                  "rescue": (dec["rescue"] or {}).get("public_id")},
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


def _core_user_facts(owner_id: str, domains: Optional[List[str]] = None) -> List[str]:
    """Fatti-core dell'utente (identita', peso/altezza, preferenze, regole).

    Vengono iniettati in OGNI contesto memoria, indipendentemente dalla query:
    senza questo, un messaggio generico ("il resto dovresti saberlo gia'") non
    attivava nessun match FTS/vettoriale e l'assistente rispondeva di non
    conoscere dati che l'aveva gia' detti (caso reale: chat personal-trainer).
    """
    try:
        with database.get_connection() as conn:
            filters = [
                "COALESCE(owner_id, 'default') = ?",
                "status = 'active'",
                "sensitivity != 'secret'",
                "LOWER(COALESCE(category, 'fact')) IN ('identity', 'fact', 'preference', 'rule')",
                "COALESCE(importance, 3) >= 4",
            ]
            params: List[Any] = [owner_id]
            if domains:
                dom_values = [str(d).strip().lower() for d in domains if str(d).strip()]
                if not dom_values:
                    return []
                filters.append(
                    "LOWER(COALESCE(domain, 'global')) IN (%s)" % ",".join("?" for _ in dom_values)
                )
                params.extend(dom_values)
            rows = conn.execute(
                f"SELECT content FROM memory_items WHERE {' AND '.join(filters)} "
                "ORDER BY COALESCE(importance, 3) DESC, updated_at DESC LIMIT 6",
                params,
            ).fetchall()
    except Exception as e:  # pragma: no cover - difensivo
        logger.warning("core user facts fallito: %s", e)
        return []
    return [(r["content"] or "").strip() for r in rows if (r["content"] or "").strip()]


def _format_core_facts(facts: List[str]) -> str:
    if not facts:
        return ""
    lines = ["[PROFILO UTENTE — fatti noti sempre validi, non chiederli di nuovo:"]
    lines += [f"- {t}" for t in facts]
    lines.append("]")
    return "\n".join(lines)


def _estimate_tokens(text: str) -> int:
    """Stima conservativa dei token (~4 caratteri/token + overhead)."""
    return max(1, math.ceil(len(text or "") / 4)) + 8


def build_memory_context(
    query: str,
    conv_id: Optional[str] = None,
    project_id: Optional[str] = None,
    web_focus: bool = False,
    max_facts: int = 24,
    max_summaries: int = 5,
    max_tokens: int = 1500,
    owner_id: str = "default",
    domains: Optional[List[str]] = None,
) -> str:
    """
    Costruisce il blocco di memoria persistente cross-chat & cross-progetto unendo:
    1. Core Memory (identita', preferenze, regole permanenti)
    2. Top ricordi semanticamente pertinenti (bge-small-en-v1.5 + NumPy multilingua)
    3. Mappe architetturali dei progetti & riassunti delle sessioni recenti

    Fase B live (2026-12-13): se ``memory_v2_live=on``, il contesto primario e'
    quello v2. Il fallback v1 qui sotto si usa solo se la v2 non e' disponibile
    o fallisce: se la v2 ha risposto "nessun ricordo pertinente" si torna solo
    con i fatti-core, senza inondare il prompt di memorie irrilevanti.
    """
    core_facts = _core_user_facts(owner_id=owner_id or "default", domains=domains)
    core_block = _format_core_facts(core_facts)
    v2_ran, v2_ctx = _memory_v2_live_context(
        query,
        project_id=project_id,
        web_focus=web_focus,
        owner_id=owner_id,
        domains=domains,
    )
    if v2_ctx:
        return (core_block + "\n" + v2_ctx) if core_block else v2_ctx
    if v2_ran:
        return core_block or ""
    is_personal_domain = bool(domains and any(d in ("health", "fitness", "home", "mail") for d in domains))
    if is_personal_domain:
        # Nei domini personali isolati evita il fallback v1 cross-chat non filtrato
        # per dominio, ma conserva comunque i fatti-core dell'utente (peso, altezza,
        # identificazione...) senza cui l'assistente "dimentica" l'utente.
        return core_block or ""
    asks_cross_recall = _asks_cross_recall(query)
    all_memories = database.list_memories(limit=500, include_embeddings=True)
    summaries = (
        database.list_recent_conversation_summaries(exclude_conv_id=conv_id, limit=min(max_summaries, 2))
        if (not web_focus and asks_cross_recall)
        else []
    )

    if not all_memories and not summaries:
        return ""

    q_tokens = _tokenize_query(query)
    q_fast_vec = _fast_multilingual_vec(query)
    q_neural_vec: Optional[np.ndarray] = None
    if _EMBEDDER.is_ready and (query or "").strip():
        enc = _EMBEDDER.encode_batch([query])
        if enc:
            q_neural_vec = np.frombuffer(enc[0], dtype=np.float32)

    core_items: List[Dict[str, Any]] = []
    project_maps: List[Tuple[float, Dict[str, Any]]] = []
    ranked_items: List[Tuple[float, Dict[str, Any]]] = []

    core_seen = {f[:80] for f in core_facts}
    intent_boosts = _INTENT_TYPE_BOOSTS.get(_detect_query_intent(query)) or {}
    for idx, mem in enumerate(all_memories):
        cat = (mem.get("category") or "fact").lower()
        imp = int(mem.get("importance") or 3)
        if (mem.get("content") or "").strip()[:80] in core_seen:
            continue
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

        type_bonus = intent_boosts.get(cat, 0.0) * 12.0
        score = (neural_sim * 7.5) + (fast_sim * 5.0) + (overlap * 2.5) + imp + proj_bonus + recency_bonus + recall_bonus + type_bonus
        if cat == "project" and content.startswith("Mappa Progetto "):
            project_maps.append((score, mem))
        else:
            ranked_items.append((score, mem))

    ranked_items.sort(key=lambda pair: pair[0], reverse=True)
    project_maps.sort(key=lambda pair: pair[0], reverse=True)

    # Tetto in token: il percorso v1 non filtra per pertinenza (somma overlap,
    # importance e recency), quindi senza budget il prompt puo' gonfiarsi di
    # migliaia di token, soprattutto di mappe progetto.
    used_tokens = 0
    summary_tokens = sum(
        _estimate_tokens(f"{s.get('title') or ''}: {s.get('summary') or ''}")
        for s in summaries
    )
    budget_left = max(0, max_tokens - summary_tokens)

    selected_core: List[Dict[str, Any]] = []
    for m in core_items[:12]:
        t = _estimate_tokens(m.get("content") or "")
        if used_tokens + t > budget_left:
            break
        selected_core.append(m)
        used_tokens += t

    remaining_budget = max(0, max_facts - len(selected_core))
    # Le mappe progetto sono pesanti (~100 token l'una) e raramente pertinenti
    # a una domanda generica: includile solo con progetto attivo o richiamo
    # esplicito cross-progetto.
    want_project_maps = not web_focus and bool(project_id or asks_cross_recall)
    pm_quota = min(6, len(project_maps), max(2, remaining_budget // 2)) if want_project_maps else 0

    selected_maps: List[Dict[str, Any]] = []
    for _, m in project_maps[:pm_quota]:
        t = _estimate_tokens(m.get("content") or "")
        if used_tokens + t > budget_left:
            break
        selected_maps.append(m)
        used_tokens += t

    selected_extra: List[Dict[str, Any]] = []
    max_extra = max(0, remaining_budget - len(selected_maps))
    for _, m in ranked_items:
        if len(selected_extra) >= max_extra:
            break
        t = _estimate_tokens(m.get("content") or "")
        if used_tokens + t > budget_left:
            continue
        selected_extra.append(m)
        used_tokens += t

    if not selected_core and not selected_extra and not selected_maps and not summaries:
        return core_block or ""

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
    body = "\n".join(lines)
    return (core_block + "\n" + body) if core_block else body


# ---------------------------------------------------------------------------
# Mem0-style: tassonomia, ciclo ADD/UPDATE/SUPERSEDE/NOOP, intento di ricerca
# ---------------------------------------------------------------------------

MEMORY_TYPES = (
    "identity", "preference", "goal", "constraint", "project",
    "decision", "rule", "fact", "episode",
)

_TYPE_SYNONYMS = {
    "identita": "identity", "identità": "identity",
    "preferenza": "preference", "preferenze": "preference",
    "obiettivo": "goal", "obiettivi": "goal", "intenzione": "goal", "idea": "goal",
    "piano": "goal", "progetto_futuro": "goal",
    "vincolo": "constraint", "vincoli": "constraint", "limite": "constraint",
    "decisione": "decision", "scelta": "decision",
    "regola": "rule", "regole": "rule",
    "fatto": "fact", "episodio": "episode",
}


def normalize_memory_type(value: Any, default: str = "fact") -> str:
    v = str(value or "").strip().lower()
    if v in MEMORY_TYPES:
        return v
    return _TYPE_SYNONYMS.get(v, default)


# Intento della domanda -> boost per tipo di ricordo (solo tie-breaker, mai
# filtro rigido). Sommati al punteggio in memory_v2.search_memory_v2.
_INTENT_TYPE_BOOSTS: Dict[str, Dict[str, float]] = {
    "food": {
        "goal": 0.07, "preference": 0.06, "constraint": 0.06,
        "identity": 0.03, "fact": 0.02,
    },
    "fitness": {
        "goal": 0.06, "preference": 0.05, "constraint": 0.05, "identity": 0.04,
    },
    "health": {
        "constraint": 0.07, "identity": 0.05, "goal": 0.04, "fact": 0.03,
    },
    "code": {
        "decision": 0.07, "rule": 0.06, "project": 0.05, "goal": 0.03,
    },
    "general": {},
}


def _detect_query_intent(query: str) -> str:
    q = (query or "").lower()
    if re.search(
        r"\b(ricett\w*|cucin\w*|mangi\w*|dieta|colazione|pranzo|cena|dispensa|"
        r"spesa|frutta|verdura|proteine|calorie|kcal|alimentaz\w*|snack|yogurt|"
        r"uova|pollo|riso|pasta|cibo|alimenti)\b",
        q,
    ):
        return "food"
    if re.search(
        r"\b(allena\w*|palestra|squat|panca|stacco|serie|ripetizioni|massimale|"
        r"fitness|workout|bodybuilding|muscol\w*)\b",
        q,
    ):
        return "fitness"
    if re.search(
        r"\b(salute|medic\w*|sangue|esame|ferritina|farmac\w*|sintom\w*|medico|"
        r"psoriasi|terapia|dolore)\b",
        q,
    ):
        return "health"
    if re.search(
        r"\b(codice|bug|errore|api|backend|frontend|python|fastapi|react|"
        r"typescript|deploy|git|commit|test|database|sql|refactor)\b",
        q,
    ):
        return "code"
    return "general"


def _fact_tokens(text: str) -> set:
    # Include numeri e parole corte ("kg", "75") per riconoscere i cambi di valore.
    return _tokenize_query(text or "") | (
        set(re.findall(r"[a-z0-9àèéìòù]{2,}", (text or "").lower())) - _STOPWORDS
    )


def _extract_numbers(text: str) -> set:
    return set(re.findall(r"\d+(?:[.,]\d+)?", text or ""))


def apply_memory_ops(
    facts: List[Dict[str, Any]],
    *,
    conv_id: Optional[str] = None,
    project_id: Optional[str] = None,
    owner_id: str = "default",
    domain: str = "global",
) -> Dict[str, int]:
    """Ciclo ADD/UPDATE/SUPERSEDE/NOOP ispirato a mem0 per i fatti estratti.

    - ADD: nuovo fatto durevole -> ``store_memory`` (v1 + mirror v2);
    - UPDATE: stesso fatto arricchito/corretto -> aggiorna in place (v1 + v2);
    - SUPERSEDE: valore cambiato o ``supersedes`` indicato dall'LLM -> nuovo
      ricordo con ``supersedes_id`` e vecchio chiuso come ``superseded``;
    - NOOP: duplicato quasi identico -> nessuna scrittura.
    """
    stats = {"add": 0, "update": 0, "supersede": 0, "noop": 0, "skipped": 0}
    try:
        existing = database.list_memories(limit=1000)
    except Exception:
        existing = []
    active_dom = (domain or "global").strip().lower()

    for fact in facts or []:
        if not isinstance(fact, dict):
            stats["skipped"] += 1
            continue
        content = " ".join(str(fact.get("content") or "").split())
        if len(content) < 6:
            stats["skipped"] += 1
            continue
        low = content.lower()
        if re.search(r"(\$\d|\€\d|bitcoin oggi|prezzo attuale|variazione 24)", low):
            stats["skipped"] += 1
            continue

        mtype = normalize_memory_type(fact.get("type") or fact.get("category"))
        raw_scope = str(fact.get("scope") or "global").strip().lower()
        scope = "project" if (raw_scope == "project" and project_id) else "global"
        llm_dom = str(fact.get("domain") or "").strip().lower()
        if active_dom not in ("global", "profile"):
            valid_llm_dom = active_dom
        else:
            valid_llm_dom = (
                llm_dom if llm_dom in ("health", "fitness", "home", "mail", "work", "dev", "profile")
                else active_dom
            )
        final_dom = resolve_memory_domain(f"{content}", fallback_domain=valid_llm_dom)
        try:
            importance = max(1, min(5, int(fact.get("importance") or 3)))
        except Exception:
            importance = 3
        try:
            confidence = max(0.0, min(1.0, float(fact.get("confidence") or 0.65)))
        except Exception:
            confidence = 0.65
        keywords = str(fact.get("keywords") or "")
        supersedes_ref = str(fact.get("supersedes") or "").strip()

        # Candidati confrontabili: stesso progetto (o globali) per scope project.
        comparable = [
            m for m in existing
            if scope != "project"
            or m.get("scope") == "global"
            or str(m.get("project_id") or "") == str(project_id or "")
        ]
        ctoks = _fact_tokens(content)
        cnums = _extract_numbers(content)

        target = None
        if supersedes_ref:
            target = next((m for m in comparable if str(m.get("id")) == supersedes_ref), None)
        if target is None and not supersedes_ref:
            best, best_j = None, 0.0
            for m in comparable:
                base_t = _fact_tokens(m.get("content") or "")
                mt = base_t | _fact_tokens(m.get("keywords") or "")
                if not mt or not ctoks:
                    continue
                j_content = len(ctoks & base_t) / len(ctoks | base_t) if base_t else 0.0
                j_all = len(ctoks & mt) / len(ctoks | mt)
                j = max(j_content, j_all)
                if j > best_j:
                    best, best_j = m, j
            if best is not None:
                mt = _fact_tokens(best.get("content") or "")
                if best_j >= 0.90:
                    if len(ctoks) >= len(mt) + 2:
                        target = best  # arricchimento quasi identico -> UPDATE
                    else:
                        stats["noop"] += 1
                        continue
                elif best_j >= 0.55:
                    old_nums = _extract_numbers(best.get("content") or "")
                    shared_ctx = (ctoks - cnums) & (mt - old_nums)
                    if old_nums and cnums and old_nums != cnums and shared_ctx:
                        target = best  # stesso contesto, numero cambiato -> SUPERSEDE
                    elif ctoks >= mt and len(ctoks) > len(mt) + 1:
                        target = best  # superset del vecchio -> UPDATE
                    else:
                        target = None
                else:
                    target = None
        # Decidi l'azione
        if supersedes_ref and target is not None:
            action = "supersede"
        elif target is not None:
            mt = _fact_tokens(target.get("content") or "")
            old_nums = _extract_numbers(target.get("content") or "")
            shared_ctx = (ctoks - cnums) & (mt - old_nums)
            if old_nums and cnums and old_nums != cnums and shared_ctx:
                action = "supersede"
            else:
                action = "update"
        else:
            action = "add"

        if action == "noop":
            stats["noop"] += 1
            continue

        try:
            if action == "add":
                item = store_memory(
                    content=content,
                    category=mtype,
                    scope=scope,
                    project_id=project_id if scope == "project" else None,
                    keywords=keywords,
                    importance=importance,
                    source_conv_id=conv_id,
                    v2_confidence=confidence,
                    v2_source_type="inferred",
                    owner_id=owner_id,
                    domain=final_dom,
                )
                existing.append({
                    "id": item.get("id"), "content": content, "category": mtype,
                    "scope": scope, "project_id": project_id if scope == "project" else None,
                    "keywords": keywords,
                })
                stats["add"] += 1
            elif action == "update":
                old_id = str(target.get("id"))
                old_v2 = None
                try:
                    import memory_v2
                    with database.get_connection() as conn:
                        memory_v2.ensure_memory_v2_schema(conn)
                        old_v2 = memory_v2.get_memory_v2(conn, old_id)
                except Exception:
                    old_v2 = None
                emb_blob, emb_model = _compute_embedding_blob(f"{content} {keywords}")
                updated = database.update_memory_by_id(
                    old_id, content, category=mtype, keywords=keywords,
                    importance=importance, source_conv_id=conv_id,
                    embedding=emb_blob, embed_model=emb_model,
                )
                if updated:
                    _mirror_memory_v2(
                        updated,
                        confidence=confidence,
                        source_type="inferred",
                        owner_id=str((old_v2 or {}).get("owner_id") or owner_id or "default"),
                        domain=str((old_v2 or {}).get("domain") or final_dom),
                    )
                    target.update({"content": content, "category": mtype, "keywords": keywords})
                    stats["update"] += 1
                else:
                    stats["skipped"] += 1
            else:  # supersede
                old_id = str(target.get("id"))
                new_id = str(uuid.uuid4())
                old_v2 = None
                try:
                    import memory_v2
                    with database.get_connection() as conn:
                        memory_v2.ensure_memory_v2_schema(conn)
                        old_v2 = memory_v2.get_memory_v2(conn, old_id)
                except Exception:
                    old_v2 = None
                v2_ok = False
                if old_v2 is not None:
                    try:
                        import memory_v2
                        with database.get_connection() as conn:
                            new_v2 = memory_v2.supersede_memory_v2(
                                conn, old_id, content,
                                reason="correction", actor="extract",
                                embedder=_get_v2_embedder(),
                                layer=memory_v2._layer_for_v1_category(mtype, scope),
                                category=mtype,
                                keywords=keywords,
                                importance=importance,
                                confidence=confidence,
                                domain=str(old_v2.get("domain") or final_dom),
                                scope_type=scope,
                                project_id=project_id if scope == "project" else None,
                                owner_id=str(old_v2.get("owner_id") or owner_id or "default"),
                                source_conv_id=conv_id,
                                source_type="inferred",
                            )
                            # Allinea il public_id v2 all'id v1 appena generato
                            # (supersede_memory_v2 crea con id casuale proprio).
                            if new_v2 and str(new_v2.get("public_id")) != new_id:
                                with conn:
                                    conn.execute(
                                        "UPDATE memory_items SET public_id = ? WHERE id = ?",
                                        (new_id, int(new_v2["id"])),
                                    )
                        v2_ok = True
                    except Exception as se:
                        logger.warning("supersede v2 fallito (fallback mirror): %s", se)
                        try:
                            import memory_v2
                            with database.get_connection() as conn:
                                memory_v2.set_memory_status_v2(conn, old_id, "superseded", actor="extract")
                        except Exception:
                            pass
                emb_blob, emb_model = _compute_embedding_blob(f"{content} {keywords}")
                new_item = database.supersede_memory_v1(
                    old_id, new_id, content, category=mtype, scope=scope,
                    project_id=project_id if scope == "project" else None,
                    keywords=keywords, importance=importance, source_conv_id=conv_id,
                    embedding=emb_blob, embed_model=emb_model,
                )
                if not v2_ok:
                    if old_v2 is not None:
                        _mirror_memory_v2(
                            new_item, confidence=confidence, source_type="inferred",
                            owner_id=str(old_v2.get("owner_id") or owner_id or "default"),
                            domain=str(old_v2.get("domain") or final_dom),
                        )
                    else:
                        # solo v1: crea il mirror v2 del nuovo se i flag lo vogliono
                        _mirror_memory_v2(
                            new_item, confidence=confidence, source_type="inferred",
                            owner_id=owner_id, domain=final_dom,
                        )
                existing = [m for m in existing if str(m.get("id")) != old_id]
                existing.append({
                    "id": new_id, "content": content, "category": mtype,
                    "scope": scope, "project_id": project_id if scope == "project" else None,
                    "keywords": keywords,
                })
                stats["supersede"] += 1
        except Exception as oe:
            logger.warning("memory_ops azione=%s fallita (ignorata): %s", action, oe)
            stats["skipped"] += 1

    try:
        database.record_memory_metric(
            "ops", conv_id=str(conv_id or ""),
            facts_count=len(facts or []),
            add_count=stats.get("add", 0),
            update_count=stats.get("update", 0),
            supersede_count=stats.get("supersede", 0),
            noop_count=stats.get("noop", 0),
            skipped_count=stats.get("skipped", 0),
            meta={"domain": active_dom, "project_id": str(project_id or "")},
        )
    except Exception:
        pass
    return stats


def _extraction_candidates(query: str, owner_id: str, limit: int = 5) -> List[Dict[str, Any]]:
    """Top-k ricordi simili da passare all'LLM come contesto per ADD/UPDATE."""
    try:
        import memory_v2
        emb = _get_v2_embedder()
        with database.get_connection() as conn:
            memory_v2.ensure_memory_v2_schema(conn)
            items = memory_v2.search_memory_v2(
                conn,
                query,
                mode="chat",
                owner_id=owner_id,
                domains=["global", "profile", "health", "fitness", "home", "mail", "work", "dev"],
                include_all_projects=True,
                limit=limit,
                record_access=False,
                embedder=emb,
                type_boosts=_INTENT_TYPE_BOOSTS.get(_detect_query_intent(query)),
            )
        return [
            {
                "id": str(it.get("public_id") or ""),
                "category": str(it.get("category") or "fact"),
                "content": " ".join(str(it.get("content") or "").split())[:220],
            }
            for it in items
            if it.get("public_id")
        ]
    except Exception as ce:
        logger.warning("estrazione: candidati simili non disponibili (ignorato): %s", ce)
        return []


_MEMORY_OPS_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "facts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "content": {"type": "string"},
                    "type": {"type": "string", "enum": list(MEMORY_TYPES)},
                    "scope": {"type": "string", "enum": ["global", "project"]},
                    "domain": {
                        "type": "string",
                        "enum": ["global", "profile", "health", "fitness", "home", "mail", "work", "dev"],
                    },
                    "importance": {"type": "integer", "minimum": 1, "maximum": 5},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                    "keywords": {"type": "string"},
                    "supersedes": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": [
                    "content", "type", "scope", "domain", "importance",
                    "confidence", "keywords", "supersedes", "reason",
                ],
                "additionalProperties": False,
            },
        },
        "forget": {"type": "array", "items": {"type": "string"}},
        "session_summary": {"type": "string"},
    },
    "required": ["facts", "forget", "session_summary"],
    "additionalProperties": False,
}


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

    try:
        candidates = await asyncio.to_thread(_extraction_candidates, u_txt, owner_id)
    except Exception:
        candidates = []
    candidates_block = (
        "\n".join(
            f"- id={c['id']} [{c['category']}] {c['content']}" for c in candidates
        )
        if candidates else "(nessuno)"
    )
    proj_hint = f"Progetto attivo: '{project_name}' (id={project_id})" if project_id else "Chat generale (nessun progetto)"

    prompt = (
        "Sei il modulo di Memoria Persistente di OmniLocal AI (metodo Mem0).\n"
        "Analizza SOLO questo turno di conversazione ed estrai esclusivamente fatti DUREVOLI utili nelle chat e nei progetti futuri.\n"
        "Classifica ogni fatto con il campo \"type\" secondo questa tassonomia:\n"
        "- identity: chi e' l'utente (nome, eta', ruolo, dispositivi, lingua)\n"
        "- preference: gusti, stile preferito, abitudini consolidate\n"
        "- goal: obiettivi, piani o intenzioni future dichiarati dall'utente. Un'idea o un desiderio espresso in prima persona dall'utente e' un goal durevole e VA salvato\n"
        "- constraint: vincoli, limiti, allergie, cose da evitare o da non fare\n"
        "- project: stato o fatti di un progetto specifico\n"
        "- decision: scelte tecniche, architetturali o personali gia' prese\n"
        "- rule: regole operative o convenzioni da seguire sempre\n"
        "- fact: altri fatti durevoli non classificabili sopra\n"
        "- episode: evento datato o puntuale\n"
        "Regole:\n"
        "1. Scrivi ogni fatto in terza persona, in italiano, come frase autosufficiente (es. \"L'utente vuole in futuro registrare il cibo che ha in casa e collegare Samsung Health\").\n"
        "2. Non salvare saluti, small talk, domande generiche, errori transitori o prezzi/notizie volatili.\n"
        "3. Non duplicare un fatto identico a un ricordo candidato: omettilo.\n"
        "4. Se un fatto arricchisce un candidato, restituiscilo aggiornato e indica in \"supersedes\" l'id del candidato. Se lo corregge o cambia un valore (es. numero, peso, massimale), indica sempre l'id del candidato in \"supersedes\". Altrimenti lascia \"supersedes\": \"\".\n"
        "5. importance: 1 (banale) - 5 (essenziale). confidence: 0-1 quanto sei sicuro che sia durevole.\n"
        f"\nContesto sessione: {proj_hint} | Titolo chat: {conv_title}\n"
        f"Ricordi candidati simili (per confronto e per il campo supersedes):\n{candidates_block}\n\n"
        f"MESSAGGIO UTENTE:\n{u_txt[:1500]}\n\n"
        f"RISPOSTA ASSISTENTE:\n{a_txt[:1800]}\n\n"
        "Rispondi ESCLUSIVAMENTE con un JSON valido con questa struttura esatta:\n"
        "{\n"
        "  \"facts\": [\n"
        '    {"content": "Fatto in terza persona", "type": "identity|preference|goal|constraint|project|decision|rule|fact|episode", "scope": "global|project", "domain": "global|profile|health|fitness|home|mail|work|dev", "importance": 3, "confidence": 0.8, "keywords": "parole chiave", "supersedes": "", "reason": "breve motivo"}\n'
        "  ],\n"
        '  "forget": ["eventuali concetti che l\'utente ha chiesto di dimenticare"],\n'
        '  "session_summary": "1 frase concisa (max 25 parole) sullo stato attuale di questa chat/progetto"\n'
        "}\n"
        "Se non ci sono fatti nuovi durevoli, usa \"facts\": [], \"forget\": [], e valorizza solo \"session_summary\"."
    )

    # ``server_url`` arriva da llm_target["v1_url"] e include gia' il suffisso /v1.
    base_url = (server_url or "").rstrip("/")
    if base_url.endswith("/v1"):
        base_url = base_url[:-3]

    try:
        parsed = None
        raw_content = ""
        last_err: Optional[Exception] = None
        # Il modello locale a volte produce JSON non valido (virgolette non
        # escapate, newline dentro le stringhe, output troncato): si ritenta
        # una volta con piu' token e un promemoria piu' rigido.
        use_schema = True
        async with httpx.AsyncClient(timeout=45.0) as client:
            for attempt in range(2):
                attempt_prompt = prompt
                if attempt == 1:
                    attempt_prompt = (
                        prompt
                        + "\n\nATTENZIONE: la risposta precedente non era JSON valido. "
                        "Rispondi SOLO con un oggetto JSON valido su una riga per campo, "
                        "senza virgolette letterali non escapate ne' a capo dentro le stringhe. "
                        "Se un fatto contiene virgolette, riscrivilo senza. Non troncare."
                    )
                payload = {
                    "model": model_id or "local-model",
                    "messages": [
                        {"role": "system", "content": "Restituisci solo JSON valido, nessun testo extra."},
                        {"role": "user", "content": attempt_prompt},
                    ],
                    "temperature": 0.1,
                    "max_tokens": 600 if attempt == 0 else 1200,
                    "reasoning_effort": "none",
                    "chat_template_kwargs": {"preserve_thinking": False},
                }
                if use_schema:
                    payload["response_format"] = {
                        "type": "json_schema",
                        "json_schema": {"name": "memory_ops", "schema": _MEMORY_OPS_SCHEMA},
                    }
                resp = await client.post(
                    f"{base_url}/v1/chat/completions",
                    headers=headers, json=payload,
                )
                if resp.status_code == 400 and use_schema:
                    # Server senza supporto a response_format/json_schema:
                    # si ripete una volta senza schema (resta il prompt + retry).
                    logger.info("Memoria v1: response_format json_schema rifiutato, riprovo senza")
                    use_schema = False
                    payload.pop("response_format", None)
                    resp = await client.post(
                        f"{base_url}/v1/chat/completions",
                        headers=headers, json=payload,
                    )
                if resp.status_code in (429, 500, 502, 503, 504) and attempt == 0:
                    # Gateway/modello momentaneamente non disponibile (es. 502
                    # durante un ricaricamento): un solo ritentativo breve.
                    logger.warning("Memoria v1: HTTP %s dal server LLM, ritento tra 2s",
                                   resp.status_code)
                    await asyncio.sleep(2.0)
                    resp = await client.post(
                        f"{base_url}/v1/chat/completions",
                        headers=headers, json=payload,
                    )
                if resp.status_code != 200:
                    raise RuntimeError(f"HTTP {resp.status_code}")
                raw_content = resp.json()["choices"][0]["message"].get("content", "")
                try:
                    parsed = json.loads(_strip_json_fences(raw_content))
                    break
                except json.JSONDecodeError as e:
                    last_err = e
                    logger.warning(f"Memoria v1: JSON estrazione non valido (tentativo {attempt + 1}/2): {e}")
                    continue
        if parsed is None:
            raise last_err or ValueError("JSON estrazione non valido")

        for fg in parsed.get("forget") or []:
            if isinstance(fg, str) and len(fg.strip()) >= 3:
                database.delete_memories_matching(fg.strip())

        facts = parsed.get("facts") or []
        if not isinstance(facts, list):
            facts = []
        ops_stats = apply_memory_ops(
            facts,
            conv_id=conv_id,
            project_id=project_id,
            owner_id=owner_id,
            domain=domain,
        )
        logger.info(
            "memory_ops facts=%d add=%d update=%d supersede=%d noop=%d skipped=%d conv=%s",
            len(facts), ops_stats.get("add", 0), ops_stats.get("update", 0),
            ops_stats.get("supersede", 0), ops_stats.get("noop", 0),
            ops_stats.get("skipped", 0), str(conv_id)[:12],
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
        database.record_memory_metric(
            "extraction_error", conv_id=str(conv_id or ""),
            meta={"error": str(e)[:300], "server": str(server_url or "")[:120]},
        )
        if len(u_txt) >= 18 and not re.search(r"\b(btc|bitcoin|meteo|prezzo oggi)\b", u_txt.lower()):
            fallback_sum = f"Richiesta: {u_txt[:110].replace(chr(10), ' ')}"
            database.upsert_conversation_summary(
                conversation_id=conv_id,
                summary=fallback_sum,
                title=conv_title,
                project_id=project_id,
            )
