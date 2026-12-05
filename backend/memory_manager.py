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


def _find_embed_python() -> Optional[str]:
    env_py = os.environ.get("OMNILOCAL_EMBED_PYTHON", "").strip()
    if env_py and Path(env_py).is_file():
        return env_py
    candidates = [
        Path.home() / ".unsloth" / "studio" / "unsloth_studio" / "Scripts" / "python.exe",
        Path.home() / ".unsloth" / "studio" / "unsloth_studio" / "bin" / "python",
        Path(sys.executable),
    ]
    for c in candidates:
        if c.is_file():
            # Verifica rapida esistenza cartella sentence_transformers senza import pesante
            sp_dir = c.parent.parent / "Lib" / "site-packages" / "sentence_transformers"
            sp_posix = c.parent.parent / "lib"
            if sp_dir.is_dir() or any(sp_posix.glob("python*/site-packages/sentence_transformers")):
                return str(c)
    return None


class _NeuralEmbedClient:
    """Client persistente non-bloccante per bge-small-en-v1.5 su CPU tramite embed_worker.py."""

    def __init__(self):
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self._ready = False
        self._starting = False
        self._failed = False
        self._req_id = 0

    def start_background(self):
        with self._lock:
            if self._ready or self._starting or self._failed:
                return
            py_bin = _find_embed_python()
            worker_path = Path(__file__).resolve().parent / "embed_worker.py"
            if not py_bin or not worker_path.is_file():
                self._failed = True
                return
            self._starting = True

        def _boot():
            try:
                flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
                proc = subprocess.Popen(
                    [py_bin, str(worker_path)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    bufsize=1,
                    creationflags=flags,
                )
                first_line = proc.stdout.readline() if proc.stdout else ""
                info = json.loads(first_line) if first_line else {}
                if info.get("ready"):
                    with self._lock:
                        self._proc = proc
                        self._ready = True
                        self._starting = False
                    logger.info(f"Semantic Embedder pronto su CPU: {info.get('model')} ({info.get('dim')}d)")
                    # Backfill vettori neurali sui ricordi esistenti e indicizza progetti
                    try:
                        backfill_missing_embeddings()
                    except Exception as e:
                        logger.debug(f"Backfill embeddings error: {e}")
                    return
                proc.terminate()
                raise RuntimeError(info.get("error", "Worker non pronto"))
            except Exception as e:
                logger.info(f"Embedder neurale opzionale non attivo ({e}); uso vettori NumPy ibridi.")
                with self._lock:
                    self._starting = False
                    self._failed = True

        threading.Thread(target=_boot, daemon=True).start()

    @property
    def is_ready(self) -> bool:
        return self._ready and self._proc is not None and self._proc.poll() is None

    def encode_batch(self, texts: List[str]) -> Optional[List[bytes]]:
        if not texts or not self.is_ready:
            return None
        with self._lock:
            if not self.is_ready:
                return None
            try:
                self._req_id += 1
                rid = self._req_id
                payload = json.dumps({"id": rid, "texts": texts}, ensure_ascii=False) + "\n"
                assert self._proc and self._proc.stdin and self._proc.stdout
                self._proc.stdin.write(payload)
                self._proc.stdin.flush()
                line = self._proc.stdout.readline()
                if not line:
                    raise EOFError("EOF embed_worker")
                res = json.loads(line)
                vecs = res.get("vectors")
                if not isinstance(vecs, list) or len(vecs) != len(texts):
                    return None
                return [np.asarray(v, dtype=np.float32).tobytes() for v in vecs]
            except Exception as e:
                logger.warning(f"Errore embed_worker ({e}), passo a fallback NumPy.")
                self._ready = False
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


def store_memory(
    content: str,
    category: str = "fact",
    scope: str = "global",
    project_id: Optional[str] = None,
    keywords: str = "",
    importance: int = 3,
    source_conv_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Salva o aggiorna un ricordo calcolando subito il vettore semantico locale."""
    embed_input = f"{content} {keywords}".strip()
    emb_bytes, emb_tag = _compute_embedding_blob(embed_input)
    return database.add_or_update_memory(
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
    """Avvia in background CPU embedder + indicizzazione cross-progetto senza bloccare FastAPI."""
    _EMBEDDER.start_background()

    def _init_projects():
        time.sleep(1.5)
        try:
            res = index_all_projects_to_memory(force_scan=False)
            logger.info(f"Indicizzazione cross-progetto iniziale: {res}")
        except Exception as e:
            logger.warning(f"Errore indicizzazione progetti iniziale: {e}")

    threading.Thread(target=_init_projects, daemon=True).start()


def capture_explicit_memory_fast(
    user_message: str,
    conv_id: Optional[str] = None,
    project_id: Optional[str] = None,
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
                    )
                    saved.append(fact)

    # 3. Istruzioni dirette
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
                store_memory(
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
                store_memory(
                    content=pref_body[0].upper() + pref_body[1:],
                    category="preference",
                    scope="global",
                    keywords=" ".join(sorted(_tokenize_query(pref_body))[:10]),
                    importance=4,
                    source_conv_id=conv_id,
                )
                saved.append(pref_body)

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


def build_memory_context(
    query: str,
    conv_id: Optional[str] = None,
    project_id: Optional[str] = None,
    web_focus: bool = False,
    max_facts: int = 24,
    max_summaries: int = 5,
) -> str:
    """
    Costruisce il blocco di memoria persistente cross-chat & cross-progetto unendo:
    1. Core Memory (identita', preferenze, regole permanenti)
    2. Top ricordi semanticamente pertinenti (bge-small-en-v1.5 + NumPy multilingua)
    3. Mappe architetturali dei progetti & riassunti delle sessioni recenti
    """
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
            if re.search(r"(\$\d|\€\d|bitcoin oggi|prezzo attuale|variazione 24)", fact_txt.lower()):
                continue
            raw_scope = str(item.get("scope") or "global").lower()
            scope = "project" if (raw_scope == "project" and project_id) else "global"
            store_memory(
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
        if len(u_txt) >= 18 and not re.search(r"\b(btc|bitcoin|meteo|prezzo oggi)\b", u_txt.lower()):
            fallback_sum = f"Richiesta: {u_txt[:110].replace(chr(10), ' ')}"
            database.upsert_conversation_summary(
                conversation_id=conv_id,
                summary=fallback_sum,
                title=conv_title,
                project_id=project_id,
            )
