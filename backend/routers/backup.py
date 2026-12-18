"""Backup e ripristino dei dati OmniLocal (database + configurazione).

- GET  /api/backup/export  -> zip con snapshot SQLite coerente (app_data.db),
  config.json e manifest.json (con metadati schema ed esclusioni esplicite)
- POST /api/backup/restore -> risostituisce il database da un zip caricato,
  con backup di sicurezza coerente del DB attuale e validazione integrale dell'archive.
"""
import errno
import io
import json
import os
import shutil
import sqlite3
import tempfile
import threading
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response

import config as config_module
import database
import migrations as migrations_module

router = APIRouter()

MAX_ZIP_BYTES = 300 * 1024 * 1024          # limite archive caricato
MAX_UNCOMPRESSED_BYTES = 600 * 1024 * 1024  # limite contenuto decompresso
KEEP_BACKUPS = 3                            # quanti .bak conservare

BACKUP_TIMEOUT_SECONDS = 15.0               # limite di attesa per lock / snapshot SQLite
BACKUP_PAGES_PER_STEP = 250                 # pagine per step di sqlite3.Connection.backup
BACKUP_SLEEP_SECONDS = 0.05                 # pausa tra step se il DB e' occupato
MIN_FREE_MARGIN_BYTES = 1024 * 1024         # margine minimo di sicurezza su disco (1 MB)

RESTORE_LOCK_TIMEOUT_SECONDS = 2.0          # attesa max per lock esclusivo pre-swap
SUPPORTED_MANIFEST_VERSION = 1
SUPPORTED_MAX_USER_VERSION = 0
VALID_RESTORE_MODES = ("auto", "data_only", "data_and_config")

_REQUIRED_CORE_COLUMNS: dict[str, set[str]] = {
    "conversations": {"id", "title", "model", "created_at", "updated_at"},
}
_OPTIONAL_TABLE_CORE_COLUMNS: dict[str, set[str]] = {
    "messages": {"id", "conversation_id", "role", "content", "created_at"},
    "settings": {"key", "value"},
    "schema_migrations": {"version"},
}

_RESTORE_LOCK = threading.Lock()

BACKUP_EXCLUDED_ITEMS = [
    "media_files (immagini, audio, file Studio generati e allegati)",
    "llm_models (pesi GGUF e cache modelli/embedding)",
    "runtime_files (file temporanei, log, cache e journal WAL/SHM)",
]

_monotonic = time.monotonic


class _BackupTimeoutError(Exception):
    """Sollevata quando lo snapshot SQLite supera il limite di attesa configurato."""


def _is_disk_full_error(exc: BaseException) -> bool:
    if isinstance(exc, OSError) and getattr(exc, "errno", None) == errno.ENOSPC:
        return True
    msg = str(exc).lower()
    return (
        "database or disk is full" in msg
        or "no space left on device" in msg
        or "not enough space" in msg
    )


def _is_busy_error(exc: BaseException) -> bool:
    if isinstance(exc, _BackupTimeoutError):
        return True
    msg = str(exc).lower()
    return "locked" in msg or "busy" in msg


def _estimate_db_bytes(db_path: Path) -> int:
    total = 0
    for candidate in (
        db_path,
        Path(f"{db_path}-wal"),
        Path(f"{db_path}-journal"),
    ):
        try:
            if candidate.is_file():
                total += candidate.stat().st_size
        except OSError:
            pass
    return total


def _check_disk_space(target_dir: Path, required_bytes: int) -> None:
    try:
        usage = shutil.disk_usage(target_dir)
    except OSError:
        return
    if usage.free < required_bytes:
        raise HTTPException(
            status_code=507,
            detail=(
                f"Spazio su disco insufficiente per completare il backup "
                f"(disponibili {usage.free} byte, richiesti almeno {required_bytes} byte)"
            ),
        )


