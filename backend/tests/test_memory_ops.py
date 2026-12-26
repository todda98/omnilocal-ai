"""Mem0-style: tassonomia, ciclo ADD/UPDATE/SUPERSEDE/NOOP, intento e schema."""

import pytest
pytest.importorskip("memory_manager", reason="OmniLocal Pro module required")

import asyncio
import json
import sqlite3

import database
import memory_manager
import memory_v2
import pytest


@pytest.fixture()
def tmpdb(tmp_path, monkeypatch):
    db = tmp_path / "ops.db"
    monkeypatch.setattr(database, "DB_PATH", db)
    database.init_db()
    # niente E5/BGE nei test: FTS e numpy-hybrid bastano
    monkeypatch.setattr(memory_manager, "_V2_EMBEDDER_TRIED", True)
    monkeypatch.setattr(memory_manager, "_V2_EMBEDDER", None)
    monkeypatch.setattr(memory_manager, "_EMBEDDER", type("E", (), {"is_ready": False})())
    return db


def _v2(db, public_id):
    conn = sqlite3.connect(str(db))
    conn.row_factory = sqlite3.Row
    try:
        return memory_v2.get_memory_v2(conn, public_id)
    finally:
        conn.close()


def _list_v1():
    return database.list_memories(limit=100)


GOAL = {
    "content": "Luca vuole in futuro registrare il cibo che ha in casa e collegare Samsung Health",
    "type": "goal",
    "scope": "global",
    "domain": "global",
    "importance": 4,
    "confidence": 0.8,
    "keywords": "cibo, dispensa, Samsung Health, ricette",
    "supersedes": "",
    "reason": "intenzione futura dichiarata",
}


def test_taxonomy_accepts_new_categories(tmpdb):
    assert memory_manager.normalize_memory_type("goal") == "goal"
    assert memory_manager.normalize_memory_type("Obiettivo") == "goal"
    assert memory_manager.normalize_memory_type("vincolo") == "constraint"
    assert memory_manager.normalize_memory_type("strano") == "fact"
    item = memory_manager.store_memory("Luca non mangia lattosio", category="constraint", importance=4)
    assert item["category"] == "constraint"
    v2 = _v2(tmpdb, item["id"])
    assert v2["category"] == "constraint"
    assert v2["layer"] == "core"


def test_add_goal_then_noop_duplicate(tmpdb):
    stats = memory_manager.apply_memory_ops([GOAL], conv_id="c1", owner_id="default", domain="global")
    assert stats == {"add": 1, "update": 0, "supersede": 0, "noop": 0, "skipped": 0}
    memories = _list_v1()
    assert len(memories) == 1
    assert memories[0]["category"] == "goal"
    v2 = _v2(tmpdb, memories[0]["id"])
    assert v2["status"] == "active"
    assert v2["category"] == "goal"
    assert v2["source_type"] == "inferred"
    # identico -> NOOP
    stats = memory_manager.apply_memory_ops([GOAL], conv_id="c2")
    assert stats["noop"] == 1 and stats["add"] == 0
    assert len(_list_v1()) == 1


def test_update_enriches_existing(tmpdb):
    memory_manager.apply_memory_ops([GOAL], conv_id="c1")
    old_id = _list_v1()[0]["id"]
    enriched = dict(GOAL)
    enriched["content"] = (
        "Luca vuole in futuro registrare il cibo che ha in casa, collegare Samsung Health "
        "e generare ricette in base a dispensa, umore e stanchezza"
    )
    stats = memory_manager.apply_memory_ops([enriched], conv_id="c2")
    assert stats["update"] == 1 and stats["add"] == 0
    memories = _list_v1()
    assert len(memories) == 1
    assert memories[0]["id"] == old_id
    assert "umore e stanchezza" in memories[0]["content"]
    v2 = _v2(tmpdb, old_id)
    assert v2["status"] == "active"
    assert "umore e stanchezza" in v2["content"]


def test_supersede_changed_number_keeps_history(tmpdb):
    memory_manager.apply_memory_ops(
        [{"content": "Luca pesa 75 kg", "type": "fact", "importance": 4}], conv_id="c1"
    )
    old_id = _list_v1()[0]["id"]
    stats = memory_manager.apply_memory_ops(
        [{"content": "Luca pesa 73 kg", "type": "fact", "importance": 4}], conv_id="c2"
    )
    assert stats["supersede"] == 1
    memories = _list_v1()
    assert len(memories) == 1
    new_id = memories[0]["id"]
    assert new_id != old_id and memories[0]["content"] == "Luca pesa 73 kg"
    old_v2 = _v2(tmpdb, old_id)
    new_v2 = _v2(tmpdb, new_id)
    assert old_v2["status"] == "superseded"
    assert old_v2["superseded_by_id"] == new_v2["id"]
    assert old_v2["valid_until"]
    assert new_v2["status"] == "active"
    assert new_v2["supersedes_id"] == old_v2["id"]


