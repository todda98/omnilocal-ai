"""P0-4: verifica che il Privacy Lock (local_only) blocchi davvero ogni canale esterno."""
from __future__ import annotations

import pytest
pytest.importorskip("agent_runner", reason="OmniLocal Pro module required")


import asyncio
import json
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest

import agent_runner
import database
import lux_tts_engine
import pc_agent
import qwen3_tts_engine
import voice_engine

pytestmark = pytest.mark.security


@pytest.fixture()
def isolated_db(tmp_path, monkeypatch):
    db_file = tmp_path / "privacy_enforcement.db"
    monkeypatch.setattr(database, "DB_PATH", db_file)
    database.init_db()
    return db_file


class _FakeSSEResponse:
    def __init__(self, lines):
        self.status_code = 200
        self._lines = lines

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def aread(self):
        return b""

    async def aiter_lines(self):
        for line in self._lines:
            yield line


def _sse_lines(*deltas):
    lines = [
        "data: " + json.dumps({"choices": [{"delta": {"content": c}}]})
        for c in deltas
    ]
    lines.append("data: " + json.dumps({"timings": {"predicted_n": 8, "prompt_n": 12, "predicted_per_second": 100.0}}))
    lines.append("data: [DONE]")
    return lines


def _setup_local_target(monkeypatch, chat_router):
    from llama_manager import llama_manager

    monkeypatch.setattr(llama_manager, "check_health", lambda: True)
    monkeypatch.setattr(chat_router, "ensure_llama_server", lambda: True)
    monkeypatch.setattr(
        chat_router.llm_providers,
        "resolve_active_llm_target",
        lambda settings, lm, requested_model=None: {
            "provider": "local",
            "v1_url": "http://127.0.0.1:8080/v1",
            "model_id": requested_model or "Qwen4-test",
            "headers": {},
            "is_local_llama": True,
            "configured": True,
            "supports_vision": True,
        },
    )


def test_select_agent_tools_local_only_rimuove_tool_di_rete_e_mcp():
    tools, attach_mcp = pc_agent.select_agent_tools(
        allow_web_search=True,
        allow_subagents=True,
        allow_computer_control=True,
        allow_mcp=True,
        web_focus=True,
        tool_allowlist=[
            "web_search",
            "fetch_url",
            "run_command",
            "computer_control",
            "delegate_subagent",
            "read_file",
            "save_memory",
        ],
        local_only=True,
    )
    names = {t["function"]["name"] for t in tools}
    assert names == {"read_file", "save_memory"}
    assert attach_mcp is False

    tools_off, attach_off = pc_agent.select_agent_tools(
        tool_allowlist=["web_search", "run_command", "delegate_subagent", "read_file"],
        allow_mcp=True,
        local_only=False,
    )
    names_off = {t["function"]["name"] for t in tools_off}
    assert {"web_search", "run_command", "delegate_subagent"} <= names_off
    assert attach_off is True


def test_stream_agent_chat_local_only_non_interroga_mcp_e_filtra_i_tool(monkeypatch):
    mcp_calls = []
    payloads = []

    import mcp_client

    def fake_mcp(**kwargs):
        mcp_calls.append(kwargs)
        return [], ""

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def stream(self, method, url, json=None, headers=None):
            payloads.append(json or {})
            return _FakeSSEResponse(_sse_lines("Risposta locale"))

    monkeypatch.setattr(mcp_client, "get_mcp_tools_for_agent", fake_mcp)
    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    async def _run(local_only: bool):
        events = []
        async for ev in pc_agent.stream_agent_chat(
            server_url="http://127.0.0.1:8080/v1",
            model_id="Qwen4-test",
            messages=[{"role": "user", "content": "ciao"}],
            temperature=0.3,
            max_tokens=256,
            reasoning_effort=None,
            allow_web_search=True,
            allow_subagents=True,
            allow_computer_control=True,
            allow_mcp=True,
            max_steps=1,
            local_only=local_only,
        ):
            events.append(ev)
        return events

    asyncio.run(_run(local_only=True))
    assert mcp_calls == []
    tool_names = {t["function"]["name"] for t in payloads[0].get("tools", [])}
    assert "read_file" in tool_names
    assert tool_names.isdisjoint(pc_agent.LOCAL_ONLY_BLOCKED_TOOLS)

    asyncio.run(_run(local_only=False))
    assert len(mcp_calls) == 1


