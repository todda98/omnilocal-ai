"""Tests for first-run onboarding diagnostics, destructive API guards, and safety controls."""
from __future__ import annotations

import io
import zipfile

import pytest

import database
import pc_agent


def test_onboarding_check_requires_auth(client):
    r = client.get("/api/system/onboarding-check")
    assert r.status_code == 401


def test_onboarding_check_returns_structured_diagnostics(client, auth):
    r = client.get("/api/system/onboarding-check", headers=auth)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["ok"] is True
    assert data["recommended_tier"] in ("high", "mid", "entry", "cpu")
    assert "gpu" in data and "vram_total_gb" in data["gpu"]
    assert "disk" in data and data["disk"]["free_gb"] >= 0
    assert "llama_engine" in data and "models_found" in data["llama_engine"]
    assert "voice_engines" in data and "piper_ready" in data["voice_engines"]
    assert "security" in data and data["security"]["api_token_configured"] is True
    check_ids = {c["id"] for c in data["checks"]}
    assert {"gpu", "disk", "llm", "voice", "security"} <= check_ids
    for item in data["checks"]:
        assert item["status"] in ("ok", "warn", "missing")
        assert item["title_en"] and item["title_it"]
        assert item["detail_en"] and item["detail_it"]


def test_destructive_conversation_delete_requires_auth(client, auth):
    created = client.post("/api/conversations", headers=auth, json={"title": "To Delete"}).json()
    cid = created["id"]
    try:
        # Without auth -> 401
        unauth = client.delete(f"/api/conversations/{cid}")
        assert unauth.status_code == 401

        # With auth -> 200 and actually removed
        ok = client.delete(f"/api/conversations/{cid}", headers=auth)
        assert ok.status_code == 200
        missing = client.get(f"/api/conversations/{cid}", headers=auth)
        assert missing.status_code == 404
    finally:
        client.delete(f"/api/conversations/{cid}", headers=auth)


def test_destructive_backup_restore_guards(client, auth):
    # Unauthenticated restore blocked
    r_unauth = client.post("/api/backup/restore?mode=data_only", content=b"not-a-zip")
    assert r_unauth.status_code == 401

    # Invalid restore mode rejected
    r_mode = client.post(
        "/api/backup/restore?mode=drop_everything",
        headers={**auth, "Content-Type": "application/zip"},
        content=b"PK\x05\x06" + b"\x00" * 18,
    )
    assert r_mode.status_code == 400

    # Corrupt archive rejected cleanly
    r_bad = client.post(
        "/api/backup/restore?mode=data_only",
        headers={**auth, "Content-Type": "application/zip"},
        content=b"definitely-not-a-zip-archive",
    )
    assert r_bad.status_code == 400

    # Zip-slip path traversal archive rejected cleanly
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../escape.db", b"evil")
    r_slip = client.post(
        "/api/backup/restore?mode=data_only",
        headers={**auth, "Content-Type": "application/zip"},
        content=buf.getvalue(),
    )
    assert r_slip.status_code == 400


def test_pc_control_requires_approval_and_is_blocked_under_local_only():
    assert pc_agent._requires_human_approval("computer_control", {"action": "click", "x": 10, "y": 10}) is True
    assert "computer_control" in pc_agent.LOCAL_ONLY_BLOCKED_TOOLS
    tools, attach_mcp = pc_agent.select_agent_tools(
        allow_computer_control=True,
        allow_web_search=True,
        allow_mcp=True,
        local_only=True,
    )
    names = {t["function"]["name"] for t in tools}
    assert "computer_control" not in names
    assert "web_search" not in names
    assert attach_mcp is False