def _inspect_snapshot(snapshot_path: Path) -> dict:
    """Verifica integrita' e metadati di schema su uno snapshot SQLite chiuso."""
    conn = None
    try:
        conn = sqlite3.connect(str(snapshot_path))
        rows = conn.execute("PRAGMA integrity_check").fetchall()
        if not rows or rows[0][0] != "ok":
            raise HTTPException(
                status_code=500,
                detail="Verifica di integrita' dello snapshot di backup fallita",
            )
        user_version = int(conn.execute("PRAGMA user_version").fetchone()[0])
        tables = {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        migrations: list[str] = []
        if "schema_migrations" in tables:
            migrations = [
                r[0]
                for r in conn.execute(
                    "SELECT version FROM schema_migrations ORDER BY version"
                ).fetchall()
            ]
        return {
            "integrity_check": "ok",
            "user_version": user_version,
            "migrations": migrations,
            "latest_migration": migrations[-1] if migrations else None,
            "table_count": len(tables),
        }
    except HTTPException:
        raise
    except sqlite3.DatabaseError as e:
        raise HTTPException(
            status_code=500,
            detail=f"Snapshot di backup non leggibile o corrotto: {e}",
        )
    finally:
        if conn is not None:
            conn.close()


def _create_sqlite_snapshot(
    src_path: Path,
    dst_path: Path,
    *,
    timeout_s: float | None = None,
    pages: int | None = None,
    sleep_s: float | None = None,
) -> dict:
    """Crea uno snapshot SQLite coerente via sqlite3.Connection.backup() e lo verifica.

    Chiude tutte le connessioni prima della verifica di integrita' e gestisce
    esplicitamente lock/timeout (503) e spazio esaurito (507).
    """
    if not src_path.is_file():
        raise HTTPException(status_code=404, detail="Database non trovato")

    effective_timeout = BACKUP_TIMEOUT_SECONDS if timeout_s is None else float(timeout_s)
    effective_pages = BACKUP_PAGES_PER_STEP if pages is None else int(pages)
    effective_sleep = BACKUP_SLEEP_SECONDS if sleep_s is None else float(sleep_s)

    estimated = _estimate_db_bytes(src_path)
    _check_disk_space(dst_path.parent, estimated + MIN_FREE_MARGIN_BYTES)

    deadline = _monotonic() + max(0.05, effective_timeout)
    src_conn = None
    dst_conn = None
    try:
        src_conn = sqlite3.connect(str(src_path), timeout=effective_timeout)
        src_conn.execute(f"PRAGMA busy_timeout={int(max(1, effective_timeout * 1000))}")
        # Forza l'apertura/validazione header del sorgente prima di creare il target.
        src_conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchall()

        dst_conn = sqlite3.connect(str(dst_path), timeout=effective_timeout)

        def _progress(_status: int, _remaining: int, _total: int) -> None:
            if _monotonic() > deadline:
                raise _BackupTimeoutError("Timeout durante lo snapshot SQLite")

        src_conn.backup(
            dst_conn,
            pages=effective_pages,
            sleep=effective_sleep,
            progress=_progress,
        )
        dst_conn.commit()
    except HTTPException:
        raise
    except BaseException as e:
        if _is_disk_full_error(e):
            raise HTTPException(
                status_code=507,
                detail=f"Spazio su disco insufficiente durante la creazione del backup: {e}",
            )
        if _is_busy_error(e):
            raise HTTPException(
                status_code=503,
                detail="Database occupato: limite di attesa superato durante lo snapshot. Riprova tra poco.",
            )
        raise
    finally:
        if dst_conn is not None:
            try:
                dst_conn.close()
            except Exception:
                pass
        if src_conn is not None:
            try:
                src_conn.close()
            except Exception:
                pass

    return _inspect_snapshot(dst_path)


def _create_safety_backup(db_path: Path, bak_path: Path) -> None:
    """Crea la copia di sicurezza pre-ripristino con lo stesso snapshot coerente.

    Se il file attuale sul disco e' gia' corrotto o non e' un SQLite valido,
    effettua un fallback alla copia grezza cosi' il ripristino resta possibile.
    """
    tmp_bak = bak_path.with_name(bak_path.name + ".tmp")
    try:
        try:
            _create_sqlite_snapshot(db_path, tmp_bak)
        except sqlite3.DatabaseError as e:
            if _is_disk_full_error(e):
                raise HTTPException(
                    status_code=507,
                    detail=f"Spazio su disco insufficiente per il backup di sicurezza: {e}",
                )
            if _is_busy_error(e):
                raise HTTPException(
                    status_code=503,
                    detail="Database occupato: impossibile creare il backup di sicurezza pre-ripristino.",
                )
            # Il DB corrente e' corrotto/non-SQLite: salva comunque i byte grezzi come .bak.
            tmp_bak.unlink(missing_ok=True)
            _check_disk_space(bak_path.parent, db_path.stat().st_size + MIN_FREE_MARGIN_BYTES)
            shutil.copy2(db_path, tmp_bak)
        os.replace(tmp_bak, bak_path)
    except HTTPException:
        tmp_bak.unlink(missing_ok=True)
        raise
    except OSError as e:
        tmp_bak.unlink(missing_ok=True)
        if _is_disk_full_error(e):
            raise HTTPException(
                status_code=507,
                detail=f"Spazio su disco insufficiente per il backup di sicurezza: {e}",
            )
        raise HTTPException(
            status_code=500,
            detail=f"Impossibile creare il backup di sicurezza pre-ripristino: {e}",
        )


def _build_backup_zip() -> bytes:
    db_path = Path(database.DB_PATH)
    cfg_path = Path(config_module.CONFIG_FILE)
    manifest: dict = {
        "v": 1,
        "app": "omnilocal-ai",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "snapshot_method": "sqlite3_backup",
        "files": [],
        "excluded": list(BACKUP_EXCLUDED_ITEMS),
    }

    try:
        with tempfile.TemporaryDirectory(prefix="omnilocal-bak-") as tmp:
            tmp_dir = Path(tmp)
            snapshot_db = tmp_dir / "app_data.db"
            schema_info = None

            if db_path.is_file():
                schema_info = _create_sqlite_snapshot(db_path, snapshot_db)
                manifest["schema"] = schema_info

            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
                if snapshot_db.is_file():
                    zf.write(snapshot_db, "app_data.db")
                    manifest["files"].append(
                        {"name": "app_data.db", "size": snapshot_db.stat().st_size}
                    )
                if cfg_path.is_file():
                    zf.write(cfg_path, "config.json")
                    manifest["files"].append(
                        {"name": "config.json", "size": cfg_path.stat().st_size}
                    )
                zf.writestr("manifest.json", json.dumps(manifest, indent=2))
            return buf.getvalue()
    except HTTPException:
        raise
    except OSError as e:
        if _is_disk_full_error(e):
            raise HTTPException(
                status_code=507,
                detail=f"Spazio su disco insufficiente durante la creazione dell'archivio: {e}",
            )
        raise HTTPException(
            status_code=500,
            detail=f"Errore di I/O durante la creazione del backup: {e}",
        )


@router.get("/api/backup/export")
def api_backup_export():
    data = _build_backup_zip()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="omnilocal-backup-{stamp}.zip"'},
    )