def test_chat_direct_local_only_non_chiama_web_search_ne_meteo(client, auth, monkeypatch, isolated_db):
    import routers.chat as chat_router
    import weather

    database.save_settings({"llm_provider": "local", "web_search": "on"})
    database.upsert_persona_override("default", local_only=True)
    _setup_local_target(monkeypatch, chat_router)

    web_calls = []
    weather_calls = []
    monkeypatch.setattr(chat_router, "should_search_web", lambda _text: True)
    monkeypatch.setattr(chat_router, "search_web", lambda *a, **k: web_calls.append(a) or "RISULTATO")
    monkeypatch.setattr(weather, "get_weather_context", lambda *a, **k: weather_calls.append(a) or "Meteo sole")

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def stream(self, method, url, json=None, headers=None):
            return _FakeSSEResponse(_sse_lines("Risposta locale"))

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    conv = client.post("/api/conversations", headers=auth, json={"title": "Privacy Direct"}).json()
    r = client.post(
        f"/api/conversations/{conv['id']}/chat",
        headers=auth,
        json={"message": "cerca online meteo e notizie di oggi", "web_search": True, "agent_mode": False},
    )
    assert r.status_code == 200, r.text
    assert "Risposta locale" in r.text
    assert web_calls == []
    assert weather_calls == []


def test_chat_direct_senza_local_only_usa_web_e_meteo(client, auth, monkeypatch, isolated_db):
    import routers.chat as chat_router
    import weather

    database.save_settings({"llm_provider": "local", "web_search": "on"})
    _setup_local_target(monkeypatch, chat_router)

    web_calls = []
    weather_calls = []
    monkeypatch.setattr(chat_router, "should_search_web", lambda _text: True)
    monkeypatch.setattr(chat_router, "search_web", lambda *a, **k: web_calls.append(a) or "RISULTATO WEB")
    monkeypatch.setattr(weather, "get_weather_context", lambda *a, **k: weather_calls.append(a) or "Meteo sole")

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def stream(self, method, url, json=None, headers=None):
            return _FakeSSEResponse(_sse_lines("Risposta con web"))

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    conv = client.post("/api/conversations", headers=auth, json={"title": "Privacy Direct Off"}).json()
    r = client.post(
        f"/api/conversations/{conv['id']}/chat",
        headers=auth,
        json={"message": "cerca online meteo e notizie di oggi", "web_search": True, "agent_mode": False},
    )
    assert r.status_code == 200, r.text
    assert "Risposta con web" in r.text
    assert len(web_calls) == 1
    assert len(weather_calls) == 1


def test_slash_research_local_only_ignora_enable_web_e_non_aggancia_mcp(client, auth, monkeypatch, isolated_db):
    import mcp_client
    import routers.chat as chat_router

    database.save_settings({"llm_provider": "local", "web_search": "on"})
    database.upsert_persona_override("default", local_only=True)
    _setup_local_target(monkeypatch, chat_router)

    web_calls = []
    mcp_calls = []
    payloads = []
    monkeypatch.setattr(chat_router, "search_web", lambda *a, **k: web_calls.append(a) or "WEB")
    monkeypatch.setattr(
        mcp_client,
        "get_mcp_tools_for_agent",
        lambda **kwargs: mcp_calls.append(kwargs) or ([], ""),
    )

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def stream(self, method, url, json=None, headers=None):
            payloads.append(json or {})
            return _FakeSSEResponse(_sse_lines("Ricerca bloccata, risposta locale"))

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    conv = client.post("/api/conversations", headers=auth, json={"title": "Privacy Research"}).json()
    r = client.post(
        f"/api/conversations/{conv['id']}/chat",
        headers=auth,
        json={"message": "/research novita AI di oggi", "web_search": True, "reasoning_effort": "low"},
    )
    assert r.status_code == 200, r.text
    assert "Privacy" not in r.text or "Ricerca bloccata" in r.text
    assert web_calls == []
    assert mcp_calls == []
    tool_names = {t["function"]["name"] for t in payloads[0].get("tools", [])}
    assert tool_names.isdisjoint(pc_agent.LOCAL_ONLY_BLOCKED_TOOLS)


