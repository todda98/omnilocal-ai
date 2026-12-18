"""Memoria v2 (Fase 1, shadow) per OmniLocal AI.

Questo modulo è volutamente additivo e indipendente dal percorso v1:

* non elimina né riscrive la tabella ``memories``;
* crea schema, eventi, relazioni, embedding e indice FTS5 in tabelle nuove;
* importa i ricordi v1 in modo idempotente;
* offre creazione, correzione/supersede, cancellazione mirata e ricerca ibrida;
* non richiede un modello neurale: senza embedding degrada a FTS5/BM25.

La ricerca è pensata per essere usata in modalità *shadow* finché il dataset
di valutazione non dimostra che può sostituire il recupero v1 nel percorso
principale. I tre ambiti prioritari — progetti, preferenze personali e
conversazioni vocali — sono rappresentati dai preset di recupero e da boost
limitati e bilanciati, non da filtri che escludano gli altri ambiti.
"""

from __future__ import annotations

import hashlib
import json
import array
import math
import operator
import os
import re
import sqlite3
import struct
import unicodedata
import uuid
import zlib
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Protocol, Sequence, Tuple


SCHEMA_VERSION = "2"
DEFAULT_EMBED_MODEL = "intfloat/multilingual-e5-small"
DEFAULT_EMBED_DIM = 384
# Le cosine E5 sono compresse verso l'alto (nel dataset italiano sintetico:
# attesi ~0,83-0,94, migliori irrilevanti spesso ~0,78-0,90). Usarle grezze
# come "pertinenza 0..1" farebbe entrare quasi tutto nel contesto. La
# calibrazione lineare sotto le riporta nella scala dei preset; va
# riverificata su dati reali/shadow prima dell'attivazione.
E5_RELEVANCE_FLOOR = 0.82
E5_RELEVANCE_CEILING = 0.92
# Via semantica top-1 (Fase A, opzionale): oltre ai ricordi ammessi dal
# cancello classico (testuale/FTS o cosine calibrata), ammette al massimo UN
# candidato aggiuntivo la cui cosine grezza E5 supera questa soglia.
# None = via disattivata (comportamento storico della Fase 1).
TOP1_VECTOR_THRESHOLD_DEFAULT = 0.81

# Fase A.1: la via top-1 accetta una policy configurabile (``top1_policy``):
# "cosine" (soglia grezza, equivalente a top1_vector_threshold), "margin"
# (cosine + margine sul secondo candidato), "zscore" (cosine normalizzata sulla
# distribuzione dei candidati), "evidence" (cosine + evidenza lessicale/entità/
# progetto) e "classifier" (regressione logistica leggera sui feature sotto).
TOP1_POLICY_FEATURES = (
    "cosine",
    "margin",
    "zscore",
    "coverage",
    "matched",
    "fts_evidence",
    "project_match",
    "subject_overlap",
)
# Coefficienti del classificatore top-1: popolati dal training offline
# (backend/train_top1_classifier.py) su original+parafrasi con cross-validazione.
# None finché non allenato: la policy "classifier" senza coefficienti solleva
# ValueError invece di ammettere alla cieca.
TOP1_CLASSIFIER_COEFFS: Optional[Dict[str, float]] = None
TOP1_CLASSIFIER_BIAS = -12.0
TOP1_CLASSIFIER_THRESHOLD = 0.5

LAYERS = {"core", "semantic", "episodic", "project", "procedural"}
SCOPE_TYPES = {"global", "project", "agent", "session"}
STATUSES = {"candidate", "active", "superseded", "rejected", "deleted"}
SOURCE_TYPES = {"explicit", "inferred", "tool", "web", "system", "import"}
SENSITIVITIES = {"normal", "personal", "sensitive", "secret"}

# Preset bilanciati per i tre ambiti prioritari. La voce riceve meno token e
# risultati, ma non una memoria di serie B: core/preferenze e progetto attivo
# restano disponibili con gli stessi filtri di pertinenza degli altri preset.
RETRIEVAL_PRESETS: Dict[str, Dict[str, Any]] = {
    "voice": {"limit": 6, "token_budget": 700, "min_relevance": 0.30},
    "chat": {"limit": 10, "token_budget": 1500, "min_relevance": 0.32},
    "agent": {"limit": 16, "token_budget": 3000, "min_relevance": 0.30},
    "project": {"limit": 12, "token_budget": 2200, "min_relevance": 0.30},
}