def _validate_zip(raw: bytes) -> zipfile.ZipFile:
    if not raw:
        raise HTTPException(status_code=400, detail="File vuoto")
    if len(raw) > MAX_ZIP_BYTES:
        raise HTTPException(status_code=413, detail="Backup troppo grande (max 300 MB)")
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="Archive zip non valida")
    names = [n for n in zf.namelist() if not n.endswith("/")]
    for n in names:
        # Solo nomi semplici nella root: blocca path traversal e file nascosti.
        if "/" in n or "\\" in n or n.startswith(".") or ".." in n:
            zf.close()
            raise HTTPException(status_code=400, detail=f"Voce non valida nell'archive: {n}")
    if "app_data.db" not in names:
        zf.close()
        raise HTTPException(
            status_code=400,
            detail="Archive senza app_data.db: non sembra un backup OmniLocal",
        )
    total = sum(i.file_size for i in zf.infolist())
    if total > MAX_UNCOMPRESSED_BYTES:
        zf.close()
        raise HTTPException(status_code=413, detail="Contenuto decompresso troppo grande")
    return zf


def _cleanup_old_backups(db_path: Path) -> None:
    baks = sorted(db_path.parent.glob(f"{db_path.name}.bak-*"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in baks[KEEP_BACKUPS:]:
        try:
            old.unlink()
        except OSError:
            pass


def _validate_manifest(manifest_path: Path) -> dict | None:
    if not manifest_path.is_file():
        return None
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"manifest.json non valido: {exc}")
    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail="manifest.json non valido: atteso oggetto JSON")
    version = data.get("v")
    if version is not None:
        if isinstance(version, bool) or not isinstance(version, int):
            raise HTTPException(status_code=400, detail="manifest.json non valido: campo 'v' non numerico")
        if version > SUPPORTED_MANIFEST_VERSION:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Backup creato da una versione piu' recente di OmniLocal "
                    f"(manifest v{version} > v{SUPPORTED_MANIFEST_VERSION})"
                ),
            )
    schema_meta = data.get("schema")
    if isinstance(schema_meta, dict):
        meta_migs = schema_meta.get("migrations")
        if isinstance(meta_migs, list):
            supported = set(migrations_module.get_supported_migrations())
            unknown = [str(m) for m in meta_migs if str(m) not in supported]
            if unknown:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "Backup creato da una versione futura di OmniLocal "
                        f"(migrazioni non supportate nel manifest: {', '.join(unknown)})"
                    ),
                )
    return data


