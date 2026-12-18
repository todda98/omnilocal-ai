"""Migrazioni SQL versionate e idempotenti per OmniLocal.

Ogni file .sql nella cartella viene applicato una sola volta e registrato in
schema_migrations. Lo schema storico creato da database.init_db() resta al suo
posto: qui vivono solo le estensioni modulari (Dispensa, Dashboard, Programmi,
Finanze) cosi' il codice nuovo non gonfia database.py.
"""
from __future__ import annotations

import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger("omnilocal.migrations")

MIGRATIONS_DIR = Path(__file__).resolve().parent


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def apply_migrations(conn: sqlite3.Connection) -> list[str]:
    """Applica i file .sql non ancora eseguiti. Ritorna i nomi applicati."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        "version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    applied = {
        row[0]
        for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
    }
    newly_applied: list[str] = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        version = path.stem
        if version in applied:
            continue
        sql = path.read_text(encoding="utf-8")
        try:
            # executescript gestisce piu' statement (CREATE TABLE + INDEX).
            conn.executescript(sql)
            conn.execute(
                "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                (version, _now()),
            )
            conn.commit()
            newly_applied.append(version)
            logger.info("Migrazione applicata: %s", version)
        except Exception:
            conn.rollback()
            logger.exception("Migrazione fallita: %s", version)
            raise
    return newly_applied
