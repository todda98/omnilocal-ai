"""Test per gli endpoint di backup/restore (/api/backup/*)."""
import io
import json
import sqlite3
import zipfile

import config as config_module
import database


def _make_zip(entries: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _make_valid_db_bytes(path) -> bytes:
    """Crea un minimo DB SQLite valido con la tabella conversations e lo restituisce in bytes."""
    conn = sqlite3.connect(str(path))
    conn.execute(
        "CREATE TABLE conversations (id TEXT PRIMARY KEY, title TEXT NOT NULL, "
        "model TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    conn.execute(
        "INSERT INTO conversations VALUES ('conv-1','Recuperata','m','2026-01-01T00:00:00','2026-01-01T00:00:00')"
    )
    conn.commit()
    conn.close()
    return path.read_bytes()


def test_export_requires_auth(client):
    r = client.get("/api/backup/export")
    assert r.status_code == 401


def test_export_zip_structure(client, auth):
    r = client.get("/api/backup/export", headers=auth)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/zip"
    assert r.content[:2] == b"PK"
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    names = zf.namelist()
    assert "app_data.db" in names
    assert "manifest.json" in names
    manifest = json.loads(zf.read("manifest.json"))
    assert manifest["v"] == 1
    assert manifest["app"] == "omnilocal-ai"


def _post_restore(client, auth, z: bytes):
    return client.post(
        "/api/backup/restore",
        content=z,
        headers={**auth, "Content-Type": "application/zip"},
    )


def test_restore_rejects_zip_without_db(client, auth):
    z = _make_zip({"manifest.json": "{}"})
    r = _post_restore(client, auth, z)
    assert r.status_code == 400
    assert "app_data.db" in r.json()["detail"]


def test_restore_rejects_path_traversal(client, auth):
    z = _make_zip({"app_data.db": b"x" * 512, "../evil.txt": "bad"})
    r = _post_restore(client, auth, z)
    assert r.status_code == 400


def test_restore_rejects_corrupt_db(client, auth):
    z = _make_zip({"app_data.db": b"not a sqlite file at all " * 32})
    r = _post_restore(client, auth, z)
    assert r.status_code == 400
    assert "corrotto" in r.json()["detail"]


def test_restore_roundtrip(client, auth, monkeypatch, tmp_path):
    db_file = tmp_path / "backup_target.db"
    monkeypatch.setattr(database, "DB_PATH", db_file)
    src_bytes = _make_valid_db_bytes(tmp_path / "src.db")
    z = _make_zip({"app_data.db": src_bytes})

    r = _post_restore(client, auth, z)
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is True
    assert body["restored_db"] is True
    # Il db precedente non esisteva -> nessun backup di sicurezza, db_backup None.
    assert body["db_backup"] is None

    with database.get_connection() as conn:
        rows = conn.execute("SELECT title FROM conversations WHERE id='conv-1'").fetchall()
    assert rows and rows[0]["title"] == "Recuperata"


def test_restore_creates_safety_backup(client, auth, monkeypatch, tmp_path):
    db_file = tmp_path / "target.db"
    db_file.write_bytes(b"old content")  # file esistente: verra' messo in .bak prima dello swap
    monkeypatch.setattr(database, "DB_PATH", db_file)
    src_bytes = _make_valid_db_bytes(tmp_path / "src2.db")
    z = _make_zip({"app_data.db": src_bytes})

    r = _post_restore(client, auth, z)
    assert r.status_code == 200
    body = r.json()
    assert body["db_backup"] is not None
    assert list(tmp_path.glob("target.db.bak-*")), "backup di sicurezza non creato"
    assert db_file.read_bytes() == src_bytes


def test_restore_config_optional(client, auth, monkeypatch, tmp_path):
    db_file = tmp_path / "t.db"
    monkeypatch.setattr(database, "DB_PATH", db_file)
    cfg_file = tmp_path / "config.json"
    monkeypatch.setattr(config_module, "CONFIG_FILE", cfg_file)
    src_bytes = _make_valid_db_bytes(tmp_path / "src3.db")
    cfg_payload = json.dumps({"api_token": "nuovo-token"})
    z = _make_zip({"app_data.db": src_bytes, "config.json": cfg_payload})

    r = _post_restore(client, auth, z)
    assert r.status_code == 200
    body = r.json()
    assert body["restored_config"] is True
    assert "warning" in body
    assert cfg_file.read_text(encoding="utf-8") == cfg_payload