def test_chat_cli_bloccato_con_local_only(client, auth, monkeypatch, isolated_db):
    import routers.chat as chat_router

    database.save_settings({"llm_provider": "local"})
    database.upsert_persona_override(
        "default",
        local_only=True,
        runtime_config=json.dumps({"execution_mode": "cli", "cli_preset": "claude"}),
    )
    _setup_local_target(monkeypatch, chat_router)

    subprocess_calls = []
    monkeypatch.setattr(
        chat_router.pc_agent,
        "stream_agent_chat",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("stream_agent_chat non deve partire")),
    )

    def fake_run(*args, **kwargs):
        subprocess_calls.append(args)
        return SimpleNamespace(returncode=0, stdout="CLI OUTPUT", stderr="")

    with patch("subprocess.run", fake_run):
        conv = client.post("/api/conversations", headers=auth, json={"title": "Privacy CLI"}).json()
        r = client.post(
            f"/api/conversations/{conv['id']}/chat",
            headers=auth,
            json={"message": "esegui un comando", "agent_mode": False},
        )
    assert r.status_code == 200, r.text
    assert "Privacy Lock attivo" in r.text
    assert "agenti CLI esterni" in r.text
    assert subprocess_calls == []


def test_chat_cli_senza_local_only_esegue_agente(client, auth, monkeypatch, isolated_db):
    import routers.chat as chat_router

    database.save_settings({"llm_provider": "local"})
    database.upsert_persona_override(
        "default",
        local_only=False,
        runtime_config=json.dumps({"execution_mode": "cli", "cli_preset": "claude"}),
    )
    _setup_local_target(monkeypatch, chat_router)

    subprocess_calls = []

    def fake_run(argv, **kwargs):
        subprocess_calls.append(argv)
        return SimpleNamespace(returncode=0, stdout="CLI OUTPUT OK", stderr="")

    with patch("subprocess.run", fake_run):
        conv = client.post("/api/conversations", headers=auth, json={"title": "CLI Consentito"}).json()
        r = client.post(
            f"/api/conversations/{conv['id']}/chat",
            headers=auth,
            json={"message": "esegui un comando", "agent_mode": False},
        )
    assert r.status_code == 200, r.text
    assert "CLI OUTPUT OK" in r.text
    assert len(subprocess_calls) == 1
    assert subprocess_calls[0][0] == "claude"


def test_chat_loop_bloccato_con_local_only(client, auth, monkeypatch, isolated_db):
    import routers.chat as chat_router
    import supervisor_loop

    database.save_settings({"llm_provider": "local"})
    database.upsert_persona_override("default", local_only=True)
    _setup_local_target(monkeypatch, chat_router)

    loop_calls = []
    monkeypatch.setattr(
        supervisor_loop,
        "run_supervised_loop",
        lambda **kwargs: loop_calls.append(kwargs),
    )

    conv = client.post("/api/conversations", headers=auth, json={"title": "Privacy Loop"}).json()
    r = client.post(
        f"/api/conversations/{conv['id']}/chat",
        headers=auth,
        json={"message": "/loop --openrouter analizza il progetto", "agent_mode": False},
    )
    assert r.status_code == 200, r.text
    assert "Privacy Lock attivo" in r.text
    assert "/loop" in r.text
    assert loop_calls == []


