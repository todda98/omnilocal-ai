"""Test Fase 1.1 (sicurezza agente): default safe, blocklist hard, sandbox, approvazione umana."""
import asyncio
from pathlib import Path

import pytest

import pc_agent
import tool_approval


# ---------------------------------------------------------------- default DB

def test_agent_defaults_off_and_sandbox(tmp_path, monkeypatch):
    import database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "fresh.db")
    database.init_db()
    settings = database.get_settings()
    assert settings.get("agent_mode") == "off"
    assert settings.get("agent_access_level") == "sandbox"


# ------------------------------------------------------- hard blocklist full

@pytest.mark.parametrize("cmd", [
    "format C:",
    "diskpart",
    "bcdedit /set {current} safeboot",
    "mkfs.ext4 /dev/sda1",
    "wipefs -a /dev/sdb",
    "dd if=/dev/zero of=/dev/sda",
])
def test_hard_blocklist_enforced_even_in_full(cmd):
    assert pc_agent._is_dangerous_command(cmd, "full") is not None


def test_hard_blocklist_enforced_in_sandbox_and_standard(cmd=None):
    for level in ("sandbox", "standard"):
        assert pc_agent._is_dangerous_command("rm -rf /", level) is not None


def test_soft_dangerous_allowed_in_full_but_blocked_otherwise():
    # `del /f C:\...` e' nella sola DANGEROUS list, non in quella hard.
    assert pc_agent._is_dangerous_command("del /f C:\\temp\\x.txt", "full") is None
    assert pc_agent._is_dangerous_command("del /f C:\\temp\\x.txt", "standard") is not None
    assert pc_agent._is_dangerous_command("echo ciao", "full") is None


# ------------------------------------------------------------------- sandbox

def test_sandbox_blocks_paths_outside_project_root():
    outside = Path("C:/Windows/temp/x.txt")
    assert pc_agent._sandbox_allows_path(outside, "sandbox") is False
    assert pc_agent._sandbox_allows_path(outside, "standard") is True
    assert pc_agent._sandbox_allows_path(outside, "full") is True
    inside = pc_agent.DEFAULT_CWD / "scratch" / "probe.txt"
    assert pc_agent._sandbox_allows_path(inside, "sandbox") is True


def test_write_file_refused_outside_sandbox():
    res = pc_agent._tool_write_file(str(Path.home() / "omnilocal_sandbox_probe.txt"), "x", access_level="sandbox")
    assert res.startswith("ERROR:")
    assert "sandbox" in res.lower()


def test_write_file_allowed_inside_sandbox(tmp_path, monkeypatch):
    # Dentro la root del progetto (scratch) la scrittura e' permessa.
    target = pc_agent.SCRATCH_ROOTS[0] / "_probe_test.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    res = pc_agent._tool_write_file(str(target), "probe", access_level="sandbox")
    assert res.startswith("Created") or res.startswith("Overwrote")
    target.unlink(missing_ok=True)


# -------------------------------------------------------------- approvals UI

def test_requires_human_approval_rules():
    # Read-only safe dev commands are auto-approved; mutating or arbitrary commands require approval
    assert pc_agent._requires_human_approval("run_command", {"command": "dir"}) is False
    assert pc_agent._requires_human_approval("run_command", {"command": "del important.txt"}) is True
    assert pc_agent._requires_human_approval("run_command", {"command": "curl https://example.com"}) is True
    assert pc_agent._requires_human_approval("computer_control", {"action": "click"}) is True
    assert pc_agent._requires_human_approval("email_send_message", {"to": "a@b.com"}) is True
    scratch_write = {"path": str(pc_agent.SCRATCH_ROOTS[0] / "a.txt")}
    assert pc_agent._requires_human_approval("write_file", scratch_write) is False
    assert pc_agent._requires_human_approval("write_file", {"path": str(pc_agent.DEFAULT_CWD / "main.py")}) is True
    assert pc_agent._requires_human_approval("read_file", {"path": "x"}) is False
    assert pc_agent._requires_human_approval("run_command", {"command": "del important.txt"}, skip_approval=True) is False


# ------------------------------------------------------------ approval flow

def test_approval_approve_and_deny():
    async def scenario():
        cid_a = tool_approval.create_request("run_command", {"command": "a"})
        cid_d = tool_approval.create_request("run_command", {"command": "d"})
        assert tool_approval.resolve(cid_a, approve=True) is True
        assert tool_approval.resolve(cid_d, approve=False) is True
        assert await tool_approval.wait_decision(cid_a, timeout=1) == "approve"
        assert await tool_approval.wait_decision(cid_d, timeout=1) == "deny"
        # Richiesta inesistente -> deny (fail-closed)
        assert await tool_approval.wait_decision("apr_missing", timeout=1) == "deny"

    asyncio.run(scenario())


def test_approval_timeout_is_deny():
    async def scenario():
        cid = tool_approval.create_request("write_file", {"path": "x"})
        decision = await tool_approval.wait_decision(cid, timeout=0.05)
        assert decision == "timeout"

    asyncio.run(scenario())


def test_session_approval_skips_future_prompts():
    tool_approval.clear_session_approvals()
    assert tool_approval.session_approved("run_command") is False

    async def scenario():
        cid = tool_approval.create_request("run_command", {"command": "x"})
        tool_approval.resolve(cid, approve=True, session=True)
        await tool_approval.wait_decision(cid, timeout=1)

    asyncio.run(scenario())
    assert tool_approval.session_approved("run_command") is True
    tool_approval.clear_session_approvals()
    assert tool_approval.session_approved("run_command") is False


# ------------------------------------------------------------- API endpoints

def test_approve_endpoint_404_for_unknown(client, auth):
    pytest.importorskip("routers.agent", reason="OmniLocal Pro module required")
    r = client.post("/api/agent/approve/apr_doesnotexist", json={"approve": True}, headers=auth)
    assert r.status_code == 404


def test_pending_approvals_endpoint(client, auth):
    pytest.importorskip("routers.agent", reason="OmniLocal Pro module required")
    r = client.get("/api/agent/approvals/pending", headers=auth)
    assert r.status_code == 200
    assert "pending" in r.json()