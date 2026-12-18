"""Migrazioni SQL versionate e idempotenti per OmniLocal.

Ogni file .sql nella cartella viene applicato una sola volta e registrato in
schema_migrations. Lo schema storico creato da database.init_db() resta al suo
posto: qui vivono solo le estensioni modulari (Dispensa, Dashboard, Programmi,
Finanze) cosi' il codice nuovo non gonfia database.py.
"""
from __future__ import annotations

import logging
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger("omnilocal.migrations")

MIGRATIONS_DIR = Path(__file__).resolve().parent

# Mappa migrazione -> moduli/funzionalita' dipendenti (per osservabilita' in /api/status).
MIGRATION_MODULES: dict[str, list[str]] = {
    "001_personal_os": ["pantry", "stats", "programs", "finance", "personal_os"],
    "002_finance_ai": ["finance"],
    "003_program_webapp": ["programs"],
    "004_app_states": ["apps"],
    "005_personal_training": ["training"],
    "006_app_state_revision": ["apps"],
}

_STATUS_LOCK = threading.Lock()
_MIGRATION_STATUS: dict = {
    "ok": True,
    "applied": [],
    "failed": [],
    "unsupported": [],
    "unavailable_modules": [],
}


class UnsupportedMigrationVersionError(RuntimeError):
    """Sollevata quando il database contiene migrazioni di una versione futura."""

    def __init__(self, versions: list[str]):
        self.versions = list(versions)
        super().__init__(
            f"Versione schema futura non supportata (migrazioni sconosciute: {', '.join(self.versions)})"
        )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_supported_migrations() -> list[str]:
    """Restituisce le versioni di migrazione SQL supportate da questa release."""
    return [path.stem for path in sorted(MIGRATIONS_DIR.glob("*.sql"))]


def find_unsupported_migrations(conn: sqlite3.Connection) -> list[str]:
    """Ritorna eventuali migrazioni registrate nel DB ma non supportate (versioni future)."""
    tables = {
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    if "schema_migrations" not in tables:
        return []
    supported = set(get_supported_migrations())
    recorded = [
        row[0]
        for row in conn.execute(
            "SELECT version FROM schema_migrations ORDER BY version"
        ).fetchall()
    ]
    return [v for v in recorded if v not in supported]


def _modules_for_migration(version: str) -> list[str]:
    return list(MIGRATION_MODULES.get(version, [version]))


def get_migration_status() -> dict:
    """Snapshot osservabile dello stato delle migrazioni e dei moduli indisponibili."""
    with _STATUS_LOCK:
        return {
            "ok": bool(_MIGRATION_STATUS["ok"]),
            "supported": get_supported_migrations(),
            "applied": list(_MIGRATION_STATUS["applied"]),
            "failed": [dict(item) for item in _MIGRATION_STATUS["failed"]],
            "unsupported": list(_MIGRATION_STATUS["unsupported"]),
            "unavailable_modules": list(_MIGRATION_STATUS["unavailable_modules"]),
        }


def _set_migration_status(
    applied: list[str],
    failed: list[dict],
    *,
    unsupported: list[str] | None = None,
    blocked_versions: list[str] | None = None,
) -> None:
    unsupported_list = sorted(set(unsupported or []))
    unavailable: set[str] = set()
    for item in failed:
        for mod in item.get("modules", []):
            unavailable.add(mod)
    for ver in blocked_versions or []:
        for mod in _modules_for_migration(ver):
            unavailable.add(mod)
    with _STATUS_LOCK:
        _MIGRATION_STATUS["ok"] = len(failed) == 0 and len(unsupported_list) == 0
        _MIGRATION_STATUS["applied"] = sorted(set(applied))
        _MIGRATION_STATUS["failed"] = list(failed)
        _MIGRATION_STATUS["unsupported"] = unsupported_list
        _MIGRATION_STATUS["unavailable_modules"] = sorted(unavailable)


def refresh_migration_status(conn: sqlite3.Connection) -> dict:
    """Aggiorna lo stato osservabile leggendo schema_migrations dal DB aperto."""
    tables = {
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    applied: list[str] = []
    if "schema_migrations" in tables:
        applied = [
            row[0]
            for row in conn.execute(
                "SELECT version FROM schema_migrations ORDER BY version"
            ).fetchall()
        ]
    supported = get_supported_migrations()
    applied_set = set(applied)
    unsupported = [v for v in applied if v not in set(supported)]
    pending = [v for v in supported if v not in applied_set]
    failed: list[dict] = []
    if pending:
        for v in pending:
            failed.append({
                "version": v,
                "error": "Migrazione non applicata",
                "modules": _modules_for_migration(v),
            })
    _set_migration_status(
        [v for v in applied if v in set(supported)],
        failed,
        unsupported=unsupported,
    )
    return get_migration_status()


def apply_migrations(
    conn: sqlite3.Connection,
    *,
    record_status: bool = True,
) -> list[str]:
    """Applica i file .sql non ancora eseguiti. Ritorna i nomi applicati."""
    unsupported = find_unsupported_migrations(conn)
    if unsupported:
        if record_status:
            applied_now = []
            try:
                applied_now = [
                    row[0]
                    for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
                    if row[0] not in set(unsupported)
                ]
            except Exception:
                pass
            _set_migration_status(applied_now, [], unsupported=unsupported)
        raise UnsupportedMigrationVersionError(unsupported)

    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        "version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    applied = {
        row[0]
        for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
    }
    supported_paths = sorted(MIGRATIONS_DIR.glob("*.sql"))
    newly_applied: list[str] = []
    failed: list[dict] = []
    for path in supported_paths:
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
            applied.add(version)
            newly_applied.append(version)
            logger.info("Migrazione applicata: %s", version)
        except Exception as exc:
            conn.rollback()
            failed.append({
                "version": version,
                "error": str(exc),
                "modules": _modules_for_migration(version),
            })
            remaining = [p.stem for p in supported_paths if p.stem not in applied]
            if record_status:
                _set_migration_status(
                    list(applied),
                    failed,
                    blocked_versions=remaining,
                )
            logger.exception("Migrazione fallita: %s", version)
            raise
    if record_status:
        _set_migration_status(list(applied), failed)
    return newly_applied