def test_tts_edge_bloccato_con_local_only():
    calls = []
    with patch.object(voice_engine, "_synthesize_edge_tts_wav", side_effect=lambda *a, **k: calls.append(a) or b"EDGE"):
        with pytest.raises(RuntimeError, match="Privacy Lock"):
            voice_engine.synthesize_speech(
                "Ciao", voice="edge:it-IT-ElsaNeural", language="it", local_only=True
            )
    assert calls == []


def test_tts_fallback_edge_bloccato_per_luxtts_qwen3_e_tars():
    edge_calls = []

    def fake_edge(*args, **kwargs):
        edge_calls.append(args)
        return b"EDGE"

    with (
        patch.object(voice_engine, "_synthesize_edge_tts_wav", side_effect=fake_edge),
        patch.object(lux_tts_engine.luxtts_manager, "is_installed", return_value=False),
        patch.object(qwen3_tts_engine.qwen3_tts_manager, "synthesize", side_effect=RuntimeError("motore assente")),
    ):
        for voice in ("luxtts:en-studio", "qwen3:serena", "tars:it"):
            with pytest.raises(RuntimeError, match="Privacy Lock"):
                voice_engine.synthesize_speech("Hello", voice=voice, language="it", local_only=True)
    assert edge_calls == []


def test_tts_locale_piper_funziona_con_local_only():
    with patch.object(voice_engine, "_synthesize_piper_wav", return_value=b"PIWAV") as mock_piper:
        out = voice_engine.synthesize_speech(
            "Ciao", voice="piper:it_IT-riccardo-x_low", language="it", local_only=True
        )
    assert out == b"PIWAV"
    mock_piper.assert_called_once()


def test_tts_edge_senza_local_only_resta_disponibile():
    with patch.object(voice_engine, "_synthesize_edge_tts_wav", return_value=b"EDGE_OK") as mock_edge:
        out = voice_engine.synthesize_speech(
            "Ciao", voice="edge:it-IT-ElsaNeural", language="it", local_only=False
        )
    assert out == b"EDGE_OK"
    mock_edge.assert_called_once()


def test_api_voice_tts_local_only_non_usa_edge(client, auth, isolated_db):
    edge_calls = []
    with patch.object(voice_engine, "_synthesize_edge_tts_wav", side_effect=lambda *a, **k: edge_calls.append(a) or b"EDGE"):
        r = client.post(
            "/api/voice/tts",
            headers=auth,
            json={"text": "Ciao", "voice": "edge:it-IT-ElsaNeural", "language": "it", "local_only": True},
        )
    assert r.status_code == 500
    assert "Privacy Lock" in r.text
    assert edge_calls == []


def test_api_voice_tts_senza_local_only_usa_edge(client, auth, isolated_db):
    with patch.object(voice_engine, "_synthesize_edge_tts_wav", return_value=b"RIFF\x24\x00\x00\x00WAVEfmt ") as mock_edge:
        r = client.post(
            "/api/voice/tts",
            headers=auth,
            json={"text": "Ciao", "voice": "edge:it-IT-ElsaNeural", "language": "it", "local_only": False},
        )
    assert r.status_code == 200, r.text
    assert mock_edge.call_count == 1


@pytest.mark.parametrize("local_only", [True, False])
def test_agent_runner_chat_propaga_local_only(monkeypatch, isolated_db, local_only):
    database.save_settings({"web_search": "on"})
    agent = database.create_custom_agent(
        f"Agente-{local_only}", "test", [], "manual", "08:00", 0, "standard", local_only=local_only
    )
    target = {
        "provider": "local",
        "v1_url": "http://127.0.0.1:8080/v1",
        "model_id": "Qwen4-test",
        "headers": {},
        "configured": True,
    }
    monkeypatch.setattr(
        agent_runner,
        "_resolve_custom_agent_target",
        lambda agent, settings: {"blocked": False, "target": target},
    )
    captured = {}

    async def fake_stream(**kwargs):
        captured.update(kwargs)
        yield {"type": "content", "text": "ok"}
        yield {"type": "agent_done", "full_text": "ok"}

    monkeypatch.setattr(agent_runner.pc_agent, "stream_agent_chat", fake_stream)
    res = asyncio.run(agent_runner.chat_with_agent(agent["id"], "ciao"))
    assert res["ok"] is True
    assert captured["local_only"] is local_only
    assert captured["allow_web_search"] is (not local_only)
    assert captured["allow_mcp"] is False


