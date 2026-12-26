"""Fase E: doppia scrittura v1->v2, cancellazioni a specchio, API candidati/storia."""

import pytest
pytest.importorskip("memory_v2", reason="OmniLocal Pro module required")

import sqlite3

import database
import memory_manager
import memory_v2
import pytest


@pytest.fixture()
def tmpdb(tmp_path, monkeypatch):
    db = tmp_path / "mirror.db"
    monkeypatch.setattr(database, "DB_PATH", db)
    database.init_db()
    # niente caricamento E5 nei test: il mirror deve funzionare anche FTS-only
    monkeypatch.setattr(memory_manager, "_V2_EMBEDDER_TRIED", True)
    monkeypatch.setattr(memory_manager, "_V2_EMBEDDER", None)
    return db


def _v2_item(db, public_id):
    conn = sqlite3.connect(str(db))
    conn.row_factory = sqlite3.Row
    try:
        return memory_v2.get_memory_v2(conn, public_id)
    finally:
        conn.close()


def test_store_memory_mirrors_to_v2(tmpdb):
    item = memory_manager.store_memory(
        content="L'utente preferisce risposte brevi",
        category="preference", importance=4,
    )
    v2 = _v2_item(tmpdb, item["id"])
    assert v2 is not None
    assert v2["content"] == "L'utente preferisce risposte brevi"
    assert v2["status"] == "active"
    assert v2["source_type"] == "explicit"
    assert abs(float(v2["confidence"]) - 0.85) < 1e-9


def test_store_memory_update_keeps_single_v2_item(tmpdb):
    first = memory_manager.store_memory(content="Il gatto si chiama Briciola", importance=3)
    again = memory_manager.store_memory(content="Il gatto si chiama Briciola", importance=5)
    assert again["id"] == first["id"]
    v2 = _v2_item(tmpdb, first["id"])
    assert v2 is not None and int(v2["importance"]) == 5


def test_inferred_confidence(tmpdb):
    item = memory_manager.store_memory(
        content="Ricordo inferito dal turno", v2_confidence=0.65, v2_source_type="inferred",
    )
    v2 = _v2_item(tmpdb, item["id"])
    assert v2 is not None
    assert v2["source_type"] == "inferred"
    assert abs(float(v2["confidence"]) - 0.65) < 1e-9


def test_delete_memory_mirrors_to_v2(tmpdb):
    item = memory_manager.store_memory(content="Da cancellare ovunque")
    assert _v2_item(tmpdb, item["id"]) is not None
    assert database.delete_memory(item["id"]) is True
    assert _v2_item(tmpdb, item["id"]) is None


def test_candidates_and_history_api(tmpdb, client, auth):
    item = memory_manager.store_memory(content="Fatto attivo specchiato")
    conn = sqlite3.connect(str(tmpdb))
    try:
        memory_v2.create_memory_v2(
            conn, "Contenuto dal web da verificare", public_id="cand-1",
            source_type="web", status="candidate", actor="test",
        )
        conn.commit()
    finally:
        conn.close()

    r = client.get("/api/memories/v2/candidates", headers=auth)
    assert r.status_code == 200
    ids = [c["public_id"] for c in r.json()["candidates"]]
    assert "cand-1" in ids
    assert item["id"] not in ids

    r = client.get(f"/api/memories/v2/{item['id']}/history", headers=auth)
    assert r.status_code == 200
    events = r.json()["events"]
    assert events and events[0]["event_type"] == "created"