_STOPWORDS = {
    "a", "ad", "al", "alla", "alle", "allo", "anche", "che", "chi", "ci",
    "come", "con", "cosa", "da", "dal", "dalla", "delle", "del", "dello",
    "di", "dove", "e", "ed", "gli", "il", "in", "io", "la", "le", "lo",
    "ma", "mi", "nel", "nella", "nelle", "non", "o", "per", "piu", "quale",
    "quali", "quando", "se", "si", "sono", "su", "sulla", "sulle", "tra",
    "tu", "un", "una", "uno", "vorrei", "puoi", "dimmi", "spiega", "ricordi",
    "ricorda", "mio", "mia", "miei", "mie", "tuo", "tua", "questo", "questa",
    "questi", "queste", "quello", "quella", "essere", "avere", "fatto",
}

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[_\-.][a-z0-9]+)*")


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def normalize_text(text: str) -> str:
    """Normalizza per hash/confronto: minuscole, senza diacritici, spazi singoli."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    without_marks = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(without_marks.lower().split())


def content_hash(text: str) -> str:
    return hashlib.sha256(normalize_text(text).encode("utf-8")).hexdigest()


def tokenize(text: str, *, remove_stopwords: bool = True) -> List[str]:
    tokens = _TOKEN_RE.findall(normalize_text(text))
    if remove_stopwords:
        tokens = [t for t in tokens if t not in _STOPWORDS and len(t) >= 2]
    return tokens


def estimate_tokens(text: str) -> int:
    """Stima conservativa e indipendente dal tokenizer del modello."""
    return max(1, math.ceil(len(text or "") / 4)) + 8


class EmbeddingProvider(Protocol):
    """Interfaccia minima per provider di embedding.

    Le implementazioni devono distinguere query e documenti: per la famiglia
    E5 questo significa applicare rispettivamente ``query:`` e ``passage:``.
    """

    model_id: str
    dimension: int

    def encode_query(self, text: str) -> List[float]:
        ...

    def encode_passage(self, text: str) -> List[float]:
        ...

    def encode_passages(self, texts: Sequence[str]) -> List[List[float]]:
        ...


def _normalize_vector(values: Sequence[float]) -> List[float]:
    norm = math.sqrt(sum(float(v) * float(v) for v in values))
    if norm <= 1e-12:
        return [0.0 for _ in values]
    return [float(v) / norm for v in values]


@dataclass
class HashingEmbedder:
    """Embedder deterministico per test/valutazione, senza download.

    Non è un sostituto semantico del modello multilingue: combina token,
    prefissi morfologici e trigrammi di caratteri. È utile per verificare la
    pipeline ibrida e per i casi vocali rumorosi con piccoli errori.
    """

    dimension: int = DEFAULT_EMBED_DIM
    model_id: str = "hashing-test-384"
    relevance_floor: float = 0.0
    relevance_ceiling: float = 1.0

    def _encode(self, text: str) -> List[float]:
        vec = [0.0] * self.dimension
        clean = re.sub(r"^(query|passage):\s*", "", normalize_text(text))
        for token in tokenize(clean):
            features = [(f"w:{token}", 2.0)]
            if len(token) >= 5:
                features.append((f"s:{token[:5]}", 1.2))
            if len(token) >= 4:
                padded = f"<{token}>"
                features.extend(
                    (f"g:{padded[i:i + 3]}", 0.30)
                    for i in range(len(padded) - 2)
                )
            for feature, weight in features:
                vec[zlib.crc32(feature.encode("utf-8")) % self.dimension] += weight
        return _normalize_vector(vec)

    def encode_query(self, text: str) -> List[float]:
        return self._encode(text)

    def encode_passage(self, text: str) -> List[float]:
        return self._encode(text)

    def encode_passages(self, texts: Sequence[str]) -> List[List[float]]:
        return [self.encode_passage(t) for t in texts]


class SentenceTransformerEmbedder:
    """Provider opzionale per ``intfloat/multilingual-e5-small``.

    L'import di sentence-transformers e il caricamento del modello sono lazy:
    importare questo modulo o eseguire i test non scarica nulla. Per impostazione
    predefinita usa solo file locali; impostare ``local_files_only=False`` è una
    scelta esplicita del chiamante.
    """

    def __init__(
        self,
        model_id: str = DEFAULT_EMBED_MODEL,
        *,
        device: str = "cpu",
        dtype: str = "float32",
        local_files_only: bool = True,
        revision: Optional[str] = None,
    ) -> None:
        normalized_device = (device or "cpu").strip().lower()
        if normalized_device != "cpu" and not re.fullmatch(r"cuda(?::\d+)?", normalized_device):
            raise ValueError(
                f"device non valido: {device!r}; usa 'cpu', 'cuda' o 'cuda:N'"
            )
        normalized_dtype = (dtype or "float32").strip().lower()
        dtype_aliases = {"fp32": "float32", "fp16": "float16"}
        normalized_dtype = dtype_aliases.get(normalized_dtype, normalized_dtype)
        if normalized_dtype not in {"float32", "float16"}:
            raise ValueError(
                f"dtype non valido: {dtype!r}; usa 'float32' o 'float16'"
            )
        if normalized_dtype == "float16" and normalized_device == "cpu":
            raise ValueError(
                "dtype float16 è supportato solo su CUDA; su CPU usa float32"
            )
        self.model_id = model_id
        self.device = normalized_device
        self.dtype = normalized_dtype
        self.local_files_only = local_files_only
        self.revision = revision
        self.dimension = DEFAULT_EMBED_DIM
        self.relevance_floor = E5_RELEVANCE_FLOOR
        self.relevance_ceiling = E5_RELEVANCE_CEILING
        self._model = None

    def _load(self):
        if self._model is None:
            import torch

            if self.device.startswith("cuda") and not torch.cuda.is_available():
                raise RuntimeError(
                    "CUDA richiesta per gli embedding E5 ma torch.cuda.is_available() "
                    "è False. Controlla driver NVIDIA (nvidia-smi) e installa una "
                    "build PyTorch CUDA compatibile con la GPU; per Tesla V100 "
                    "(sm_70) evita build CUDA 13 e usa per esempio cu126. "
                    "Nessun fallback automatico a CPU è stato applicato."
                )

            from sentence_transformers import SentenceTransformer

            kwargs: Dict[str, Any] = {}
            if self.revision:
                kwargs["revision"] = self.revision
            if self.dtype == "float16":
                # Esplicito e solo CUDA (validato in __init__): su V100 usa i
                # Tensor Core FP16 senza cambiare il comportamento CPU/FP32.
                kwargs["model_kwargs"] = {"torch_dtype": torch.float16}
            self._model = SentenceTransformer(
                self.model_id,
                device=self.device,
                local_files_only=self.local_files_only,
                **kwargs,
            )
            get_dimension = getattr(
                self._model, "get_embedding_dimension", None
            ) or getattr(
                self._model, "get_sentence_embedding_dimension", None
            )
            dim = get_dimension() if get_dimension else None
            if dim:
                self.dimension = int(dim)
        return self._model

    def _encode(self, texts: Sequence[str]) -> List[List[float]]:
        model = self._load()
        vectors = model.encode(
            list(texts),
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [_normalize_vector([float(v) for v in vec]) for vec in vectors]

    def encode_query(self, text: str) -> List[float]:
        return self._encode([f"query: {text}"])[0]

    def encode_passage(self, text: str) -> List[float]:
        return self._encode([f"passage: {text}"])[0]

    def encode_passages(self, texts: Sequence[str]) -> List[List[float]]:
        if not texts:
            return []
        return self._encode([f"passage: {t}" for t in texts])


def embedding_provider_from_env() -> Optional[SentenceTransformerEmbedder]:
    """Crea il provider E5 solo se esplicitamente abilitato via ambiente.

    Variabili:
    - ``OMNILOCAL_MEMORY_V2_EMBEDDINGS=on``
    - ``OMNILOCAL_MEMORY_V2_EMBED_MODEL`` (default multilingual-e5-small)
    - ``OMNILOCAL_MEMORY_V2_EMBED_DEVICE`` (default cpu; oppure cuda/cuda:N)
    - ``OMNILOCAL_MEMORY_V2_EMBED_DTYPE`` (default float32; float16 solo CUDA)
    - ``OMNILOCAL_MEMORY_V2_EMBED_LOCAL_ONLY`` (default on)
    - ``OMNILOCAL_MEMORY_V2_EMBED_REVISION`` (commit HF opzionale/fissato)
    """
    if os.environ.get("OMNILOCAL_MEMORY_V2_EMBEDDINGS", "").strip().lower() not in {
        "1", "on", "true", "yes",
    }:
        return None
    local_only = os.environ.get(
        "OMNILOCAL_MEMORY_V2_EMBED_LOCAL_ONLY", "on"
    ).strip().lower() not in {"0", "off", "false", "no"}
    return SentenceTransformerEmbedder(
        os.environ.get("OMNILOCAL_MEMORY_V2_EMBED_MODEL", DEFAULT_EMBED_MODEL),
        device=os.environ.get("OMNILOCAL_MEMORY_V2_EMBED_DEVICE", "cpu"),
        dtype=os.environ.get("OMNILOCAL_MEMORY_V2_EMBED_DTYPE", "float32"),
        local_files_only=local_only,
        revision=os.environ.get("OMNILOCAL_MEMORY_V2_EMBED_REVISION") or None,
    )


def serialize_vector(vector: Sequence[float]) -> bytes:
    values = _normalize_vector(vector)
    return struct.pack(f"<{len(values)}f", *values)


def deserialize_vector(blob: bytes, dimension: Optional[int] = None) -> List[float]:
    if not blob or len(blob) % 4:
        return []
    count = len(blob) // 4
    if dimension is not None and count != dimension:
        return []
    values = array.array("f")
    values.frombytes(blob)
    if struct.pack("@f", 1.0) != struct.pack("<f", 1.0):
        values.byteswap()
    return values.tolist()


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or len(a) != len(b):
        return 0.0
    return float(sum(map(operator.mul, a, b)))


def calibrate_vector_relevance(
    similarity: float, floor: float = 0.0, ceiling: float = 1.0
) -> float:
    """Mappa una cosine nella scala di pertinenza 0..1 dei preset."""
    if ceiling <= floor:
        return max(0.0, min(1.0, similarity))
    return max(0.0, min(1.0, (similarity - floor) / (ceiling - floor)))


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type IN ('table','view') AND name = ?",
        (name,),
    ).fetchone()
    return row is not None


def _fts_available(conn: sqlite3.Connection) -> bool:
    if _table_exists(conn, "memory_fts"):
        return True
    row = conn.execute(
        "SELECT value FROM memory_schema_meta WHERE key = 'fts5_available'"
    ).fetchone() if _table_exists(conn, "memory_schema_meta") else None
    return bool(row and row[0] == "1")


def ensure_memory_v2_schema(conn: sqlite3.Connection) -> Dict[str, Any]:
    """Crea/migra lo schema v2 in modo additivo e idempotente."""
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    # Percorso rapido idempotente: create/search chiamano ensure spesso e non
    # devono rieseguire DDL e conteggi a ogni operazione.
    if _table_exists(conn, "memory_schema_meta") and _table_exists(conn, "memory_items"):
        meta = {
            row[0]: row[1]
            for row in conn.execute(
                "SELECT key, value FROM memory_schema_meta "
                "WHERE key IN ('schema_version', 'fts5_available')"
            )
        }
        if meta.get("schema_version") == SCHEMA_VERSION:
            return {
                "schema_version": SCHEMA_VERSION,
                "fts5_available": meta.get("fts5_available") == "1",
            }
    with conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS memory_schema_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS memory_items (
                id INTEGER PRIMARY KEY,
                public_id TEXT NOT NULL UNIQUE,
                layer TEXT NOT NULL CHECK (layer IN ('core','semantic','episodic','project','procedural')),
                category TEXT NOT NULL DEFAULT 'fact',
                scope_type TEXT NOT NULL DEFAULT 'global'
                    CHECK (scope_type IN ('global','project','agent','session')),
                project_id TEXT,
                agent_id TEXT,
                owner_id TEXT NOT NULL DEFAULT 'default',
                domain TEXT NOT NULL DEFAULT 'global',
                subject TEXT,
                content TEXT NOT NULL,
                normalized_content TEXT NOT NULL,
                keywords TEXT NOT NULL DEFAULT '',
                importance INTEGER NOT NULL DEFAULT 3 CHECK (importance BETWEEN 1 AND 5),
                confidence REAL NOT NULL DEFAULT 0.8 CHECK (confidence BETWEEN 0 AND 1),
                status TEXT NOT NULL DEFAULT 'active'
                    CHECK (status IN ('candidate','active','superseded','rejected','deleted')),
                source_type TEXT NOT NULL
                    CHECK (source_type IN ('explicit','inferred','tool','web','system','import')),
                source_conv_id TEXT,
                source_message_id TEXT,
                source_quote TEXT,
                sensitivity TEXT NOT NULL DEFAULT 'normal'
                    CHECK (sensitivity IN ('normal','personal','sensitive','secret')),
                valid_from TEXT,
                valid_until TEXT,
                supersedes_id INTEGER REFERENCES memory_items(id),
                superseded_by_id INTEGER REFERENCES memory_items(id),
                content_hash TEXT NOT NULL,
                access_count INTEGER NOT NULL DEFAULT 0,
                last_accessed_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_memory_v2_scope_status
                ON memory_items(scope_type, project_id, agent_id, status);
            CREATE INDEX IF NOT EXISTS idx_memory_v2_layer_category
                ON memory_items(layer, category, status);
            CREATE INDEX IF NOT EXISTS idx_memory_v2_validity
                ON memory_items(status, valid_from, valid_until);
            CREATE INDEX IF NOT EXISTS idx_memory_v2_hash
                ON memory_items(content_hash);
            CREATE INDEX IF NOT EXISTS idx_memory_v2_subject
                ON memory_items(subject, status);

            CREATE TABLE IF NOT EXISTS memory_events (
                id INTEGER PRIMARY KEY,
                memory_id INTEGER REFERENCES memory_items(id) ON DELETE CASCADE,
                event_type TEXT NOT NULL,
                actor TEXT NOT NULL,
                reason TEXT,
                before_json TEXT,
                after_json TEXT,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_memory_events_memory
                ON memory_events(memory_id, created_at);

            CREATE TABLE IF NOT EXISTS memory_links (
                from_memory_id INTEGER NOT NULL REFERENCES memory_items(id) ON DELETE CASCADE,
                to_memory_id INTEGER NOT NULL REFERENCES memory_items(id) ON DELETE CASCADE,
                relation TEXT NOT NULL CHECK (
                    relation IN ('supports','contradicts','supersedes','derived_from','related_to')
                ),
                confidence REAL NOT NULL DEFAULT 1.0 CHECK (confidence BETWEEN 0 AND 1),
                created_at TEXT NOT NULL,
                PRIMARY KEY (from_memory_id, to_memory_id, relation)
            );

            CREATE TABLE IF NOT EXISTS memory_embeddings (
                memory_id INTEGER NOT NULL REFERENCES memory_items(id) ON DELETE CASCADE,
                model_id TEXT NOT NULL,
                dimension INTEGER NOT NULL,
                vector BLOB NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (memory_id, model_id)
            );
            CREATE INDEX IF NOT EXISTS idx_memory_embeddings_model
                ON memory_embeddings(model_id, memory_id);
            """
        )

        fts_ok = _table_exists(conn, "memory_fts")
        if not fts_ok:
            try:
                conn.execute(
                    """
                    CREATE VIRTUAL TABLE memory_fts USING fts5(
                        content,
                        keywords,
                        subject,
                        content='memory_items',
                        content_rowid='id',
                        tokenize='unicode61 remove_diacritics 2'
                    )
                    """
                )
                fts_ok = True
            except sqlite3.OperationalError:
                fts_ok = False

        if fts_ok:
            conn.executescript(
                """
                CREATE TRIGGER IF NOT EXISTS memory_items_ai
                AFTER INSERT ON memory_items BEGIN
                    INSERT INTO memory_fts(rowid, content, keywords, subject)
                    VALUES (new.id, new.content, new.keywords, COALESCE(new.subject, ''));
                END;

                CREATE TRIGGER IF NOT EXISTS memory_items_ad
                AFTER DELETE ON memory_items BEGIN
                    INSERT INTO memory_fts(memory_fts, rowid, content, keywords, subject)
                    VALUES ('delete', old.id, old.content, old.keywords, COALESCE(old.subject, ''));
                END;

                CREATE TRIGGER IF NOT EXISTS memory_items_au
                AFTER UPDATE OF content, keywords, subject ON memory_items BEGIN
                    INSERT INTO memory_fts(memory_fts, rowid, content, keywords, subject)
                    VALUES ('delete', old.id, old.content, old.keywords, COALESCE(old.subject, ''));
                    INSERT INTO memory_fts(rowid, content, keywords, subject)
                    VALUES (new.id, new.content, new.keywords, COALESCE(new.subject, ''));
                END;
                """
            )
            # Se l'indice è stato creato dopo gli item (o è incoerente), rebuild
            # è idempotente. Il confronto evita lavoro inutile a ogni avvio.
            item_count = conn.execute("SELECT COUNT(*) FROM memory_items").fetchone()[0]
            try:
                fts_count = conn.execute("SELECT COUNT(*) FROM memory_fts").fetchone()[0]
            except sqlite3.OperationalError:
                fts_count = -1
            if item_count != fts_count:
                conn.execute("INSERT INTO memory_fts(memory_fts) VALUES ('rebuild')")

        existing_cols = {
            row[1]
            for row in conn.execute("PRAGMA table_info(memory_items)").fetchall()
        }
        if "owner_id" not in existing_cols:
            conn.execute("ALTER TABLE memory_items ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'default'")
        if "domain" not in existing_cols:
            conn.execute("ALTER TABLE memory_items ADD COLUMN domain TEXT NOT NULL DEFAULT 'global'")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_memory_v2_owner_domain "
            "ON memory_items(owner_id, domain, status)"
        )

        conn.execute(
            "INSERT INTO memory_schema_meta(key, value) VALUES ('schema_version', ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (SCHEMA_VERSION,),
        )
        conn.execute(
            "INSERT INTO memory_schema_meta(key, value) VALUES ('fts5_available', ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            ("1" if fts_ok else "0",),
        )
    return {"schema_version": SCHEMA_VERSION, "fts5_available": fts_ok}


