"""I server MCP stdio non devono ereditare credenziali del processo."""

import pytest
pytest.importorskip("mcp_client", reason="OmniLocal Pro module required")

import asyncio
from contextlib import asynccontextmanager

import pytest

import mcp_client

pytestmark = pytest.mark.security


class _DummySession:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def initialize(self):
        return None


def test_stdio_server_receives_scrubbed_env_plus_explicit_env(monkeypatch):
    captured = {}

    @asynccontextmanager
    async def fake_stdio_client(params):
        captured["params"] = params
        yield object(), object()

    async def fake_fn(_session):
        return "ok"

    monkeypatch.setattr(mcp_client, "stdio_client", fake_stdio_client)
    monkeypatch.setattr(
        mcp_client, "ClientSession", lambda read, write: _DummySession()
    )
    monkeypatch.setattr(
        mcp_client.secrets_vault,
        "decrypt_json",
        lambda enc, default=None: {"EXPLICIT_TOKEN": "explicit-ok"},
    )
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-secret")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "aws-test-secret")
    monkeypatch.setenv("SAFE_LOCAL_VAR", "keep-me")

    result = asyncio.run(
        mcp_client._with_mcp_session(
            {
                "transport": "stdio",
                "command": "python",
                "args": ["-c", "pass"],
                "env_enc": "cifrato",
            },
            fake_fn,
        )
    )

    assert result == "ok"
    passed_env = captured["params"].env
    assert passed_env["EXPLICIT_TOKEN"] == "explicit-ok"
    assert passed_env["SAFE_LOCAL_VAR"] == "keep-me"
    assert "OPENAI_API_KEY" not in passed_env
    assert "AWS_SECRET_ACCESS_KEY" not in passed_env