def _validate_config_file(cfg_path: Path) -> dict:
    try:
        raw_text = cfg_path.read_text(encoding="utf-8")
        data = json.loads(raw_text)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Configurazione (config.json) nel backup non valida: {exc}",
        )
    if not isinstance(data, dict):
        raise HTTPException(
            status_code=400,
            detail="Configurazione (config.json) nel backup non valida: atteso oggetto JSON",
        )
    if "server_port" in data and data["server_port"] is not None:
        port = data["server_port"]
        if isinstance(port, bool) or not isinstance(port, int) or not (1 <= port <= 65535):
            raise HTTPException(
                status_code=400,
                detail="Configurazione (config.json) non valida: 'server_port' deve essere un intero tra 1 e 65535",
            )
    if "extra_models_dirs" in data and data["extra_models_dirs"] is not None:
        dirs = data["extra_models_dirs"]
        if not isinstance(dirs, list) or not all(isinstance(x, str) for x in dirs):
            raise HTTPException(
                status_code=400,
                detail="Configurazione (config.json) non valida: 'extra_models_dirs' deve essere una lista di percorsi",
            )
    for bool_key in ("enable_web_search", "allow_on_device_offload"):
        if bool_key in data and data[bool_key] is not None and not isinstance(data[bool_key], bool):
            raise HTTPException(
                status_code=400,
                detail=f"Configurazione (config.json) non valida: '{bool_key}' deve essere booleano",
            )
    for str_key in (
        "app_name",
        "version",
        "server_host",
        "llama_server_url",
        "primary_models_dir",
        "media_dir",
        "database_path",
        "device",
        "api_token",
    ):
        if str_key in data and data[str_key] is not None and not isinstance(data[str_key], str):
            raise HTTPException(
                status_code=400,
                detail=f"Configurazione (config.json) non valida: '{str_key}' deve essere una stringa",
            )
    return data


def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()}


