import pytest
pytest.importorskip("memory_manager", reason="OmniLocal Pro module required")

import asyncio
import copy
import json
import sqlite3

import pytest

import database
import memory_manager
import memory_v2


@pytest.fixture()
def tmpdb(tmp_path, monkeypatch):
    db = tmp_path / "metrics.db"
    monkeypatch.setattr(database, "DB_PATH", db)
    database.init_db()
    monkeypatch.setattr(memory_manager, "_V2_EMBEDDER_TRIED", True)
    monkeypatch.setattr(memory_manager, "_V2_EMBEDDER", None)
    monkeypatch.setattr(memory_manager, "_EMBEDDER", type("E", (), {"is_ready": False})())
    return db


GOAL = {
    "content": "Luca vuole registrare il cibo che ha in casa e collegare Samsung Health",
    "type": "goal",
    "scope": "global",
    "domain": "fitness",
    "importance": 5,
    "confidence": 0.95,
    "keywords": "cibo, casa, Samsung Health",
    "supersedes": "",
    "reason": "desiderio espresso dall'utente",
}


def test_metrics_persisted_and_aggregated(tmpdb):
    database.record_memory_metric(
        "live_query", intent="food", latency_ms=12.5, ctx_chars=280,
        meta={"e5": True},
    )
    database.record_memory_metric(
        "live_query", intent="code", latency_ms=30.0, ctx_chars=0,
        meta={"e5": True},
    )
    database.record_memory_metric("rerank_shadow", latency_ms=100.0)
    database.record_memory_metric("extraction_error", meta={"error": "HTTP 502"})

    stats = memory_manager.apply_memory_ops([GOAL], conv_id="c1", domain="fitness")
    assert stats["add"] == 1

    summary = database.get_memory_metrics_summary(days=7)
    assert summary["ops"]["events"] == 1
    assert summary["ops"]["add"] == 1
    assert summary["live"]["queries"] == 2
    assert summary["live"]["non_empty"] == 1
    assert summary["live"]["avg_ms"] == pytest.approx(21.25)
    assert summary["live"]["intents"] == {"code": 1, "food": 1}
    assert summary["rerank_shadow"]["runs"] == 1
    assert summary["rerank_shadow"]["avg_ms"] == pytest.approx(100.0)
    assert summary["extraction_errors"] == 1
    assert summary["by_day"] and summary["by_day"][0]["add"] == 1
    assert summary["by_day"][0]["live_queries"] == 2
    assert summary["memories"]["active"] >= 1
    assert summary["memories"]["by_category"].get("goal") == 1


def test_layer_mapping_goal_and_constraint_core(tmpdb):
    assert memory_v2._layer_for_v1_category("goal", "global") == "core"
    assert memory_v2._layer_for_v1_category("constraint", "global") == "core"
    assert memory_v2._layer_for_v1_category("decision", "global") == "semantic"
    assert memory_v2._layer_for_v1_category("decision", "project") == "project"
    assert memory_v2._layer_for_v1_category("episode", "global") == "episodic"

    conn = sqlite3.connect(str(tmpdb))
    conn.row_factory = sqlite3.Row
    try:
        memory_v2.create_memory_v2(
            conn, "Luca vuole registrare la dispensa", public_id="g-old",
            layer="semantic", category="goal", owner_id="default", domain="fitness",
            importance=5, confidence=0.9, status="active", source_type="inferred",
            embedder=None, actor="test",
        )
        memory_v2.create_memory_v2(
            conn, "L'assistente non ha accesso diretto a Samsung Health",
            public_id="c-old", layer="semantic", category="constraint",
            owner_id="default", domain="fitness", importance=4, confidence=0.9,
            status="active", source_type="inferred", embedder=None, actor="test",
        )
        updated = memory_v2.backfill_v1_category_layers(conn)
        assert updated == 2
        assert memory_v2.get_memory_v2(conn, "g-old")["layer"] == "core"
        assert memory_v2.get_memory_v2(conn, "c-old")["layer"] == "core"
    finally:
        conn.close()