def _validate_choice(name: str, value: str, allowed: set) -> str:
    value = (value or "").strip().lower()
    if value not in allowed:
        raise ValueError(f"{name} non valido: {value!r}")
    return value


def _default_status(source_type: str, category: str, sensitivity: str) -> str:
    if source_type == "web":
        return "candidate"
    if source_type == "inferred" and (
        category in {"identity", "rule"} or sensitivity in {"personal", "sensitive"}
    ):
        return "candidate"
    return "active"


def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    return dict(row)


def _record_event(
    conn: sqlite3.Connection,
    memory_id: Optional[int],
    event_type: str,
    *,
    actor: str = "system",
    reason: Optional[str] = None,
    before: Optional[Dict[str, Any]] = None,
    after: Optional[Dict[str, Any]] = None,
    created_at: Optional[str] = None,
) -> None:
    conn.execute(
        """
        INSERT INTO memory_events(
            memory_id, event_type, actor, reason, before_json, after_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            memory_id,
            event_type,
            actor,
            reason,
            json.dumps(before, ensure_ascii=False) if before is not None else None,
            json.dumps(after, ensure_ascii=False) if after is not None else None,
            created_at or _utcnow_iso(),
        ),
    )


def get_memory_v2(
    conn: sqlite3.Connection, public_id: str
) -> Optional[Dict[str, Any]]:
    ensure_memory_v2_schema(conn)
    row = conn.execute(
        "SELECT * FROM memory_items WHERE public_id = ?", (public_id,)
    ).fetchone()
    return _row_to_dict(row) if row else None


def set_memory_embedding(
    conn: sqlite3.Connection,
    public_id: str,
    vector: Sequence[float],
    model_id: str,
) -> bool:
    ensure_memory_v2_schema(conn)
    row = conn.execute(
        "SELECT id FROM memory_items WHERE public_id = ?", (public_id,)
    ).fetchone()
    if not row:
        return False
    values = _normalize_vector(vector)
    with conn:
        conn.execute(
            """
            INSERT INTO memory_embeddings(memory_id, model_id, dimension, vector, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(memory_id, model_id) DO UPDATE SET
                dimension = excluded.dimension,
                vector = excluded.vector,
                created_at = excluded.created_at
            """,
            (row[0], model_id, len(values), serialize_vector(values), _utcnow_iso()),
        )
    return True


def create_memory_v2(
    conn: sqlite3.Connection,
    content: str,
    *,
    public_id: Optional[str] = None,
    layer: str = "semantic",
    category: str = "fact",
    scope_type: str = "global",
    project_id: Optional[str] = None,
    agent_id: Optional[str] = None,
    owner_id: str = "default",
    domain: str = "global",
    subject: Optional[str] = None,
    keywords: str = "",
    importance: int = 3,
    confidence: float = 0.8,
    status: Optional[str] = None,
    source_type: str = "explicit",
    source_conv_id: Optional[str] = None,
    source_message_id: Optional[str] = None,
    source_quote: Optional[str] = None,
    sensitivity: str = "normal",
    valid_from: Optional[str] = None,
    valid_until: Optional[str] = None,
    supersedes_id: Optional[int] = None,
    created_at: Optional[str] = None,
    updated_at: Optional[str] = None,
    embedder: Optional[EmbeddingProvider] = None,
    embedding: Optional[Sequence[float]] = None,
    embedding_model_id: Optional[str] = None,
    actor: str = "system",
    deduplicate: bool = True,
) -> Dict[str, Any]:
    """Crea un ricordo v2; duplicati esatti nello stesso ambito sono riusati."""
    ensure_memory_v2_schema(conn)
    clean = " ".join((content or "").strip().split())
    if not clean:
        raise ValueError("Contenuto memoria vuoto")
    layer = _validate_choice("layer", layer, LAYERS)
    scope_type = _validate_choice("scope_type", scope_type, SCOPE_TYPES)
    source_type = _validate_choice("source_type", source_type, SOURCE_TYPES)
    sensitivity = _validate_choice("sensitivity", sensitivity, SENSITIVITIES)
    if sensitivity == "secret":
        raise ValueError("I segreti non devono essere salvati come memorie")
    category = (category or "fact").strip().lower() or "fact"
    clean_owner = (owner_id or "default").strip() or "default"
    clean_domain = (domain or "global").strip().lower() or "global"
    if status is None:
        status = _default_status(source_type, category, sensitivity)
    status = _validate_choice("status", status, STATUSES)
    importance = max(1, min(5, int(importance or 3)))
    confidence = max(0.0, min(1.0, float(confidence)))
    digest = content_hash(clean)
    now = _utcnow_iso()
    created_at = created_at or now
    updated_at = updated_at or created_at

    if public_id:
        existing = get_memory_v2(conn, public_id)
        if existing:
            existing["deduplicated"] = True
            return existing

    if deduplicate and status in {"active", "candidate"}:
        row = conn.execute(
            """
            SELECT * FROM memory_items
            WHERE content_hash = ? AND scope_type = ?
              AND COALESCE(project_id, '') = COALESCE(?, '')
              AND COALESCE(agent_id, '') = COALESCE(?, '')
              AND COALESCE(owner_id, 'default') = ?
              AND COALESCE(domain, 'global') = ?
              AND status IN ('active', 'candidate')
            ORDER BY CASE status WHEN 'active' THEN 0 ELSE 1 END, updated_at DESC
            LIMIT 1
            """,
            (digest, scope_type, project_id, agent_id, clean_owner, clean_domain),
        ).fetchone()
        if row:
            result = _row_to_dict(row)
            result["deduplicated"] = True
            return result

    public_id = public_id or str(uuid.uuid4())
    with conn:
        cursor = conn.execute(
            """
            INSERT INTO memory_items(
                public_id, layer, category, scope_type, project_id, agent_id,
                owner_id, domain, subject, content, normalized_content, keywords,
                importance, confidence, status, source_type, source_conv_id,
                source_message_id, source_quote, sensitivity, valid_from,
                valid_until, supersedes_id, content_hash, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                public_id, layer, category, scope_type, project_id, agent_id,
                clean_owner, clean_domain, subject, clean, normalize_text(clean),
                keywords or "", importance, confidence, status, source_type,
                source_conv_id, source_message_id, source_quote, sensitivity,
                valid_from, valid_until, supersedes_id, digest, created_at, updated_at,
            ),
        )
        memory_id = int(cursor.lastrowid)
        _record_event(
            conn, memory_id, "created", actor=actor,
            after={"public_id": public_id, "status": status, "source_type": source_type},
            created_at=created_at,
        )

    vector = embedding
    model_id = embedding_model_id
    if vector is None and embedder is not None:
        vector = embedder.encode_passage(f"{clean} {keywords}".strip())
        model_id = model_id or embedder.model_id
    if vector is not None:
        set_memory_embedding(conn, public_id, vector, model_id or DEFAULT_EMBED_MODEL)

    result = get_memory_v2(conn, public_id)
    assert result is not None
    result["deduplicated"] = False
    return result


def _layer_for_v1_category(category: str, scope: str) -> str:
    category = (category or "fact").lower()
    # Punto 4: goal e constraint sono ricordi durevoli ad alta priorita'
    # (sempre rilevanti per il comportamento dell'assistente) -> core.
    # decision resta semantic (o project se legata a un progetto via scope).
    if category in {"identity", "preference", "rule", "goal", "constraint"}:
        return "core"
    if category == "project" or scope == "project":
        return "project"
    if category == "episode":
        return "episodic"
    return "semantic"


def backfill_v1_category_layers(conn: sqlite3.Connection) -> int:
    """Allinea i layer v2 esistenti alla mappa aggiornata (goal/constraint -> core)."""
    ensure_memory_v2_schema(conn)
    now = _utcnow_iso()
    with conn:
        cur = conn.execute(
            """
            UPDATE memory_items
            SET layer = 'core', updated_at = ?
            WHERE category IN ('goal', 'constraint')
              AND layer = 'semantic'
              AND status IN ('active', 'candidate')
            """,
            (now,),
        )
    return int(cur.rowcount or 0)


def import_v1_memories(
    conn: sqlite3.Connection,
    *,
    confidence: float = 0.65,
) -> Dict[str, int]:
    """Importa ``memories`` v1 senza duplicati e senza modificarla."""
    ensure_memory_v2_schema(conn)
    if not _table_exists(conn, "memories"):
        return {"total": 0, "imported": 0, "skipped": 0}

    columns = {row[1] for row in conn.execute("PRAGMA table_info(memories)")}
    wanted = [
        "id", "scope", "project_id", "category", "content", "keywords",
        "importance", "source_conv_id", "embedding", "embed_model",
        "created_at", "updated_at",
    ]
    selected = [c for c in wanted if c in columns]
    rows = conn.execute(f"SELECT {', '.join(selected)} FROM memories").fetchall()
    imported = 0
    skipped = 0
    for raw in rows:
        row = dict(raw)
        public_id = str(row.get("id") or "")
        if not public_id or get_memory_v2(conn, public_id):
            skipped += 1
            continue
        scope = (row.get("scope") or "global").lower()
        project_id = row.get("project_id")
        scope_type = "project" if scope == "project" and project_id else "global"
        category = (row.get("category") or "fact").lower()
        created = create_memory_v2(
            conn,
            row.get("content") or "",
            public_id=public_id,
            layer=_layer_for_v1_category(category, scope),
            category=category,
            scope_type=scope_type,
            project_id=project_id,
            keywords=row.get("keywords") or "",
            importance=int(row.get("importance") or 3),
            confidence=confidence,
            status="active",
            source_type="import",
            source_conv_id=row.get("source_conv_id"),
            created_at=row.get("created_at") or _utcnow_iso(),
            updated_at=row.get("updated_at") or row.get("created_at") or _utcnow_iso(),
            actor="migration",
            deduplicate=False,
        )
        blob = row.get("embedding")
        model = (row.get("embed_model") or "").strip()
        if blob and model and len(blob) % 4 == 0:
            vector = deserialize_vector(blob)
            if vector:
                set_memory_embedding(conn, created["public_id"], vector, model)
        imported += 1
    return {"total": len(rows), "imported": imported, "skipped": skipped}


def supersede_memory_v2(
    conn: sqlite3.Connection,
    public_id: str,
    new_content: str,
    *,
    reason: str = "correction",
    actor: str = "user",
    embedder: Optional[EmbeddingProvider] = None,
    embedding: Optional[Sequence[float]] = None,
    embedding_model_id: Optional[str] = None,
    **overrides: Any,
) -> Dict[str, Any]:
    """Crea la versione corretta e marca la precedente come superata."""
    ensure_memory_v2_schema(conn)
    old = get_memory_v2(conn, public_id)
    if not old:
        raise KeyError(f"Memoria non trovata: {public_id}")
    if content_hash(new_content) == old["content_hash"]:
        old["deduplicated"] = True
        return old

    now = _utcnow_iso()
    fields = {
        "layer": old["layer"],
        "category": old["category"],
        "scope_type": old["scope_type"],
        "project_id": old["project_id"],
        "agent_id": old["agent_id"],
        "subject": old["subject"],
        "keywords": old["keywords"],
        "importance": old["importance"],
        "confidence": max(float(old["confidence"]), 0.95),
        "status": "active",
        "source_type": "explicit",
        "sensitivity": old["sensitivity"],
        "valid_from": now,
        "valid_until": None,
    }
    fields.update(overrides)
    new = create_memory_v2(
        conn,
        new_content,
        supersedes_id=int(old["id"]),
        embedder=embedder,
        embedding=embedding,
        embedding_model_id=embedding_model_id,
        actor=actor,
        **fields,
    )
    if int(new["id"]) == int(old["id"]):
        return new
    with conn:
        conn.execute(
            """
            UPDATE memory_items
            SET status = 'superseded', superseded_by_id = ?,
                valid_until = COALESCE(valid_until, ?), updated_at = ?
            WHERE id = ?
            """,
            (new["id"], now, now, old["id"]),
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO memory_links(
                from_memory_id, to_memory_id, relation, confidence, created_at
            ) VALUES (?, ?, 'supersedes', 1.0, ?)
            """,
            (new["id"], old["id"], now),
        )
        _record_event(
            conn, int(old["id"]), "superseded", actor=actor, reason=reason,
            before={"status": old["status"]},
            after={"status": "superseded", "superseded_by": new["public_id"]},
            created_at=now,
        )
        _record_event(
            conn, int(new["id"]), "corrected", actor=actor, reason=reason,
            after={"supersedes": public_id}, created_at=now,
        )
    result = get_memory_v2(conn, new["public_id"])
    assert result is not None
    return result


def delete_memory_v2(
    conn: sqlite3.Connection,
    public_id: str,
    *,
    hard: bool = True,
    actor: str = "user",
) -> bool:
    """Cancella un solo ricordo per ID.

    Con ``hard=True`` rimuove anche embedding, relazioni ed eventi contenenti
    metadati del ricordo; il trigger FTS rimuove il testo dall'indice.
    """
    ensure_memory_v2_schema(conn)
    row = conn.execute(
        "SELECT id FROM memory_items WHERE public_id = ?", (public_id,)
    ).fetchone()
    if not row:
        return False
    memory_id = int(row[0])
    with conn:
        if hard:
            conn.execute("DELETE FROM memory_embeddings WHERE memory_id = ?", (memory_id,))
            conn.execute(
                "DELETE FROM memory_links WHERE from_memory_id = ? OR to_memory_id = ?",
                (memory_id, memory_id),
            )
            conn.execute("DELETE FROM memory_events WHERE memory_id = ?", (memory_id,))
            conn.execute(
                "UPDATE memory_items SET supersedes_id = NULL WHERE supersedes_id = ?",
                (memory_id,),
            )
            conn.execute(
                "UPDATE memory_items SET superseded_by_id = NULL WHERE superseded_by_id = ?",
                (memory_id,),
            )
            conn.execute("DELETE FROM memory_items WHERE id = ?", (memory_id,))
        else:
            now = _utcnow_iso()
            conn.execute(
                "UPDATE memory_items SET status = 'deleted', updated_at = ? WHERE id = ?",
                (now, memory_id),
            )
            conn.execute("DELETE FROM memory_embeddings WHERE memory_id = ?", (memory_id,))
            _record_event(conn, memory_id, "deleted", actor=actor, created_at=now)
    return True


def set_memory_status_v2(
    conn: sqlite3.Connection,
    public_id: str,
    status: str,
    *,
    actor: str = "user",
) -> Optional[Dict[str, Any]]:
    ensure_memory_v2_schema(conn)
    status = _validate_choice("status", status, STATUSES)
    old = get_memory_v2(conn, public_id)
    if not old:
        return None
    now = _utcnow_iso()
    event = {"active": "confirmed", "rejected": "rejected"}.get(status, "status_changed")
    with conn:
        conn.execute(
            "UPDATE memory_items SET status = ?, updated_at = ? WHERE id = ?",
            (status, now, old["id"]),
        )
        _record_event(
            conn, int(old["id"]), event, actor=actor,
            before={"status": old["status"]}, after={"status": status}, created_at=now,
        )
    return get_memory_v2(conn, public_id)


def backfill_memory_embeddings(
    conn: sqlite3.Connection,
    embedder: EmbeddingProvider,
    *,
    limit: int = 500,
) -> int:
    ensure_memory_v2_schema(conn)
    rows = conn.execute(
        """
        SELECT m.public_id, m.content, m.keywords
        FROM memory_items m
        LEFT JOIN memory_embeddings e
          ON e.memory_id = m.id AND e.model_id = ?
        WHERE e.memory_id IS NULL AND m.status IN ('active', 'candidate')
        ORDER BY m.importance DESC, m.updated_at DESC
        LIMIT ?
        """,
        (embedder.model_id, int(limit)),
    ).fetchall()
    if not rows:
        return 0
    vectors = embedder.encode_passages(
        [f"{r['content']} {r['keywords'] or ''}".strip() for r in rows]
    )
    for row, vector in zip(rows, vectors):
        set_memory_embedding(conn, row["public_id"], vector, embedder.model_id)
    return len(rows)


def memory_access_allowed(
    item: Any,
    *,
    agent_id: Optional[str] = None,
    project_id: Optional[str] = None,
    allow_sensitive: bool = False,
) -> bool:
    """Fase F — politica di accesso a un ricordo (pura, testabile).

    Regole (fail-closed):
    - ``secret``: mai accessibile, a nessun chiamante;
    - stato diverso da ``active``: mai (i candidati si vedono solo via API lista);
    - scope ``agent``: solo l'agente proprietario;
    - scope ``project``: solo il progetto proprietario;
    - scope ``session``: mai qui (nessun contesto di sessione in questa API);
    - ``personal``/``sensitive``: mai a un agente, salvo ``allow_sensitive``;
      l'utente diretto (``agent_id=None``) li vede.
    """
    def _get(key, default=None):
        try:
            return item.get(key, default)  # type: ignore[attr-defined]
        except AttributeError:
            return item[key] if key in item else default  # sqlite3.Row

    sensitivity = str(_get("sensitivity") or "normal").lower()
    if sensitivity == "secret":
        return False
    if str(_get("status") or "active") != "active":
        return False
    scope = str(_get("scope_type") or "global").lower()
    if scope == "agent":
        if not agent_id or str(_get("agent_id") or "") != str(agent_id):
            return False
    elif scope == "project":
        if not project_id or str(_get("project_id") or "") != str(project_id):
            return False
    elif scope == "session":
        return False
    if agent_id is not None and not allow_sensitive and sensitivity in ("personal", "sensitive"):
        return False
    return True


def _scope_filter(
    *,
    project_id: Optional[str],
    agent_id: Optional[str],
    include_global: bool,
    include_all_projects: bool,
) -> Tuple[str, List[Any]]:
    clauses: List[str] = []
    params: List[Any] = []
    if include_global:
        clauses.append("m.scope_type = 'global'")
    if include_all_projects:
        clauses.append("m.scope_type = 'project'")
    elif project_id:
        clauses.append("(m.scope_type = 'project' AND m.project_id = ?)")
        params.append(project_id)
    if agent_id:
        clauses.append("(m.scope_type = 'agent' AND m.agent_id = ?)")
        params.append(agent_id)
    if not clauses:
        return "1 = 0", params
    return "(" + " OR ".join(clauses) + ")", params


def _parse_datetime(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _recency_score(updated_at: Optional[str], now: datetime) -> float:
    parsed = _parse_datetime(updated_at)
    if not parsed:
        return 0.0
    age_days = max(0.0, (now - parsed).total_seconds() / 86400.0)
    return math.exp(-age_days / 365.0)


def _normalize_top1_policy(
    top1_vector_threshold: Optional[float],
    top1_policy: Optional[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Unifica i due modi di attivare la via top-1 in una singola policy.

    ``top1_policy`` (dict, Fase A.1) ha la precedenza; ``top1_vector_threshold``
    è lo shorthand storico equivalente alla policy ``{"kind": "cosine"}``.
    ``None``/``None`` = via disattivata.
    """
    if top1_policy is not None:
        policy = dict(top1_policy)
        policy.setdefault("kind", "cosine")
        return policy
    if top1_vector_threshold is not None:
        return {"kind": "cosine", "threshold": float(top1_vector_threshold)}
    return None


def _top1_policy_allows(
    kind: str,
    policy: Dict[str, Any],
    *,
    similarity: float,
    margin: float,
    zscore: float,
    coverage: float,
    matched: int,
    fts_evidence: bool,
    project_match: bool,
    subject_overlap: int,
) -> Tuple[bool, str]:
    """Decisione di ammissione top-1 per la policy indicata.

    Restituisce ``(ammesso, motivo)``. Le soglie sono lette dalla policy; i
    valori di default sono conservativi (nessuna ammissione). L'importance, la
    recency e la confidenza NON entrano: non devono trasformare un irrilevante
    in pertinente (possono al massimo influenzare il ranking a valle).
    """
    if kind == "cosine":
        threshold = float(policy.get("threshold", 1.0))
        if similarity >= threshold:
            return True, (
                "miglior ricordo vettoriale non già ammesso dalla via "
                f"FTS/classica; cosine grezza >= soglia {threshold:.2f}"
            )
        return False, ""
    if kind == "margin":
        threshold = float(policy.get("threshold", 0.0))
        min_margin = float(policy.get("min_margin", 0.0))
        if similarity >= threshold and margin >= min_margin:
            return True, (
                f"cosine >= {threshold:.2f} e margine sul secondo candidato "
                f"non pendente >= {min_margin:.2f}"
            )
        return False, ""
    if kind == "zscore":
        min_zscore = float(policy.get("min_zscore", 0.0))
        min_cosine = float(policy.get("min_cosine", 0.0))
        if zscore >= min_zscore and similarity >= min_cosine:
            return True, (
                f"z-score {zscore:.2f} >= {min_zscore:.2f} sulla distribuzione "
                "delle cosine dei candidati filtrati"
            )
        return False, ""
    if kind == "evidence":
        min_cosine = float(policy.get("min_cosine", 0.0))
        # Default "prova reale": la copertura da sola vale solo se alta
        # (0.0 la disattiverebbe sempre, quindi non è un default sensato).
        min_coverage = float(policy.get("min_coverage", 0.5))
        min_matched = int(policy.get("min_matched", 2))
        min_subject_overlap = int(policy.get("min_subject_overlap", 1))
        if similarity < min_cosine:
            return False, ""
        has_evidence = (
            fts_evidence
            or coverage >= min_coverage
            or matched >= min_matched
            or project_match
            or subject_overlap >= min_subject_overlap
        )
        if has_evidence:
            return True, (
                f"cosine >= {min_cosine:.2f} con evidenza FTS/entità/progetto"
            )
        return False, ""
    if kind == "classifier":
        coeffs = policy.get("coeffs") or TOP1_CLASSIFIER_COEFFS
        if not coeffs:
            raise ValueError(
                "policy top-1 'classifier' senza coefficienti: allenare "
                "TOP1_CLASSIFIER_COEFFS (backend/train_top1_classifier.py)"
            )
        features = {
            "cosine": similarity,
            "margin": margin,
            "zscore": zscore,
            "coverage": coverage,
            "matched": float(matched),
            "fts_evidence": 1.0 if fts_evidence else 0.0,
            "project_match": 1.0 if project_match else 0.0,
            "subject_overlap": float(subject_overlap),
        }
        linear = float(policy.get("bias", TOP1_CLASSIFIER_BIAS))
        for name in TOP1_POLICY_FEATURES:
            linear += float(coeffs.get(name, 0.0)) * features[name]
        if linear >= 30.0:
            probability = 1.0
        elif linear <= -30.0:
            probability = 0.0
        else:
            probability = 1.0 / (1.0 + math.exp(-linear))
        threshold = float(policy.get("threshold", TOP1_CLASSIFIER_THRESHOLD))
        if probability >= threshold:
            return True, f"classificatore top-1: p={probability:.2f} >= {threshold:.2f}"
        return False, ""
    raise ValueError(f"policy top-1 sconosciuta: {kind!r}")


def search_memory_v2(
    conn: sqlite3.Connection,
    query: str,
    *,
    mode: str = "chat",
    project_id: Optional[str] = None,
    agent_id: Optional[str] = None,
    owner_id: str = "default",
    domains: Optional[Iterable[str]] = None,
    include_global: bool = True,
    include_all_projects: bool = False,
    layers: Optional[Iterable[str]] = None,
    categories: Optional[Iterable[str]] = None,
    statuses: Sequence[str] = ("active",),
    limit: Optional[int] = None,
    token_budget: Optional[int] = None,
    min_relevance: Optional[float] = None,
    candidate_pool: int = 50,
    embedder: Optional[EmbeddingProvider] = None,
    query_vector: Optional[Sequence[float]] = None,
    embedding_model_id: Optional[str] = None,
    vector_relevance_floor: Optional[float] = None,
    vector_relevance_ceiling: Optional[float] = None,
    top1_vector_threshold: Optional[float] = None,
    top1_policy: Optional[Dict[str, Any]] = None,
    feature_sink: Optional[Dict[str, Any]] = None,
    now: Optional[datetime] = None,
    record_access: bool = False,
    allow_sensitive: bool = False,
    type_boosts: Optional[Dict[str, float]] = None,
) -> List[Dict[str, Any]]:
    """Ricerca shadow ibrida FTS5/BM25 + vettori con Reciprocal Rank Fusion.

    Filtri sempre applicati: stato, validità temporale e ambito consentito.
    Se non ci sono embedding compatibili, usa solo FTS5 (o un fallback testuale
    se FTS5 non è disponibile nella build SQLite).

    Con ``top1_vector_threshold`` (Fase A) oppure ``top1_policy`` (Fase A.1)
    viene attivata la via semantica top-1: oltre ai ricordi ammessi dal
    cancello classico, ne viene ammesso al massimo UNO in più, secondo la
    policy scelta (``cosine``, ``margin``, ``zscore``, ``evidence``,
    ``classifier``; vedi ``_top1_policy_allows``). ``None`` (default) lascia la
    via disattivata. ``top1_policy`` ha la precedenza sullo shorthand
    ``top1_vector_threshold``. Ogni ricordo selezionato riporta ``admission``
    (via, policy, cosine, margine, z-score, rank) per il debug shadow.

    ``feature_sink`` (opzionale, solo diagnostica): se è un dict, viene
    popolato con la tabella completa dei candidati filtrati (cosine, rank FTS/
    vettoriale, BM25, copertura token, entità/progetto, ammissione) per le
    analisi offline della Fase A.1; non influenza i risultati.
    """
    ensure_memory_v2_schema(conn)
    preset = RETRIEVAL_PRESETS.get(mode, RETRIEVAL_PRESETS["chat"])
    limit = int(limit if limit is not None else preset["limit"])
    token_budget = int(token_budget if token_budget is not None else preset["token_budget"])
    min_relevance = float(
        min_relevance if min_relevance is not None else preset["min_relevance"]
    )
    if limit <= 0 or token_budget <= 0 or not statuses:
        return []
    candidate_pool = max(1, int(candidate_pool))
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now_iso = now.isoformat()

    query_tokens = list(dict.fromkeys(tokenize(query)))
    if not query_tokens and query_vector is None and embedder is None:
        return []

    scope_sql, params = _scope_filter(
        project_id=project_id,
        agent_id=agent_id,
        include_global=include_global,
        include_all_projects=include_all_projects,
    )
    filters = [
        scope_sql,
        "m.status IN (%s)" % ",".join("?" for _ in statuses),
        "(m.valid_from IS NULL OR m.valid_from <= ?)",
        "(m.valid_until IS NULL OR m.valid_until > ?)",
        # Fase F: i segreti non entrano mai in un contesto, nemmeno importati.
        "m.sensitivity != 'secret'",
        "COALESCE(m.owner_id, 'default') = ?",
    ]
    if agent_id is not None and not allow_sensitive:
        filters.append("m.sensitivity NOT IN ('personal', 'sensitive')")
    params.extend(statuses)
    params.extend([now_iso, now_iso])
    params.append((owner_id or "default").strip() or "default")
    if domains is not None:
        dom_values = [str(d).strip().lower() for d in domains if str(d).strip()]
        if not dom_values:
            return []
        filters.append("LOWER(COALESCE(m.domain, 'global')) IN (%s)" % ",".join("?" for _ in dom_values))
        params.extend(dom_values)
    else:
        # Isolamento automatico domini sensibili quando la chat e' generica
        filters.append("LOWER(COALESCE(m.domain, 'global')) NOT IN ('health', 'mail')")
    if layers:
        layer_values = [str(v).lower() for v in layers]
        filters.append("m.layer IN (%s)" % ",".join("?" for _ in layer_values))
        params.extend(layer_values)
    if categories:
        category_values = [str(v).lower() for v in categories]
        filters.append("m.category IN (%s)" % ",".join("?" for _ in category_values))
        params.extend(category_values)
    where_sql = " AND ".join(filters)

    candidates: Dict[int, Dict[str, Any]] = {}

    def add_candidate(row: sqlite3.Row) -> Dict[str, Any]:
        item_id = int(row["id"])
        if item_id not in candidates:
            item = _row_to_dict(row)
            item.update(
                {
                    "fts_rank": None,
                    "vector_rank": None,
                    "vector_similarity": 0.0,
                    "bm25_score": None,
                }
            )
            candidates[item_id] = item
        return candidates[item_id]

    # 1) FTS5/BM25, oppure fallback testuale con copertura token.
    if query_tokens and _fts_available(conn):
        # I token sono già normalizzati e privi di sintassi FTS. OR massimizza
        # il recall; la soglia successiva scarta le corrispondenze deboli.
        match_query = " OR ".join(f'"{token}"' for token in query_tokens)
        rows = conn.execute(
            f"""
            SELECT m.*, bm25(memory_fts, 1.0, 2.0, 3.0) AS bm25_score
            FROM memory_fts
            JOIN memory_items m ON m.id = memory_fts.rowid
            WHERE memory_fts MATCH ? AND {where_sql}
            ORDER BY bm25_score ASC
            LIMIT ?
            """,
            [match_query, *params, int(candidate_pool)],
        ).fetchall()
        for rank, row in enumerate(rows, start=1):
            item = add_candidate(row)
            item["fts_rank"] = rank
            item["bm25_score"] = row["bm25_score"]
    elif query_tokens:
        rows = conn.execute(
            f"SELECT m.* FROM memory_items m WHERE {where_sql}",
            params,
        ).fetchall()
        scored_rows = []
        query_set = set(query_tokens)
        for row in rows:
            text = f"{row['content']} {row['keywords']} {row['subject'] or ''}"
            overlap = len(query_set & set(tokenize(text)))
            if overlap:
                scored_rows.append((overlap, row))
        scored_rows.sort(key=lambda pair: pair[0], reverse=True)
        for rank, (_, row) in enumerate(scored_rows[:candidate_pool], start=1):
            add_candidate(row)["fts_rank"] = rank

    # 2) Vettori, se disponibili. Il confronto è esatto: adeguato alla Fase 1
    # e a un archivio personale; sqlite-vec resta un'ottimizzazione successiva.
    vector = list(query_vector) if query_vector is not None else None
    model_id = embedding_model_id
    if vector is None and embedder is not None:
        vector = embedder.encode_query(query)
        model_id = model_id or embedder.model_id
    if vector_relevance_floor is None:
        vector_relevance_floor = float(
            getattr(embedder, "relevance_floor", E5_RELEVANCE_FLOOR)
            if embedder is not None
            else (E5_RELEVANCE_FLOOR if model_id == DEFAULT_EMBED_MODEL else 0.0)
        )
    if vector_relevance_ceiling is None:
        vector_relevance_ceiling = float(
            getattr(embedder, "relevance_ceiling", E5_RELEVANCE_CEILING)
            if embedder is not None
            else (E5_RELEVANCE_CEILING if model_id == DEFAULT_EMBED_MODEL else 1.0)
        )
    if vector:
        vector_sql = f"""
            SELECT m.*, e.dimension, e.vector, e.model_id AS embedding_model_id
            FROM memory_embeddings e
            JOIN memory_items m ON m.id = e.memory_id
            WHERE {where_sql}
        """
        vector_params = list(params)
        if model_id:
            vector_sql += " AND e.model_id = ?"
            vector_params.append(model_id)
        scored_vectors = []
        for row in conn.execute(vector_sql, vector_params).fetchall():
            stored = deserialize_vector(row["vector"], int(row["dimension"]))
            similarity = cosine_similarity(vector, stored)
            if similarity > 0:
                scored_vectors.append((similarity, row))
        scored_vectors.sort(key=lambda pair: pair[0], reverse=True)
        for rank, (similarity, row) in enumerate(
            scored_vectors[:candidate_pool], start=1
        ):
            item = add_candidate(row)
            # Se esistono più modelli e non è stato scelto uno, conserva il
            # miglior rango/similarità per item.
            if item["vector_rank"] is None or rank < item["vector_rank"]:
                item["vector_rank"] = rank
                item["vector_similarity"] = similarity
                item["embedding_model_id"] = row["embedding_model_id"]

    query_set = set(query_tokens)
    admitted: List[Dict[str, Any]] = []
    for item in candidates.values():
        text_tokens = set(
            tokenize(f"{item['content']} {item['keywords']} {item.get('subject') or ''}")
        )
        matched = len(query_set & text_tokens)
        coverage = matched / len(query_set) if query_set else 0.0
        vector_similarity = max(0.0, float(item["vector_similarity"]))
        vector_relevance = calibrate_vector_relevance(
            vector_similarity,
            float(vector_relevance_floor),
            float(vector_relevance_ceiling),
        )
        relevance = max(coverage, vector_relevance)
        item["_gate"] = {
            "matched": matched,
            "coverage": coverage,
            "vector_relevance": vector_relevance,
            "relevance": relevance,
        }

        # Cancello di pertinenza: evita che una parola generica in una query
        # lunga porti nel contesto ricordi irrilevanti, soprattutto in voce.
        # Per E5 il confronto usa la pertinenza calibrata, non la cosine
        # grezza (quasi sempre >0,45 anche per ricordi irrilevanti).
        strong_enough = (
            len(query_set) <= 2
            or matched >= 2
            or coverage >= 0.5
            or vector_relevance >= 0.50
        )
        if relevance >= min_relevance and strong_enough:
            via = (
                "fts"
                if item["fts_rank"] is not None or coverage > 0.0
                else "vector_classic"
            )
            item["admission"] = {
                "via": via,
                "cosine": round(float(item["vector_similarity"]), 4),
                "coverage": round(coverage, 4),
                "vector_relevance": round(vector_relevance, 4),
                "strong_enough": strong_enough,
                "fts_rank": item["fts_rank"],
                "vector_rank": item["vector_rank"],
                "reason": "ammesso dal cancello classico di pertinenza",
            }
            admitted.append(item)

    # Via semantica top-1 (Fase A; Fase A.1 con policy configurabile):
    # oltre ai ricordi ammessi dal cancello classico, ne ammette al massimo
    # UNO in più tra i non ammessi, secondo la policy. I filtri obbligatori
    # (ambito, stato, validità temporale, sensitività) sono già applicati a
    # monte via SQL e qui ricontrollati in difesa. Nessun duplicato di ciò
    # che la via FTS ha già ammesso; lo slot è unico, senza toccare il
    # punteggio. Importance/recency/confidenza restano fuori dalla decisione di
    # ammissione (possono solo influenzare il ranking a valle).
    policy = _normalize_top1_policy(top1_vector_threshold, top1_policy)
    if policy is not None:
        kind = str(policy.get("kind", "cosine"))
        admitted_tokens = [set(tokenize(it["content"])) for it in admitted]
        admitted_hashes = {it["content_hash"] for it in admitted}
        pending = [
            (max(0.0, float(it["vector_similarity"])), it)
            for it in candidates.values()
            if "admission" not in it
            and max(0.0, float(it["vector_similarity"])) > 0.0
        ]
        # Ordinamento per cosine grezza decrescente: il candidato migliore
        # compete per l'unico slot disponibile.
        pending.sort(key=lambda pair: pair[0], reverse=True)
        # Distribuzione dei candidati per la normalizzazione z-score: cosine
        # su tutti i candidati filtrati con cosine > 0 (non solo i pendenti).
        all_cosines = [
            max(0.0, float(it["vector_similarity"]))
            for it in candidates.values()
            if max(0.0, float(it["vector_similarity"])) > 0.0
        ]
        cos_mean = sum(all_cosines) / len(all_cosines) if all_cosines else 0.0
        if len(all_cosines) > 1:
            variance = sum((c - cos_mean) ** 2 for c in all_cosines) / (
                len(all_cosines) - 1
            )
            cos_std = variance ** 0.5
        else:
            cos_std = 0.0
        for index, (similarity, item) in enumerate(pending):
            # Le policy monotone in cosine possono interrompere appena il
            # candidato migliore è sotto il proprio pavimento.
            if kind == "cosine" and similarity < float(policy.get("threshold", 1.0)):
                break  # sotto soglia: nemmeno i successivi la supererebbero
            if kind == "zscore" and similarity < float(policy.get("min_cosine", 0.0)):
                break
            if kind == "margin" and index > 0:
                # Il margine esprime "il migliore è chiaramente il migliore":
                # se il candidato migliore non lo dimostra, lo slot resta vuoto
                # (gli ultimi pendenti non hanno concorrenti e mentirebbero).
                break
            gate = item["_gate"]
            # Margine sul secondo candidato non pendente (assente => 0.0).
            margin = similarity - (
                pending[index + 1][0] if index + 1 < len(pending) else 0.0
            )
            zscore = (similarity - cos_mean) / cos_std if cos_std >= 1e-9 else 0.0
            fts_evidence = item["fts_rank"] is not None
            project_match = bool(
                project_id and item.get("project_id") == project_id
            )
            subject_overlap = len(
                set(tokenize(item.get("subject") or "")) & query_set
            )
            admit, reason = _top1_policy_allows(
                kind,
                policy,
                similarity=similarity,
                margin=margin,
                zscore=zscore,
                coverage=gate["coverage"],
                matched=gate["matched"],
                fts_evidence=fts_evidence,
                project_match=project_match,
                subject_overlap=subject_overlap,
            )
            if not admit:
                continue
            if item["content_hash"] in admitted_hashes:
                continue
            item_tokens = set(tokenize(item["content"]))
            if any(
                item_tokens and chosen
                and len(item_tokens & chosen) / len(item_tokens | chosen) >= 0.92
                for chosen in admitted_tokens
            ):
                continue  # quasi-duplicato di un ricordo già ammesso
            if item.get("sensitivity") == "secret" or item.get("status") != "active":
                continue  # difesa: mai ammettere segreti o non attivi
            item["admission"] = {
                "via": "top1",
                "policy": kind,
                "cosine": round(similarity, 4),
                "margin": round(margin, 4),
                "zscore": round(zscore, 4),
                "coverage": round(gate["coverage"], 4),
                "matched": gate["matched"],
                "fts_evidence": fts_evidence,
                "project_match": project_match,
                "subject_overlap": subject_overlap,
                "vector_relevance": round(gate["vector_relevance"], 4),
                "vector_rank": item["vector_rank"],
                "fts_rank": item["fts_rank"],
                "reason": reason,
            }
            if kind == "cosine":
                item["admission"]["threshold"] = round(
                    float(policy.get("threshold", 0.0)), 4
                )
            admitted.append(item)
            admitted_tokens.append(item_tokens)
            admitted_hashes.add(item["content_hash"])
            break  # al massimo UN candidato via via semantica

    # Diagnostica Fase A.1 (opzionale): tabella completa dei candidati filtrati
    # con le feature usate dalle policy. Va popolata prima che i "_gate" vengano
    # consumati dal ranking; non modifica in alcun modo i risultati.
    if feature_sink is not None:
        sink_rows: List[Dict[str, Any]] = []
        for item in candidates.values():
            gate = item.get("_gate") or {}
            admission = item.get("admission")
            bm25 = item.get("bm25_score")
            sink_rows.append(
                {
                    "public_id": item["public_id"],
                    "content": item["content"],
                    "category": item["category"],
                    "layer": item["layer"],
                    "scope_type": item.get("scope_type"),
                    "project_id": item.get("project_id"),
                    "subject": item.get("subject"),
                    "cosine": round(max(0.0, float(item["vector_similarity"])), 6),
                    "vector_rank": item["vector_rank"],
                    "fts_rank": item["fts_rank"],
                    "bm25_score": round(bm25, 6) if bm25 is not None else None,
                    "coverage": round(float(gate.get("coverage", 0.0)), 6),
                    "matched": gate.get("matched", 0),
                    "project_match": bool(
                        project_id and item.get("project_id") == project_id
                    ),
                    "subject_overlap": len(
                        set(tokenize(item.get("subject") or "")) & query_set
                    ),
                    "admitted": admission is not None,
                    "via": (admission or {}).get("via"),
                }
            )
        sink_rows.sort(key=lambda row: (-row["cosine"], row["public_id"]))
        feature_sink["candidates"] = sink_rows
        feature_sink["min_relevance"] = min_relevance
        feature_sink["mode"] = mode
        feature_sink["project_id"] = project_id

    ranked: List[Dict[str, Any]] = []
    for item in admitted:
        gate = item.pop("_gate")
        matched = gate["matched"]
        coverage = gate["coverage"]
        vector_relevance = gate["vector_relevance"]
        relevance = gate["relevance"]

        rrf = 0.0
        lists = 0
        if item["fts_rank"]:
            rrf += 1.0 / (60 + int(item["fts_rank"]))
            lists += 1
        if item["vector_rank"]:
            rrf += 1.0 / (60 + int(item["vector_rank"]))
            lists += 1
        rrf_norm = rrf / (lists / 61.0) if lists else 0.0

        project_boost = 0.05 if project_id and item.get("project_id") == project_id else 0.0
        # Preferenze/regole core e contesto progetto hanno peso simile: nessuno
        # dei tre ambiti prioritari deve schiacciare gli altri.
        personal_boost = 0.04 if item["layer"] == "core" or item["category"] in {
            "identity", "preference", "rule",
        } else 0.0
        voice_boost = 0.0
        if mode == "voice":
            # In voce contano episodi recenti e preferenze operative, ma solo
            # come piccolo tie-breaker dopo pertinenza e RRF.
            if item["layer"] == "episodic":
                voice_boost += 0.02
            if item["category"] in {"preference", "rule"}:
                voice_boost += 0.02

        # Punto 4: boost per tipo di ricordo in base all'intento della domanda
        # (es. cibo -> goal/preference/constraint). E' un tie-breaker forte,
        # non un filtro: nessun ricordo pertinente viene escluso.
        type_boost = float((type_boosts or {}).get(str(item.get("category") or "").lower(), 0.0))

        score = (
            0.72 * rrf_norm
            + 0.12 * relevance
            + 0.05 * float(item["confidence"])
            + 0.03 * (int(item["importance"]) / 5.0)
            + 0.03 * _recency_score(item.get("updated_at"), now)
            + project_boost
            + personal_boost
            + voice_boost
            + type_boost
        )
        item["score"] = round(score, 6)
        item["relevance"] = round(relevance, 6)
        item["vector_relevance"] = round(vector_relevance, 6)
        item["token_coverage"] = round(coverage, 6)
        item["matched_tokens"] = matched
        item["estimated_tokens"] = estimate_tokens(item["content"])
        ranked.append(item)
    for item in candidates.values():
        item.pop("_gate", None)

    ranked.sort(
        key=lambda item: (
            -item["score"],
            -item["relevance"],
            -int(item["importance"]),
            item["public_id"],
        )
    )

    selected: List[Dict[str, Any]] = []
    used_tokens = 0
    for item in ranked:
        if len(selected) >= limit:
            break
        # Quasi-duplicati: non sprecare budget vocale/chat con lo stesso fatto.
        item_tokens = set(tokenize(item["content"]))
        duplicate = False
        for chosen in selected:
            chosen_tokens = set(tokenize(chosen["content"]))
            union = item_tokens | chosen_tokens
            jaccard = len(item_tokens & chosen_tokens) / len(union) if union else 0.0
            if item["content_hash"] == chosen["content_hash"] or jaccard >= 0.92:
                duplicate = True
                break
        if duplicate:
            continue
        if selected and used_tokens + item["estimated_tokens"] > token_budget:
            continue
        if not selected and item["estimated_tokens"] > token_budget:
            # Restituisci comunque il miglior ricordo: il chiamante può troncarlo.
            selected.append(item)
            break
        selected.append(item)
        used_tokens += item["estimated_tokens"]

    if record_access and selected:
        access_now = _utcnow_iso()
        with conn:
            conn.executemany(
                """
                UPDATE memory_items
                SET access_count = access_count + 1, last_accessed_at = ?
                WHERE id = ?
                """,
                [(access_now, item["id"]) for item in selected],
            )
    return selected


def build_memory_context_v2(
    conn: sqlite3.Connection,
    query: str,
    debug: bool = False,
    **search_kwargs: Any,
) -> str:
    """Formatta i ricordi recuperati con provenienza, senza attivarli in v1.

    Con ``debug=True`` aggiunge una riga di trasparenza per ricordo (via di
    ammissione, cosine, soglia, rank FTS/vettoriale), pensata per le ispezioni
    in modalità shadow; non cambia quali ricordi vengono selezionati.
    """
    items = search_memory_v2(conn, query, **search_kwargs)
    if not items:
        return ""
    lines = [
        "[MEMORIA RECUPERATA V2 - SHADOW]",
        "Usa solo i ricordi pertinenti. In caso di conflitto preferisci il più recente e confermato.",
    ]
    for item in items:
        date = (item.get("updated_at") or "")[:10]
        source = item.get("source_type") or "unknown"
        lines.append(f"- [{source}, {date}] {item['content']}")
    if debug:
        for item in items:
            admission = item.get("admission") or {}
            threshold = admission.get("threshold")
            threshold_text = f"{threshold:.2f}" if threshold is not None else "n/d"
            lines.append(
                "- debug: via={via} cosine={cosine} soglia={soglia} "
                "rank_fts={fts} rank_vec={vec} motivo={motivo}".format(
                    via=admission.get("via", "sconosciuta"),
                    cosine=admission.get("cosine"),
                    soglia=threshold_text,
                    fts=admission.get("fts_rank"),
                    vec=admission.get("vector_rank"),
                    motivo=admission.get("reason", ""),
                )
            )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Fase G — export/import v2, con cifratura opzionale a passphrase (AES-GCM)
# ---------------------------------------------------------------------------

EXPORT_FORMAT = "omnilocal-memory-v2-export"
EXPORT_VERSION = 1
_ENC_PREFIX = "OMNIV2ENC1:"


def export_memory_v2(conn: sqlite3.Connection) -> Dict[str, Any]:
    """Esporta item, embedding ed eventi v2 in un payload JSON trasportabile."""
    ensure_memory_v2_schema(conn)
    items = []
    for row in conn.execute("SELECT * FROM memory_items ORDER BY id").fetchall():
        item = _row_to_dict(row)
        iid = item.pop("id")
        embs = []
        for erow in conn.execute(
            "SELECT model_id, dimension, vector FROM memory_embeddings WHERE memory_id = ?", (iid,)
        ).fetchall():
            vec = deserialize_vector(erow["vector"], int(erow["dimension"]))
            if vec:
                embs.append({"model_id": erow["model_id"], "dimension": len(vec),
                             "vector": [round(float(x), 6) for x in vec]})
        item["embeddings"] = embs
        items.append(item)
    events = []
    for row in conn.execute(
        "SELECT m.public_id AS public_id, e.event_type, e.actor, e.before_json,"
        " e.after_json, e.created_at FROM memory_events e"
        " JOIN memory_items m ON m.id = e.memory_id ORDER BY e.id"
    ).fetchall():
        events.append({k: row[k] for k in row.keys()})
    return {"format": EXPORT_FORMAT, "version": EXPORT_VERSION,
            "exported_at": _utcnow_iso(), "items": items, "events": events}


def import_memory_v2(conn: sqlite3.Connection, data: Dict[str, Any], *, mode: str = "merge") -> Dict[str, int]:
    """Importa un payload da :func:`export_memory_v2`.

    ``mode="merge"``: salta i public_id gia' presenti. ``mode="replace"``:
    svuota prima item/embedding/eventi/link v2 (operazione distruttiva,
    da confermare esplicitamente dal chiamante).
    """
    if not isinstance(data, dict) or data.get("format") != EXPORT_FORMAT:
        raise ValueError("Payload non valido: formato export v2 non riconosciuto")
    ensure_memory_v2_schema(conn)
    counts = {"imported": 0, "skipped": 0, "embeddings": 0, "events": 0}
    with conn:
        if mode == "replace":
            conn.execute("DELETE FROM memory_embeddings")
            conn.execute("DELETE FROM memory_links")
            conn.execute("DELETE FROM memory_events")
            conn.execute("DELETE FROM memory_items")
        elif mode != "merge":
            raise ValueError(f"mode import non valido: {mode!r} (atteso merge|replace)")
        id_by_public: Dict[str, int] = {}
        newly_imported = set()
        for item in data.get("items") or []:
            pid = str(item.get("public_id") or "")
            if not pid:
                counts["skipped"] += 1
                continue
            existing = conn.execute("SELECT id FROM memory_items WHERE public_id = ?", (pid,)).fetchone()
            if existing:
                id_by_public[pid] = int(existing[0])
                counts["skipped"] += 1
                continue
            cols = ["public_id", "layer", "category", "scope_type", "project_id", "agent_id",
                    "subject", "content", "normalized_content", "keywords", "importance",
                    "confidence", "status", "source_type", "source_conv_id", "source_message_id",
                    "source_quote", "sensitivity", "valid_from", "valid_until", "supersedes_id",
                    "superseded_by_id", "content_hash", "created_at", "updated_at"]
            vals = []
            for cname in cols:
                v = item.get(cname)
                if cname == "supersedes_id" and v:
                    v = None  # rimappato sotto solo se il target e' gia' importato
                vals.append(v)
            cur = conn.execute(
                f"INSERT INTO memory_items({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})", vals)
            new_id = int(cur.lastrowid)
            id_by_public[pid] = new_id
            newly_imported.add(pid)
            counts["imported"] += 1
            for emb in item.get("embeddings") or []:
                vector = emb.get("vector") or []
                if not vector:
                    continue
                conn.execute(
                    "INSERT OR REPLACE INTO memory_embeddings(memory_id, model_id, dimension, vector, created_at)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (new_id, str(emb.get("model_id") or DEFAULT_EMBED_MODEL), len(vector),
                     serialize_vector([float(x) for x in vector]), _utcnow_iso()),
                )
                counts["embeddings"] += 1
        for ev in data.get("events") or []:
            pid_ev = str(ev.get("public_id") or "")
            if pid_ev not in newly_imported:
                continue  # merge idempotente: niente eventi duplicati per item gia' presenti
            target = id_by_public.get(pid_ev)
            if target is None:
                continue
            conn.execute(
                "INSERT INTO memory_events(memory_id, event_type, actor, before_json, after_json, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (target, ev.get("event_type") or "created", ev.get("actor") or "import",
                 ev.get("before_json"), ev.get("after_json"), ev.get("created_at") or _utcnow_iso()),
            )
            counts["events"] += 1
    return counts