def _stage_and_migrate_db(db_file: Path) -> dict:
    """Valida integrita'/schema su copia temporanea, blocca versioni future e applica migrazioni."""
    conn = None
    try:
        conn = sqlite3.connect(str(db_file))
        try:
            rows = conn.execute("PRAGMA integrity_check").fetchall()
            user_version = int(conn.execute("PRAGMA user_version").fetchone()[0])
            tables = {
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
        except sqlite3.DatabaseError:
            raise HTTPException(status_code=400, detail="Database nel backup corrotto")

        if not rows or rows[0][0] != "ok":
            raise HTTPException(status_code=400, detail="Database nel backup corrotto")

        if user_version > SUPPORTED_MAX_USER_VERSION:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Versione schema database futura non supportata "
                    f"(user_version={user_version} > {SUPPORTED_MAX_USER_VERSION})"
                ),
            )

        unsupported = migrations_module.find_unsupported_migrations(conn)
        if unsupported:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Backup creato da una versione futura di OmniLocal "
                    f"(migrazioni non supportate: {', '.join(unsupported)})"
                ),
            )

        for req_table, req_cols in _REQUIRED_CORE_COLUMNS.items():
            if req_table not in tables:
                raise HTTPException(
                    status_code=400,
                    detail=f"Database nel backup non valido (tabella obbligatoria mancante: {req_table})",
                )
            existing_cols = _table_columns(conn, req_table)
            missing_cols = sorted(req_cols - existing_cols)
            if missing_cols:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Schema database incompleto nella tabella '{req_table}': "
                        f"colonne mancanti ({', '.join(missing_cols)})"
                    ),
                )

        for opt_table, opt_cols in _OPTIONAL_TABLE_CORE_COLUMNS.items():
            if opt_table in tables:
                existing_cols = _table_columns(conn, opt_table)
                missing_cols = sorted(opt_cols - existing_cols)
                if missing_cols:
                    raise HTTPException(
                        status_code=400,
                        detail=(
                            f"Schema database incompleto nella tabella '{opt_table}': "
                            f"colonne mancanti ({', '.join(missing_cols)})"
                        ),
                    )
    finally:
        if conn is not None:
            conn.close()

    # Applica schema core + migrazioni supportate SOLO sulla copia temporanea.
    try:
        newly_applied = database.init_db(
            db_path=db_file,
            record_migration_status=False,
            strict_migrations=True,
        )
    except migrations_module.UnsupportedMigrationVersionError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Migrazione del backup fallita sulla copia temporanea: {exc}",
        )

    # Verifica finale post-migrazione e normalizzazione in file singolo (journal DELETE).
    chk = None
    try:
        chk = sqlite3.connect(str(db_file))
        chk.execute("PRAGMA journal_mode=DELETE")
        rows = chk.execute("PRAGMA integrity_check").fetchall()
        if not rows or rows[0][0] != "ok":
            raise HTTPException(
                status_code=422,
                detail="Verifica di integrita' post-migrazione fallita sul backup",
            )
        fk_errors = chk.execute("PRAGMA foreign_key_check").fetchall()
        if fk_errors:
            raise HTTPException(
                status_code=400,
                detail=f"Violazione chiavi esterne nel database di backup ({len(fk_errors)} record)",
            )
    except HTTPException:
        raise
    except sqlite3.DatabaseError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Verifica post-migrazione fallita: {exc}",
        )
    finally:
        if chk is not None:
            chk.close()

    return {
        "migrations_applied": newly_applied,
        "schema": _inspect_snapshot(db_file),
    }


