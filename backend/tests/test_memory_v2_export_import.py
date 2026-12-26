"""Fase G: export/import v2 (plain + cifrato), merge e replace."""

import pytest
pytest.importorskip("memory_v2", reason="OmniLocal Pro module required")

import sqlite3

import memory_v2
import pytest


@pytest.fixture()
def src():
    conn = sqlite3.connect(":memory:")
    memory_v2.ensure_memory_v2_schema(conn)
    memory_v2.create_memory_v2(conn, "Il progetto Alpha usa il blu", public_id="i1", actor="t",
                               embedding=[0.1, 0.2, 0.3], embedding_model_id="test-model")
    memory_v2.create_memory_v2(conn, "Nota candidata dal web", public_id="i2", source_type="web",
                               status="candidate", actor="t")
    conn.commit()
    return conn


def _dst():
    conn = sqlite3.connect(":memory:")
    memory_v2.ensure_memory_v2_schema(conn)
    return conn


def test_export_import_roundtrip_plain(src):
    payload = memory_v2.export_memory_v2(src)
    dst = _dst()
    counts = memory_v2.import_memory_v2(dst, payload, mode="merge")
    assert counts["imported"] == 2 and counts["embeddings"] == 1 and counts["events"] >= 2
    item = memory_v2.get_memory_v2(dst, "i1")
    assert item is not None and item["content"] == "Il progetto Alpha usa il blu"
    cand = memory_v2.get_memory_v2(dst, "i2")
    assert cand is not None and cand["status"] == "candidate"


def test_import_merge_skips_existing(src):
    payload = memory_v2.export_memory_v2(src)
    dst = _dst()
    memory_v2.import_memory_v2(dst, payload, mode="merge")
    again = memory_v2.import_memory_v2(dst, payload, mode="merge")
    assert again["imported"] == 0 and again["skipped"] == 2


def test_import_replace_wipes(src):
    payload = memory_v2.export_memory_v2(src)
    dst = _dst()
    memory_v2.create_memory_v2(dst, "Ricordo da buttare", public_id="old", actor="t")
    dst.commit()
    counts = memory_v2.import_memory_v2(dst, payload, mode="replace")
    assert counts["imported"] == 2
    assert memory_v2.get_memory_v2(dst, "old") is None


def test_encrypted_roundtrip_and_wrong_passphrase(src):
    payload = memory_v2.export_memory_v2(src)
    token = memory_v2.encrypt_export(payload, "pass-corretta")
    assert token.startswith(memory_v2._ENC_PREFIX)
    assert "Alpha" not in token  # cifrato: nessun testo in chiaro nel token
    back = memory_v2.decrypt_export(token, "pass-corretta")
    assert back["format"] == memory_v2.EXPORT_FORMAT
    with pytest.raises(Exception):
        memory_v2.decrypt_export(token, "pass-sbagliata")


def test_bad_payload_rejected():
    with pytest.raises(ValueError):
        memory_v2.import_memory_v2(_dst(), {"format": "altro"}, mode="merge")


def test_api_export_import_encrypted(tmp_path, monkeypatch, client, auth):
    import database

    db = tmp_path / "g.db"
    monkeypatch.setattr(database, "DB_PATH", db)
    database.init_db()
    conn = sqlite3.connect(str(db))
    try:
        memory_v2.create_memory_v2(conn, "Fatto da esportare via API", public_id="api-1", actor="t")
        conn.commit()
    finally:
        conn.close()

    r = client.post("/api/memories/v2/export", json={"passphrase": "pw"}, headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert body["encrypted"] is True and "Fatto da esportare" not in body["data"]

    r2 = client.post(
        "/api/memories/v2/import",
        json={"mode": "merge", "passphrase": "pw", "data": body["data"]},
        headers=auth,
    )
    assert r2.status_code == 200
    assert r2.json()["skipped"] == 1  # gia' presente

    r3 = client.post(
        "/api/memories/v2/import",
        json={"mode": "merge", "passphrase": "sbagliata", "data": body["data"]},
        headers=auth,
    )
    assert r3.status_code == 400
