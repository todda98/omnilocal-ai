"""Fase F: politica di accesso memoria (segreti, scope agente/progetto, sensibilita')."""

import pytest
pytest.importorskip("memory_v2", reason="OmniLocal Pro module required")

import sqlite3

import memory_v2
import pytest


@pytest.fixture()
def conn():
    c = sqlite3.connect(":memory:")
    memory_v2.ensure_memory_v2_schema(c)
    yield c
    c.close()


def _mk(conn, pid, content, **kw):
    return memory_v2.create_memory_v2(conn, content, public_id=pid, actor="test", **kw)


@pytest.fixture()
def seeded(conn):
    _mk(conn, "g1", "il progetto Alpha usa il blu", scope_type="global")
    _mk(conn, "g2", "il progetto Alpha e personale", scope_type="global", sensitivity="personal")
    _mk(conn, "a1", "nota Alpha riservata agente uno", scope_type="agent", agent_id="agente-1")
    _mk(conn, "a2", "nota Alpha riservata agente due", scope_type="agent", agent_id="agente-2")
    _mk(conn, "p1", "il progetto Alpha dettagli", scope_type="project", project_id="proj-1")
    _mk(conn, "p2", "il progetto Alpha altro", scope_type="project", project_id="proj-2")
    _mk(conn, "s1", "il progetto Alpha sessione", scope_type="session")
    conn.commit()
    return conn


def _contents(items):
    return {i["public_id"] for i in items}


def test_user_sees_global_and_own_project_only(seeded):
    items = memory_v2.search_memory_v2(seeded, "progetto Alpha", include_all_projects=False, record_access=False)
    ids = _contents(items)
    assert "g1" in ids and "g2" in ids       # utente: anche personali
    assert "a1" not in ids and "a2" not in ids  # scope agente invisibile senza agente
    assert "p1" not in ids                   # progetto non dichiarato
    assert "s1" not in ids                   # sessione mai


def test_project_scope_requires_project(seeded):
    items = memory_v2.search_memory_v2(
        seeded, "progetto Alpha", project_id="proj-1", include_all_projects=False, record_access=False)
    ids = _contents(items)
    assert "p1" in ids and "p2" not in ids


def test_agent_sees_own_agent_scope_not_others(seeded):
    items = memory_v2.search_memory_v2(
        seeded, "Alpha riservata", agent_id="agente-1", include_all_projects=True, record_access=False)
    ids = _contents(items)
    assert "a1" in ids and "a2" not in ids


def test_agent_never_sees_personal_sensitive_unless_allowed(seeded):
    denied = _contents(memory_v2.search_memory_v2(
        seeded, "progetto Alpha personale", agent_id="agente-1", record_access=False))
    assert "g2" not in denied
    allowed = _contents(memory_v2.search_memory_v2(
        seeded, "progetto Alpha personale", agent_id="agente-1", allow_sensitive=True, record_access=False))
    assert "g2" in allowed


def test_secret_never_accessible(seeded):
    # create rifiuta i segreti; un segreto importato/legacy resta escluso ovunque.
    with pytest.raises(ValueError):
        _mk(seeded, "x1", "segreto", sensitivity="secret")
    seeded.execute(
        "INSERT INTO memory_items(public_id, layer, category, scope_type, content, normalized_content,"
        " keywords, importance, confidence, status, source_type, sensitivity, content_hash, created_at, updated_at)"
        " VALUES ('sec1','semantic','fact','global','il progetto Alpha segreto','', '', 3, 0.9, 'active',"
        " 'import', 'secret', 'hash-sec1', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')"
    )
    seeded.commit()
    for kw in ({}, {"agent_id": "agente-1"}, {"agent_id": "agente-1", "allow_sensitive": True}):
        ids = _contents(memory_v2.search_memory_v2(seeded, "progetto Alpha segreto", record_access=False, **kw))
        assert "sec1" not in ids


def test_memory_access_allowed_pure():
    base = {"sensitivity": "normal", "status": "active", "scope_type": "global"}
    assert memory_v2.memory_access_allowed(base)
    assert not memory_v2.memory_access_allowed({**base, "sensitivity": "secret"})
    assert not memory_v2.memory_access_allowed({**base, "status": "candidate"})
    assert not memory_v2.memory_access_allowed(
        {**base, "sensitivity": "personal"}, agent_id="a1")
    assert memory_v2.memory_access_allowed(
        {**base, "sensitivity": "personal"}, agent_id="a1", allow_sensitive=True)
    assert memory_v2.memory_access_allowed(
        {**base, "scope_type": "agent", "agent_id": "a1"}, agent_id="a1")
    assert not memory_v2.memory_access_allowed(
        {**base, "scope_type": "agent", "agent_id": "a1"}, agent_id="a2")
    assert not memory_v2.memory_access_allowed({**base, "scope_type": "session"})
