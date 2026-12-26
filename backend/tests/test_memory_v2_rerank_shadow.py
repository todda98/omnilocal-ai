"""Fase D shadow: decisione F2 (veto/rescue) e log, senza alterare il contesto."""

import pytest
pytest.importorskip("memory_v2", reason="OmniLocal Pro module required")

import logging
import sqlite3

import database
import memory_manager
import memory_v2
import pytest


def test_f2_shadow_decision_veto_and_rescue():
    scored = [
        {"public_id": "ok", "rr": 0.9, "admitted": True},
        {"public_id": "debole", "rr": 0.05, "admitted": True},
        {"public_id": "rescue-1", "rr": 0.4, "admitted": False},
        {"public_id": "rescue-2", "rr": 0.8, "admitted": False},
        {"public_id": "irrilevante", "rr": 0.0001, "admitted": False},
    ]
    dec = memory_manager._f2_shadow_decision(scored)
    assert dec["vetoed"] == ["debole"]
    assert dec["rescue"]["public_id"] == "rescue-2"


def test_f2_shadow_decision_no_rescue_below_floor():
    scored = [{"public_id": "x", "rr": 0.0004, "admitted": False}]
    dec = memory_manager._f2_shadow_decision(scored)
    assert dec["rescue"] is None and dec["vetoed"] == []


class _FakeScorer:
    def score(self, query, texts):
        out = []
        for t in texts:
            if "sbagliato" in t:
                out.append(0.05)
            elif "giusto" in t:
                out.append(0.9)
            elif "cane" in t:
                out.append(0.8)
            else:
                out.append(0.4)
        return out


@pytest.fixture()
def tmpdb(tmp_path, monkeypatch):
    db = tmp_path / "rerank_shadow.db"
    monkeypatch.setattr(database, "DB_PATH", db)
    database.init_db()
    monkeypatch.setattr(memory_manager, "_V2_EMBEDDER_TRIED", True)
    monkeypatch.setattr(memory_manager, "_V2_EMBEDDER", None)
    monkeypatch.setattr(memory_manager, "_V2_RERANKER_TRIED", True)
    monkeypatch.setattr(memory_manager, "_V2_RERANKER", _FakeScorer())
    conn = sqlite3.connect(str(db))
    try:
        memory_v2.create_memory_v2(conn, "il gatto giusto dorme", public_id="giusto", actor="t")
        memory_v2.create_memory_v2(conn, "il gatto sbagliato fugge", public_id="sbagliato", actor="t")
        memory_v2.create_memory_v2(conn, "il cane dorme", public_id="cane", actor="t")
        conn.commit()
    finally:
        conn.close()
    return db


def test_rerank_shadow_logs_without_changing_context(tmpdb, caplog):
    with caplog.at_level(logging.INFO, logger="omnilocal.memory"):
        ctx = memory_manager.build_memory_context("come sta il gatto?")
        # lo shadow D e' asincrono in produzione: nei test chiamiamo l'inner sincrono
        memory_manager._rerank_shadow_v2_inner("come sta il gatto?")
    # la v2 trova qualcosa: il contesto restituito non dipende dallo shadow
    assert ctx
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert "memory_v2_rerank_shadow" in text
    assert "sbagliato" in text  # verrebbe vetato da F2 (rr 0.05 < 0.1)
    assert "vetoed=['sbagliato']" in text
    # il rescue e' coperto dal test puro: qui (FTS-only) 'cane' non e' candidato
    assert "rescue=None" in text
