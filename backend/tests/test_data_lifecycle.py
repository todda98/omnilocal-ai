"""Test del ciclo di vita dei dati: backup, sicurezza, export memorie e DATA_DIR."""

import pytest
pytest.importorskip("memory_v2", reason="OmniLocal Pro module required")

import io
import json
import os
import sqlite3
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

import config as config_module
import database
import memory_v2


def _make_valid_db(path: Path) -> bytes:
    conn = sqlite3.connect(str(path))
    conn.execute(
        "CREATE TABLE conversations (id TEXT PRIMARY KEY, title TEXT NOT NULL, "
        "model TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    conn.execute(
        "INSERT INTO conversations VALUES "
        "('conv-1','Ciclo di vita','m','2026-01-01T00:00:00','2026-01-01T00:00:00')"
    )
    conn.commit()
    conn.close()
    return path.read_bytes()


def _make_zip(entries: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_backup_export_excludes_media_and_models(client, auth, monkeypatch, tmp_path):
    db_file = tmp_path / "app_data.db"
    db_file.write_bytes(_make_valid_db(tmp_path / "src.db"))
    monkeypatch.setattr(database, "DB_PATH", db_file)
    monkeypatch.setattr(config_module, "CONFIG_FILE", tmp_path / "config.json")

    r = client.get("/api/backup/export", headers=auth)
    assert r.status_code == 200
    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        names = set(zf.namelist())
        manifest = json.loads(zf.read("manifest.json"))

    assert names <= {"app_data.db", "config.json", "manifest.json"}
    assert "app_data.db" in names
    excluded = " ".join(manifest["excluded"]).lower()
    assert "media_files" in excluded
    assert "llm_models" in excluded
    assert not any("media" in name or "model" in name for name in names)


def test_restore_creates_safety_backup(client, auth, monkeypatch, tmp_path):
    target = tmp_path / "target.db"
    target.write_bytes(b"old content")
    monkeypatch.setattr(database, "DB_PATH", target)
    monkeypatch.setattr(config_module, "CONFIG_FILE", tmp_path / "config.json")

    src_bytes = _make_valid_db(tmp_path / "restore-src.db")
    z = _make_zip({"app_data.db": src_bytes})
    r = client.post(
        "/api/backup/restore",
        content=z,
        headers={**auth, "Content-Type": "application/zip"},
    )
    assert r.status_code == 200
    assert r.json()["db_backup"] is not None
    baks = list(tmp_path.glob("target.db.bak-*"))
    assert baks, "backup di sicurezza non creato"
    assert baks[0].read_bytes() == b"old content"
    with database.get_connection() as conn:
        title = conn.execute(
            "SELECT title FROM conversations WHERE id = 'conv-1'"
        ).fetchone()[0]
    assert title == "Ciclo di vita"


def test_memory_export_excludes_secrets_and_rejects_secret_sensitivity(
    client, auth, monkeypatch, tmp_path
):
    db = tmp_path / "lifecycle.db"
    monkeypatch.setattr(database, "DB_PATH", db)
    database.init_db()

    conn = sqlite3.connect(str(db))
    try:
        memory_v2.ensure_memory_v2_schema(conn)
        memory_v2.create_memory_v2(conn, "Ricordo esportabile", public_id="m-1", actor="t")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
        conn.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
            ("api_key", "sk-sentinel-da-non-esportare"),
        )
        conn.commit()
        with pytest.raises(ValueError, match="segreti"):
            memory_v2.create_memory_v2(
                conn, "Non deve essere segreto", public_id="m-secret",
                sensitivity="secret", actor="t",
            )
    finally:
        conn.close()

    r = client.post("/api/memories/v2/export", json={}, headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert body["encrypted"] is False
    serialized = json.dumps(body["data"], ensure_ascii=False)
    assert "sk-sentinel-da-non-esportare" not in serialized
    assert any(item.get("content") == "Ricordo esportabile" for item in body["data"]["items"])
    assert "settings" not in serialized


def test_db_path_respects_omnilocal_data_dir(tmp_path):
    env = dict(os.environ)
    env["OMNILOCAL_DATA_DIR"] = str(tmp_path)
    code = "import database; print(database.DB_PATH)"
    out = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(Path(__file__).resolve().parents[1]),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert Path(out.stdout.strip()) == tmp_path / "app_data.db"
