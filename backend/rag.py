"""Fase 5.4 — RAG per gli allegati di testo in chat.

Gli allegati piccoli (~< INLINE_LIMIT caratteri) vengono inclusi integralmente
nel prompt. Per quelli grandi si applica una vera pipeline RAG locale:
chunking con overlap, embeddings (embedder neurale unificato se disponibile,
fallback vettoriale NumPy), similarita' coseno e iniezione dei chunk piu'
rilevanti rispetto alla domanda dell'utente.
"""
import asyncio
import logging
import re
from typing import List, Optional, Tuple

import numpy as np

import memory_manager

logger = logging.getLogger("omnilocal")

CHUNK_CHARS = 1400
CHUNK_OVERLAP = 160
MAX_CONTEXT_CHUNKS = 6
INLINE_LIMIT = 6000


def chunk_text(text: str, chunk_size: int = CHUNK_CHARS, overlap: int = CHUNK_OVERLAP) -> List[str]:
    """Divide il testo in chunk con overlap, rispettando quanto possibile i paragrafi."""
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]
    # Frasi come unita' Atomiche
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    chunks: List[str] = []
    current = ""
    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        if len(current) + len(sent) + 1 <= chunk_size:
            current = f"{current} {sent}".strip()
            continue
        if current:
            chunks.append(current)
        # overlap: ultime ~overlap chars del chunk precedente
        tail = current[-overlap:] if overlap > 0 and len(current) > overlap else current
        current = f"{tail} {sent}".strip() if tail else sent
        while len(current) > chunk_size * 1.5:  # frase stessa lunghissima: taglia duro
            chunks.append(current[:chunk_size])
            current = current[chunk_size - overlap :]
    if current:
        chunks.append(current)
    return chunks


def _to_vec(blob_or_vec) -> Optional[np.ndarray]:
    if blob_or_vec is None:
        return None
    if isinstance(blob_or_vec, bytes):
        return np.frombuffer(blob_or_vec, dtype=np.float32)
    return np.asarray(blob_or_vec, dtype=np.float32)


def _embed_texts(texts: List[str]) -> List[Optional[np.ndarray]]:
    """Embeddings in batch con fallback deterministico NumPy per testo."""
    vecs: List[Optional[np.ndarray]] = [None] * len(texts)
    try:
        blobs = memory_manager._EMBEDDER.encode_batch(texts)
        if blobs and len(blobs) == len(texts):
            vecs = [_to_vec(b) for b in blobs]
    except Exception as e:
        logger.debug(f"RAG: embedder neurale non disponibile ({e}), fallback vettoriale.")
    for i, v in enumerate(vecs):
        if v is None:
            try:
                vecs[i] = memory_manager._fast_multilingual_vec(texts[i])
            except Exception:
                vecs[i] = None
    return vecs


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na < 1e-8 or nb < 1e-8:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


_WORD_RE = re.compile(r"[a-z0-9àèéìòù]{3,}")


def _lexical_score(query: str, chunk: str) -> float:
    """Score lessico 0..1: quante parole-chiave della domanda compaiono nel chunk.
    Complemento deterministico degli embeddings (robusto con l'embedder di fallback)."""
    try:
        stopwords = memory_manager._STOPWORDS
    except Exception:
        stopwords = set()
    qwords = {w for w in _WORD_RE.findall((query or "").lower()) if w not in stopwords}
    if not qwords:
        return 0.0
    cwords = {w for w in _WORD_RE.findall((chunk or "").lower())}
    return len(qwords & cwords) / len(qwords)


def build_rag_context_sync(
    query: str,
    attachments: List[Tuple[str, str]],
    max_chunks: int = MAX_CONTEXT_CHUNKS,
) -> str:
    """Costruisce il blocco di contesto RAG (sincrono: usare via to_thread).

    `attachments`: liste di (nome_file, testo). Ritorna stringa vuota se non
    c'e' nulla di rilevante o se tutto e' andato storto.
    """
    query = (query or "").strip()
    if not query or not attachments:
        return ""
    all_chunks: List[Tuple[str, int, str]] = []  # (nome, idx, testo)
    for name, text in attachments:
        for idx, chunk in enumerate(chunk_text(text)):
            all_chunks.append((name, idx, chunk))
    if not all_chunks:
        return ""
    if len(all_chunks) <= max_chunks:
        # Piccolo: includi tutto senza embeddings
        return "\n\n".join(
            f"[CONTESTO da '{name}', parte {idx + 1}]\n{chunk}" for name, idx, chunk in all_chunks
        )
    texts = [query] + [c[2] for c in all_chunks]
    vecs = _embed_texts(texts)
    qvec = vecs[0]
    if qvec is None:
        return ""
    scored = []
    for (name, idx, chunk), v in zip(all_chunks, vecs[1:]):
        if v is None:
            continue
        score = _cosine(qvec, v) + 0.5 * _lexical_score(query, chunk)
        scored.append((score, name, idx, chunk))
    scored.sort(key=lambda x: x[0], reverse=True)
    top = scored[:max_chunks]
    if not top:
        return ""
    return "\n\n".join(
        f"[CONTESTO RAG da '{name}', parte {idx + 1} — rilevanza {score:.2f}]\n{chunk}"
        for score, name, idx, chunk in top
    )


async def build_rag_context(
    query: str,
    attachments: List[Tuple[str, str]],
    max_chunks: int = MAX_CONTEXT_CHUNKS,
) -> str:
    """Versione async (gli embeddings girano in un thread separato)."""
    try:
        return await asyncio.to_thread(build_rag_context_sync, query, attachments, max_chunks)
    except Exception as e:
        logger.warning(f"RAG: costruzione contesto fallita: {e}")
        return ""