def encrypt_export(payload: Dict[str, Any], passphrase: str) -> str:
    """Cifra un payload export con AES-GCM (chiave PBKDF2-SHA256 dalla passphrase)."""
    import base64 as _b64
    import hashlib as _hashlib
    import os as _os

    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    from cryptography.hazmat.primitives import hashes

    salt = _os.urandom(16)
    nonce = _os.urandom(12)
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=200_000)
    key = kdf.derive(passphrase.encode("utf-8"))
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    ct = AESGCM(key).encrypt(nonce, raw, EXPORT_FORMAT.encode("ascii"))
    return _ENC_PREFIX + _b64.b64encode(salt + nonce + ct).decode("ascii")


def decrypt_export(token: str, passphrase: str) -> Dict[str, Any]:
    """Decifra un export prodotto da :func:`encrypt_export`."""
    import base64 as _b64

    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    from cryptography.hazmat.primitives import hashes

    if not (token or "").startswith(_ENC_PREFIX):
        raise ValueError("Token cifrato non valido (prefisso mancante)")
    blob = _b64.b64decode(token[len(_ENC_PREFIX):])
    salt, nonce, ct = blob[:16], blob[16:28], blob[28:]
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=200_000)
    key = kdf.derive(passphrase.encode("utf-8"))
    try:
        raw = AESGCM(key).decrypt(nonce, ct, EXPORT_FORMAT.encode("ascii"))
    except Exception as e:
        raise ValueError("Decifratura fallita: passphrase errata o dati corrotti") from e
    return json.loads(raw.decode("utf-8"))