def _quiesce_live_db(db_path: Path, *, timeout_s: float | None = None) -> None:
    """Acquisisce accesso esclusivo e disattiva WAL via SQLite senza mai cancellare WAL a mano.

    Se esistono lettori o scrittori esterni ancora aperti, SQLite rifiuta il passaggio
    da WAL a DELETE con SQLITE_BUSY/locked: in quel caso lo scambio a caldo viene
    annullato e viene proposto il ripristino al riavvio.
    """
    if not db_path.is_file():
        return
    eff_timeout = RESTORE_LOCK_TIMEOUT_SECONDS if timeout_s is None else float(timeout_s)
    conn = None
    try:
        conn = sqlite3.connect(str(db_path), timeout=eff_timeout)
        conn.execute(f"PRAGMA busy_timeout={int(max(1, eff_timeout * 1000))}")
        # Verifica integrita' header prima del lock esclusivo (se il DB attuale e' corrotto,
        # DatabaseError consente comunque la sostituzione).
        conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchall()
        conn.execute("BEGIN EXCLUSIVE")
        conn.execute("ROLLBACK")
        conn.execute("PRAGMA journal_mode=DELETE").fetchall()
    except sqlite3.OperationalError as exc:
        if _is_busy_error(exc):
            raise HTTPException(
                status_code=409,
                detail=(
                    "Database occupato da connessioni attive: impossibile garantire lo scambio a caldo. "
                    "Chiudi le operazioni in corso oppure esegui il ripristino al riavvio."
                ),
            )
        raise
    except sqlite3.DatabaseError:
        # File esistente corrotto/non-SQLite: non ha WAL attivo, consenti lo swap.
        return
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def _verify_restored_live_db() -> dict:
    """Riapre il DB live dopo lo swap, verifica leggibilita'/integrita' e aggiorna stato migrazioni."""
    conn = database.get_connection(_allow_during_maintenance=True)
    try:
        rows = conn.execute("PRAGMA integrity_check").fetchall()
        if not rows or rows[0][0] != "ok":
            raise RuntimeError("PRAGMA integrity_check fallito dopo lo scambio")
        conn.execute("SELECT COUNT(*) FROM conversations").fetchone()
        conn.execute("SELECT COUNT(*) FROM settings").fetchone()
        return migrations_module.refresh_migration_status(conn)
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _atomic_write_bytes(target: Path, data: bytes) -> None:
    tmp_file = target.with_name(target.name + ".tmp")
    try:
        tmp_file.write_bytes(data)
        os.replace(tmp_file, target)
    except BaseException:
        try:
            tmp_file.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _rollback_restore(
    *,
    db_path: Path,
    bak_path: Path | None,
    had_live_db: bool,
    cfg_path: Path,
    prev_cfg_bytes: bytes | None,
    config_swapped: bool,
) -> bool:
    """Ripristina DB e config precedenti se qualcosa fallisce dopo lo swap."""
    ok = True
    database.close_tracked_connections()
    try:
        if had_live_db and bak_path is not None and bak_path.is_file():
            try:
                _quiesce_live_db(db_path, timeout_s=1.0)
            except Exception:
                pass
            tmp_rb = db_path.with_name(db_path.name + ".rollback-tmp")
            shutil.copy2(bak_path, tmp_rb)
            os.replace(tmp_rb, db_path)
        elif not had_live_db:
            db_path.unlink(missing_ok=True)
    except Exception:
        ok = False

    if config_swapped:
        try:
            if prev_cfg_bytes is not None:
                _atomic_write_bytes(cfg_path, prev_cfg_bytes)
            else:
                cfg_path.unlink(missing_ok=True)
        except Exception:
            ok = False

    if had_live_db and db_path.is_file():
        try:
            _verify_restored_live_db()
        except Exception:
            pass
    return ok