class _Resp:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


class _ScriptedClient:
    scripted = []
    calls = []

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, headers=None, json=None):
        _ScriptedClient.calls.append(copy.deepcopy(json))
        status, payload = _ScriptedClient.scripted.pop(0)
        return _Resp(status, payload)


def _patch_extraction(monkeypatch):
    async def _fake_to_thread(fn, *a, **k):
        return fn(*a, **k)

    async def _no_sleep(_):
        return None

    monkeypatch.setattr(memory_manager, "_extraction_candidates", lambda *a, **k: [])
    monkeypatch.setattr(memory_manager.asyncio, "to_thread", _fake_to_thread)
    monkeypatch.setattr(memory_manager.asyncio, "sleep", _no_sleep)
    monkeypatch.setattr(memory_manager.httpx, "AsyncClient", _ScriptedClient)


def _reply():
    return {"choices": [{"message": {"content": json.dumps({
        "facts": [GOAL], "forget": [],
        "session_summary": "Luca vuole registrare il cibo di casa e collegare Samsung Health.",
    })}}]}


def test_extraction_retries_502_and_saves_goal_memory(tmpdb, monkeypatch):
    _patch_extraction(monkeypatch)
    _ScriptedClient.calls = []
    _ScriptedClient.scripted = [(502, None), (200, _reply())]

    asyncio.run(memory_manager.extract_and_store_memories_async(
        conv_id="conv-502", conv_title="Personal Trainer", project_id=None,
        project_name=None,
        user_message="Vorrei in futuro registrare il cibo che ho in casa e collegare Samsung Health",
        assistant_message="Possiamo farlo con un formato dispensa e Samsung Health.",
        server_url="http://127.0.0.1:1234/v1", model_id="local",
        owner_id="default", domain="fitness",
    ))

    assert len(_ScriptedClient.calls) == 2
    memories = database.list_memories(limit=20)
    assert len(memories) == 1 and memories[0]["category"] == "goal"
    summary = database.get_memory_metrics_summary(days=7)
    assert summary["ops"]["events"] == 1
    assert summary["ops"]["add"] == 1
    assert summary["extraction_errors"] == 0
    conn = sqlite3.connect(str(tmpdb))
    conn.row_factory = sqlite3.Row
    try:
        v2 = memory_v2.get_memory_v2(conn, memories[0]["id"])
        assert v2 is not None and v2["category"] == "goal"
        assert v2["layer"] == "core"
    finally:
        conn.close()


def test_extraction_400_falls_back_without_schema(tmpdb, monkeypatch):
    _patch_extraction(monkeypatch)
    _ScriptedClient.calls = []
    _ScriptedClient.scripted = [(400, None), (200, _reply())]

    asyncio.run(memory_manager.extract_and_store_memories_async(
        conv_id="conv-400", conv_title="Personal Trainer", project_id=None,
        project_name=None, user_message="Vorrei registrare il cibo di casa",
        assistant_message="Certo, usiamo Samsung Health.",
        server_url="http://127.0.0.1:1234/v1", model_id="local",
    ))

    assert len(_ScriptedClient.calls) == 2
    assert "response_format" in _ScriptedClient.calls[0]
    assert "response_format" not in _ScriptedClient.calls[1]
    assert len(database.list_memories(limit=20)) == 1


def test_extraction_failure_records_metric(tmpdb, monkeypatch):
    _patch_extraction(monkeypatch)
    _ScriptedClient.calls = []
    _ScriptedClient.scripted = [(502, None), (502, None)]

    asyncio.run(memory_manager.extract_and_store_memories_async(
        conv_id="conv-err", conv_title="Personal Trainer", project_id=None,
        project_name=None, user_message="Vorrei registrare il cibo di casa",
        assistant_message="Certo.",
        server_url="http://127.0.0.1:1234/v1", model_id="local",
    ))
    assert database.list_memories(limit=20) == []
    summary = database.get_memory_metrics_summary(days=7)
    assert summary["extraction_errors"] == 1
    assert summary["ops"]["events"] == 0