@pytest.mark.parametrize("local_only", [True, False])
def test_agent_runner_run_propaga_local_only(monkeypatch, isolated_db, local_only):
    database.save_settings({"web_search": "on"})
    agent = database.create_custom_agent(
        f"Runner-{local_only}", "test", ["controlla"], "manual", "08:00", 0, "full", local_only=local_only
    )
    target = {
        "provider": "local",
        "v1_url": "http://127.0.0.1:8080/v1",
        "model_id": "Qwen4-test",
        "headers": {},
        "configured": True,
    }
    monkeypatch.setattr(
        agent_runner,
        "_resolve_custom_agent_target",
        lambda agent, settings: {"blocked": False, "target": target},
    )
    captured = {}

    async def fake_stream(**kwargs):
        captured.update(kwargs)
        yield {"type": "agent_done", "full_text": "report ok"}

    monkeypatch.setattr(agent_runner.pc_agent, "stream_agent_chat", fake_stream)
    res = asyncio.run(agent_runner.run_custom_agent(agent["id"], trigger="manual"))
    assert res["ok"] is True
    assert captured["local_only"] is local_only
    assert captured["allow_web_search"] is (not local_only)
    assert captured["allow_mcp"] is (not local_only)


def test_supervisor_loop_local_only_forza_inbox_e_worker_locale(monkeypatch, tmp_path):
    import supervisor_loop

    settings = {"web_search": "on", "loop_supervisor_mode": "openrouter"}
    worker_target = {
        "provider": "local",
        "v1_url": "http://127.0.0.1:8080/v1",
        "model_id": "Qwen4-test",
        "headers": {},
        "configured": True,
        "is_local_llama": True,
        "label": "Qwen locale",
    }
    worker_prefs = []
    monkeypatch.setattr(
        supervisor_loop,
        "resolve_worker_target",
        lambda settings, lm, worker_pref=None: worker_prefs.append(worker_pref) or worker_target,
    )
    monkeypatch.setattr(
        supervisor_loop,
        "resolve_supervisor_target",
        lambda settings: {
            "configured": True,
            "v1_url": "https://openrouter.ai/api/v1",
            "model_id": "external",
            "headers": {},
            "label": "OpenRouter",
        },
    )
    monkeypatch.setattr(
        supervisor_loop,
        "_call_supervisor_llm",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("supervisore API esterno chiamato")),
    )
    monkeypatch.setattr(supervisor_loop, "RUNTIME_ROOT", tmp_path / "runtime")
    monkeypatch.setattr(supervisor_loop, "SHARED_INBOX_DIR", tmp_path / "shared_inbox")

    captured = {}

    async def fake_stream(**kwargs):
        captured.update(kwargs)
        yield {"type": "content", "text": "fatto"}
        yield {"type": "agent_done", "full_text": "fatto", "tool_events": [], "telemetry": {}}

    monkeypatch.setattr(pc_agent, "stream_agent_chat", fake_stream)

    async def _collect():
        events = []
        async for ev in supervisor_loop.run_supervised_loop(
            goal="verifica",
            settings=settings,
            supervisor_mode="openrouter",
            worker_pref="auto",
            allow_web_search=True,
            max_rounds=1,
            inbox_wait_timeout_s=0,
            run_id="privacy_test_loop",
            custom_inbox_dir=tmp_path / "inbox",
            local_only=True,
        ):
            events.append(ev)
        return events

    events = asyncio.run(_collect())
    text = "\n".join(str(e.get("text") or e.get("full_text") or "") for e in events)
    assert "INBOX" in text
    assert worker_prefs == ["local"]
    assert captured["local_only"] is True
    assert captured["allow_web_search"] is False