def test_explicit_supersedes_reference(tmpdb):
    memory_manager.apply_memory_ops(
        [{"content": "Il massimale di squat di Luca e' 125 kg", "type": "fact", "importance": 4}]
    )
    old_id = _list_v1()[0]["id"]
    stats = memory_manager.apply_memory_ops(
        [{
            "content": "Il massimale di squat di Luca e' 130 kg",
            "type": "fact", "importance": 4, "supersedes": old_id,
        }]
    )
    assert stats["supersede"] == 1
    memories = _list_v1()
    assert len(memories) == 1 and memories[0]["id"] != old_id
    assert _v2(tmpdb, old_id)["status"] == "superseded"


def test_supersedes_unknown_id_falls_back_to_add(tmpdb):
    stats = memory_manager.apply_memory_ops(
        [{"content": "Luca si allena 3 volte a settimana", "type": "fact", "supersedes": "inesistente"}]
    )
    assert stats["add"] == 1


def test_intent_detection_and_boosts():
    assert memory_manager._detect_query_intent("Che ricette posso fare con il cibo che ho in casa?") == "food"
    assert memory_manager._detect_query_intent("Come aumento il massimale di squat?") == "fitness"
    assert memory_manager._detect_query_intent("Errore API nel backend FastAPI") == "code"
    assert memory_manager._detect_query_intent("Ciao come stai") == "general"
    assert memory_manager._INTENT_TYPE_BOOSTS["food"]["goal"] > 0
    assert memory_manager._INTENT_TYPE_BOOSTS["general"] == {}


def test_type_boost_prefers_goal_for_food_intent(tmpdb):
    conn = sqlite3.connect(str(tmpdb))
    conn.row_factory = sqlite3.Row
    try:
        memory_v2.ensure_memory_v2_schema(conn)
        memory_v2.create_memory_v2(
            conn, "Luca vuole registrare il cibo di casa con Samsung Health",
            public_id="goal-food", layer="semantic", category="goal",
            owner_id="default", domain="global", importance=4, confidence=0.8,
            status="active", source_type="inferred", embedder=None, actor="test",
        )
        memory_v2.create_memory_v2(
            conn, "Il cibo di casa scade spesso in frigorifero",
            public_id="fact-food", layer="semantic", category="fact",
            owner_id="default", domain="global", importance=4, confidence=0.8,
            status="active", source_type="inferred", embedder=None, actor="test",
        )
        base = memory_v2.search_memory_v2(
            conn, "cibo di casa", mode="chat", owner_id="default",
            domains=["global"], embedder=None, record_access=False,
        )
        boosted = memory_v2.search_memory_v2(
            conn, "cibo di casa", mode="chat", owner_id="default",
            domains=["global"], embedder=None, record_access=False,
            type_boosts={"goal": 0.5},
        )
        assert base and boosted
        assert [i["public_id"] for i in boosted][0] == boosted[0]["public_id"]
        assert boosted[0]["public_id"] == "goal-food"
    finally:
        conn.close()


class _FakeResponse:
    status_code = 200

    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


class _FakeClient:
    last_payload = None

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, headers=None, json=None):
        _FakeClient.last_payload = json
        content = _FakeClient.reply
        return _FakeResponse({"choices": [{"message": {"content": content}}]})


def test_extraction_uses_schema_and_ops(tmpdb, monkeypatch):
    monkeypatch.setattr(memory_manager, "_extraction_candidates", lambda *a, **k: [])

    async def _fake_to_thread(fn, *a, **k):
        return fn(*a, **k)
    monkeypatch.setattr(memory_manager.asyncio, "to_thread", _fake_to_thread)
    monkeypatch.setattr(memory_manager.httpx, "AsyncClient", _FakeClient)

    reply = {
        "facts": [GOAL],
        "forget": [],
        "session_summary": "Luca vuole organizzare il cibo di casa con Samsung Health.",
    }
    _FakeClient.reply = json.dumps(reply)
    asyncio.run(memory_manager.extract_and_store_memories_async(
        conv_id="conv-1", conv_title="Personal Trainer", project_id=None,
        project_name=None, user_message="Vorrei in futuro registrare il cibo che ho a casa",
        assistant_message="Ottima idea, possiamo farlo con Samsung Health.",
        server_url="http://127.0.0.1:1234/v1", model_id="local",
    ))
    payload = _FakeClient.last_payload
    assert payload["response_format"]["type"] == "json_schema"
    assert payload["response_format"]["json_schema"]["name"] == "memory_ops"
    prov = memory_manager.json.dumps(payload, ensure_ascii=False)
    assert "Ricordi candidati simili" in prov
    memories = _list_v1()
    assert len(memories) == 1 and memories[0]["category"] == "goal"
    summaries = database.list_recent_conversation_summaries(limit=5)
    assert any("Samsung Health" in (s.get("summary") or "") for s in summaries)
