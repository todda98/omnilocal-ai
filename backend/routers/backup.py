"""Backup e ripristino dei dati OmniLocal (database + configurazione).

- GET  /api/backup/export  -> zip con app_data.db (+ WAL fuso), config.json e manifest.json
- POST /api/backup/restore -> risostituisce il database da un zip caricato,
  con backup di sicurezza del DB attuale e validazione integrale dell'archive.
"""
import io
import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

import config as config_module
import database

router = APIRouter()

MAX_ZIP_BYTES = 300 * 1024 * 1024          # limite archive caricato
MAX_UNCOMPRESSED_BYTES = 600 * 1024 * 1024  # limite contenuto decompresso
KEEP_BACKUPS = 3                            # quanti .bak conservare


def _checkpoint_db() -> None:
    """Fonde il WAL (se attivo) nel DB principale prima della copia."""
    try:
        with database.get_connection() as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    except Exception:
        pass  # DB occupato o non in WAL: la copia comunque funziona


def _build_backup_zip() -> bytes:
    _checkpoint_db()
    buf = io.BytesIO()
    db_path = Path(database.DB_PATH)
    cfg_path = Path(config_module.CONFIG_FILE)
    manifest: dict = {
        "v": 1,
        "app": "omnilocal-ai",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "files": [],
    }
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        if db_path.is_file():
            zf.write(db_path, "app_data.db")
            manifest["files"].append({"name": "app_data.db", "size": db_path.stat().st_size})
        if cfg_path.is_file():
            zf.write(cfg_path, "config.json")
            manifest["files"].append({"name": "config.json", "size": cfg_path.stat().st_size})
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))
    return buf.getvalue()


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


@router.post("/api/backup/restore")
async def api_backup_restore(request: Request):
    # Il body e' l'archive zip grezza (Content-Type: application/zip): niente
    # multipart, quindi nessuna dipendenza extra richiesta.
    raw = await request.body()
    zf = _validate_zip(raw)
    with zf:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            zf.extractall(tmp_dir)
            db_file = tmp_dir / "app_data.db"

            # Validazione: il file deve essere un SQLite integro con le tabelle attese.
            conn = None
            try:
                conn = sqlite3.connect(str(db_file))
                try:
                    rows = conn.execute("PRAGMA integrity_check").fetchall()
                    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                except sqlite3.DatabaseError:
                    raise HTTPException(status_code=400, detail="Database nel backup corrotto")
                if not rows or rows[0][0] != "ok":
                    raise HTTPException(status_code=400, detail="Database nel backup corrotto")
                if "conversations" not in tables:
                    raise HTTPException(status_code=400, detail="Database nel backup non valido (tabelle mancanti)")
            finally:
                if conn is not None:
                    conn.close()

            db_path = Path(database.DB_PATH)
            db_path.parent.mkdir(parents=True, exist_ok=True)

            # Backup di sicurezza del DB attuale (i piu' vecchi oltre KEEP_BACKUPS vengono rimossi).
            bak_name = None
            if db_path.is_file():
                bak_name = f"{db_path.name}.bak-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
                shutil.copy2(db_path, db_path.parent / bak_name)
                _cleanup_old_backups(db_path)

            # Swap atomico: copia in un file temporaneo nella stessa cartella, poi os.replace.
            # Se il DB e' bloccato (chat in corso) os.replace fallisce senza toccare l'originale.
            tmp_target = db_path.with_name(db_path.name + ".restore-tmp")
            try:
                shutil.copy2(db_file, tmp_target)
                os.replace(tmp_target, db_path)
            except OSError as e:
                try:
                    tmp_target.unlink(missing_ok=True)
                except OSError:
                    pass
                raise HTTPException(
                    status_code=409,
                    detail=f"Impossibile sostituire il database (chiudi le chat in corso e riprova): {e}",
                )

            # config.json opzionale: ripristinala solo se presente e valida come JSON.
            restored_config = False
            cfg_file = tmp_dir / "config.json"
            if cfg_file.is_file():
                try:
                    json.loads(cfg_file.read_text(encoding="utf-8"))
                    shutil.copy2(cfg_file, Path(config_module.CONFIG_FILE))
                    restored_config = True
                except Exception:
                    pass  # config non valida: si mantiene quella attuale

    result = {
        "success": True,
        "restored_db": True,
        "restored_config": restored_config,
        "db_backup": bak_name,
    }
    if restored_config:
        result["warning"] = (
            "Configurazione ripristinata: se il token API e' cambiato, "
            "aggiorna il token nelle impostazioni (la pagina potrebbe richiedere un ricaricamento)."
        )
    return result