def test_v1_chat_completions_local_only_blocks_external_provider_without_network(client, auth, monkeypatch, isolated_db):
    import routers.openai_gateway as gw

    database.save_settings({
        "llm_provider": "api",
        "api_base_url": "https://openrouter.ai/api/v1",
        "api_key": "sk-or-fake-test",
        "api_model": "openai/gpt-4o-mini",
    })
    monkeypatch.setattr(gw.llama_manager, "check_health", lambda: False)
    monkeypatch.setattr(gw.llm_providers, "detect_strata_instances", lambda: [])

    http_calls = []

    class ForbidAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, **kwargs):
            http_calls.append(("POST", url))
            raise AssertionError(f"External HTTP call must be blocked: {url}")

        def stream(self, method, url, **kwargs):
            http_calls.append((method, url))
            raise AssertionError(f"External HTTP stream must be blocked: {url}")

    monkeypatch.setattr(httpx, "AsyncClient", ForbidAsyncClient)

    r = client.post(
        "/v1/chat/completions",
        headers={**auth, "X-Omniko-Local-Only": "1"},
        json={"messages": [{"role": "user", "content": "ciao"}]},
    )
    assert r.status_code == 403, r.text
    err = r.json()["error"]
    assert err["type"] == "privacy_error"
    assert err["code"] == "local_only_blocked"
    assert http_calls == []


def test_v1_chat_completions_local_only_enforced_from_global_setting(client, auth, monkeypatch, isolated_db):
    import routers.openai_gateway as gw

    database.save_settings({
        "llm_provider": "api",
        "api_base_url": "https://openrouter.ai/api/v1",
        "api_key": "sk-or-fake-test",
        "api_model": "openai/gpt-4o-mini",
        "local_only": "true",
    })
    monkeypatch.setattr(gw.llama_manager, "check_health", lambda: False)
    monkeypatch.setattr(gw.llm_providers, "detect_strata_instances", lambda: [])

    r = client.post(
        "/v1/chat/completions",
        headers=auth,
        json={"messages": [{"role": "user", "content": "ciao"}]},
    )
    assert r.status_code == 403, r.text
    assert r.json()["error"]["code"] == "local_only_blocked"


def test_api_voice_tts_enforces_server_side_local_only_even_when_client_omits_flag(client, auth, isolated_db):
    database.save_settings({"local_only": "true"})
    edge_calls = []
    with patch.object(voice_engine, "_synthesize_edge_tts_wav", side_effect=lambda *a, **k: edge_calls.append(a) or b"EDGE"):
        r = client.post(
            "/api/voice/tts",
            headers=auth,
            json={"text": "Ciao", "voice": "edge:it-IT-ElsaNeural", "language": "it", "local_only": False},
        )
    assert r.status_code == 500
    assert "Privacy Lock" in r.text
    assert edge_calls == []


def test_memory_extraction_local_only_blocks_external_url(monkeypatch):
    import memory_manager

    http_calls = []

    class ForbidAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, **kwargs):
            http_calls.append(url)
            raise AssertionError(f"External memory extraction call must be blocked: {url}")

    monkeypatch.setattr(httpx, "AsyncClient", ForbidAsyncClient)
    asyncio.run(
        memory_manager.extract_and_store_memories_async(
            conv_id="conv-privacy-1",
            conv_title="Privacy Test",
            project_id=None,
            project_name=None,
            user_message="Il mio nome e' Matteo e vivo a Milano.",
            assistant_message="Perfetto Matteo, me lo ricordero'.",
            server_url="https://openrouter.ai/api/v1",
            model_id="openai/gpt-4o-mini",
            headers={"Authorization": "Bearer sk-fake"},
            local_only=True,
        )
    )
    assert http_calls == []