@router.post("/api/backup/restore")
async def api_backup_restore(
    request: Request,
    mode: str = Query(default="auto"),
):
    # Il body e' l'archive zip grezza (Content-Type: application/zip): niente
    # multipart, quindi nessuna dipendenza extra richiesta.
    if mode not in VALID_RESTORE_MODES:
        raise HTTPException(
            status_code=400,
            detail=f"Modalita' ripristino non valida '{mode}' (ammesse: {', '.join(VALID_RESTORE_MODES)})",
        )

    raw = await request.body()
    zf = _validate_zip(raw)
    with zf:
        with tempfile.TemporaryDirectory(prefix="omnilocal-restore-") as tmp:
            tmp_dir = Path(tmp)
            zf.extractall(tmp_dir)
            db_file = tmp_dir / "app_data.db"
            cfg_file = tmp_dir / "config.json"
            manifest_file = tmp_dir / "manifest.json"

            # 1) Validazione completa su copia temporanea PRIMA di toccare il servizio live.
            _validate_manifest(manifest_file)

            has_cfg = cfg_file.is_file()
            if mode == "data_only":
                should_restore_config = False
                effective_mode = "data_only"
            elif mode == "data_and_config":
                if not has_cfg:
                    raise HTTPException(
                        status_code=400,
                        detail="Modalita' 'data_and_config' richiesta ma config.json non e' presente nell'archivio",
                    )
                should_restore_config = True
                effective_mode = "data_and_config"
            else:
                should_restore_config = has_cfg
                effective_mode = "data_and_config" if has_cfg else "data_only"

            if should_restore_config:
                _validate_config_file(cfg_file)

            staged_info = _stage_and_migrate_db(db_file)

            # 2) Ingresso in manutenzione, chiusura connessioni, backup di sicurezza e scambio.
            if not _RESTORE_LOCK.acquire(blocking=False):
                raise HTTPException(
                    status_code=409,
                    detail="Un altro ripristino e' gia' in corso. Attendi il completamento o riprova al riavvio.",
                )

            db_path = Path(database.DB_PATH)
            cfg_path = Path(config_module.CONFIG_FILE)
            db_path.parent.mkdir(parents=True, exist_ok=True)
            had_live_db = db_path.is_file()
            bak_name = None
            bak_path: Path | None = None
            prev_cfg_bytes: bytes | None = None
            db_swapped = False
            config_swapped = False

            database.enter_maintenance("restore")
            try:
                database.close_tracked_connections()

                if had_live_db:
                    bak_name = f"{db_path.name}.bak-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
                    bak_path = db_path.parent / bak_name
                    try:
                        _create_safety_backup(db_path, bak_path)
                    except HTTPException as exc:
                        if exc.status_code == 503:
                            raise HTTPException(
                                status_code=409,
                                detail=(
                                    "Database occupato: impossibile creare il backup di sicurezza pre-ripristino. "
                                    "Chiudi le operazioni in corso oppure esegui il ripristino al riavvio."
                                ),
                            )
                        raise

                _quiesce_live_db(db_path)

                tmp_target = db_path.with_name(db_path.name + ".restore-tmp")
                try:
                    shutil.copy2(db_file, tmp_target)
                    os.replace(tmp_target, db_path)
                    db_swapped = True
                except OSError as e:
                    try:
                        tmp_target.unlink(missing_ok=True)
                    except OSError:
                        pass
                    raise HTTPException(
                        status_code=409,
                        detail=(
                            "Impossibile sostituire il database per connessioni attive: "
                            f"riprova dopo aver chiuso le chat oppure esegui il ripristino al riavvio ({e})"
                        ),
                    )

                # 3) Config swap + riapertura e verifica live; rollback automatico su errore.
                try:
                    if should_restore_config:
                        if cfg_path.is_file():
                            prev_cfg_bytes = cfg_path.read_bytes()
                        cfg_path.parent.mkdir(parents=True, exist_ok=True)
                        _atomic_write_bytes(cfg_path, cfg_file.read_bytes())
                        config_swapped = True

                    migration_status = _verify_restored_live_db()
                    _cleanup_old_backups(db_path)
                except Exception as post_exc:
                    rolled_back = _rollback_restore(
                        db_path=db_path,
                        bak_path=bak_path,
                        had_live_db=had_live_db,
                        cfg_path=cfg_path,
                        prev_cfg_bytes=prev_cfg_bytes,
                        config_swapped=config_swapped,
                    )
                    rb_msg = (
                        "Ripristino annullato: copia precedente recuperata automaticamente."
                        if rolled_back
                        else f"Rollback automatico incompleto: recupera manualmente da {bak_name}."
                    )
                    raise HTTPException(
                        status_code=500,
                        detail=f"Errore dopo lo scambio del database ({post_exc}). {rb_msg}",
                    )
            finally:
                database.exit_maintenance()
                _RESTORE_LOCK.release()

    result = {
        "success": True,
        "restore_mode": effective_mode,
        "restored_db": True,
        "restored_config": should_restore_config,
        "db_backup": bak_name,
        "migrations_applied": staged_info["migrations_applied"],
        "schema": staged_info["schema"],
        "migrations": migration_status,
    }
    if should_restore_config:
        result["warning"] = (
            "Configurazione ripristinata: se il token API e' cambiato, "
            "aggiorna il token nelle impostazioni (la pagina potrebbe richiedere un ricaricamento)."
        )
    return result