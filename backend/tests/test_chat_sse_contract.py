"""Contract regression tests per SSE chat router e helper estratti (OL-18)."""

import json
import httpx
import pytest

import database


@pytest.fixture(autouse=True)
def _isolated_sse_db(tmp_path, monkeypatch):
    db_file = tmp_path / "chat_sse_contract.db"
    monkeypatch.setattr(database, "DB_PATH", db_file)
    database.init_db()
    return db_file


class _FakeSSEResponse:
    def __init__(self, lines, status_code=200, error_body=b""):
        self.status_code = status_code
        self._lines = lines
        self._error_body = error_body

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def aread(self):
        return self._error_body

    async def aiter_lines(self):
        for line in self._lines:
            yield line


def _parse_sse_events(raw_text: str):
    events = []
    for line in raw_text.splitlines():
        if line.startswith("data: "):
            events.append(json.loads(line[6:]))
    return events


def _sse_lines(*deltas, reasoning_deltas=()):
    lines = []
    for r in reasoning_deltas:
        lines.append("data: " + json.dumps({"choices": [{"delta": {"reasoning_content": r}}]}))
    for c in deltas:
        lines.append("data: " + json.dumps({"choices": [{"delta": {"content": c}}]}))
    lines.append("data: " + json.dumps({"timings": {"predicted_n": 18, "prompt_n": 24, "predicted_per_second": 95.0}}))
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


def test_sse_contract_normal_chat_persists_one_turn_and_ttft(client, auth, monkeypatch):
    import routers.chat as chat_router

    _setup_local_target(monkeypatch, chat_router)

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def stream(self, method, url, json=None, headers=None):
            return _FakeSSEResponse(_sse_lines("Ciao ", "mondo!", reasoning_deltas=["Penso breve."]))

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    conv_res = client.post("/api/conversations", json={"title": "Contract Test", "model": "Qwen4-test"}, headers=auth)
    assert conv_res.status_code == 200
    cid = conv_res.json()["id"]

    try:
        res = client.post(
            f"/api/conversations/{cid}/chat",
            json={"message": "Saluta", "web_search": False, "agent_mode": False, "reasoning_effort": "low"},
            headers=auth,
        )
        assert res.status_code == 200
        events = _parse_sse_events(res.text)
        types = [e["type"] for e in events]
        assert "reasoning" in types
        assert "content" in types
        assert types[-1] == "done"

        done = events[-1]
        assert done["content"] == "Ciao mondo!"
        assert done["telemetry"]["ttft_s"] is not None
        assert done["telemetry"]["tokens_per_sec"] == 95.0

        msgs = client.get(f"/api/conversations/{cid}", headers=auth).json()["messages"]
        assert len(msgs) == 2
        assert [m["role"] for m in msgs] == ["user", "assistant"]
    finally:
        client.delete(f"/api/conversations/{cid}", headers=auth)


def test_sse_contract_reasoning_off_overrides_global_setting(client, auth, monkeypatch):
    import routers.chat as chat_router

    _setup_local_target(monkeypatch, chat_router)
    seen = []

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def stream(self, method, url, json=None, headers=None):
            seen.append(json or {})
            return _FakeSSEResponse(_sse_lines("Risposta secca.", reasoning_deltas=["Non deve uscire"]))

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    conv_res = client.post("/api/conversations", json={"title": "Reasoning Off", "model": "Qwen4-test"}, headers=auth)
    cid = conv_res.json()["id"]
    try:
        res = client.post(
            f"/api/conversations/{cid}/chat",
            json={"message": "Dimmi ok", "web_search": False, "agent_mode": False, "reasoning_effort": "off"},
            headers=auth,
        )
        assert res.status_code == 200
        events = _parse_sse_events(res.text)
        assert not any(e["type"] == "reasoning" for e in events)
        assert events[-1]["reasoning"] is None
        assert seen[0]["reasoning_effort"] == "none"
    finally:
        client.delete(f"/api/conversations/{cid}", headers=auth)


def test_sse_contract_web_retry_and_midstream_http_error(client, auth, monkeypatch):
    import routers.chat as chat_router

    _setup_local_target(monkeypatch, chat_router)
    monkeypatch.setattr(chat_router, "should_search_web", lambda msg: False)
    monkeypatch.setattr(chat_router, "search_web", lambda q, n=6: "- Risultato verificato OmniLocal")

    calls = {"n": 0}

    class FakeRetryClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def stream(self, method, url, json=None, headers=None):
            calls["n"] += 1
            if calls["n"] == 1:
                return _FakeSSEResponse(_sse_lines("Non ho accesso a informazioni in tempo reale."))
            return _FakeSSEResponse(_sse_lines("Ecco i dati aggiornati verificati."))

    monkeypatch.setattr(httpx, "AsyncClient", FakeRetryClient)

    conv_res = client.post("/api/conversations", json={"title": "Web Retry", "model": "Qwen4-test"}, headers=auth)
    cid = conv_res.json()["id"]
    try:
        res = client.post(
            f"/api/conversations/{cid}/chat",
            json={"message": "Ultime notizie Tech oggi?", "web_search": True, "agent_mode": False},
            headers=auth,
        )
        assert res.status_code == 200
        events = _parse_sse_events(res.text)
        assert events[-1]["type"] == "done"
        assert "Ecco i dati aggiornati verificati." in events[-1]["content"]
    finally:
        client.delete(f"/api/conversations/{cid}", headers=auth)

    # Verifica errore upstream 502
    class FakeErrorClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def stream(self, method, url, json=None, headers=None):
            return _FakeSSEResponse([], status_code=502, error_body=b"Bad Gateway")

    monkeypatch.setattr(httpx, "AsyncClient", FakeErrorClient)
    conv_err = client.post("/api/conversations", json={"title": "Err Test", "model": "Qwen4-test"}, headers=auth)
    cid_err = conv_err.json()["id"]
    try:
        res_err = client.post(
            f"/api/conversations/{cid_err}/chat",
            json={"message": "Test errore", "web_search": False, "agent_mode": False},
            headers=auth,
        )
        assert res_err.status_code == 200
        ev_err = _parse_sse_events(res_err.text)
        assert any(e["type"] == "error" and "502" in e.get("error", "") for e in ev_err)
    finally:
        client.delete(f"/api/conversations/{cid_err}", headers=auth)


def test_sse_contract_tool_approval_flow(client, auth, monkeypatch):
    import routers.chat as chat_router

    _setup_local_target(monkeypatch, chat_router)
    monkeypatch.setattr(chat_router.pc_agent, "classify_intent", lambda *a, **kw: "pc_agent")

    async def fake_stream_agent_chat(**kwargs):
        yield {"type": "plan_steps", "steps": [{"id": "s1", "title": "Verifica", "status": "running"}]}
        yield {"type": "tool_call", "id": "t1", "step": 1, "name": "run_command", "arguments": {"command": "echo hi"}}
        yield {"type": "tool_approval_required", "call_id": "ap1", "tool": "run_command", "arguments": {"command": "echo hi"}}
        yield {"type": "tool_result", "id": "t1", "name": "run_command", "result": "hi", "duration_ms": 5, "ok": True}
        yield {"type": "content", "text": "Comando completato."}
        yield {
            "type": "agent_done",
            "tool_events": [{"id": "t1", "name": "run_command", "ok": True}],
            "telemetry": {"duration_s": 0.3, "completion_tokens": 5, "tokens_per_sec": 30.0},
        }

    monkeypatch.setattr(chat_router.pc_agent, "stream_agent_chat", fake_stream_agent_chat)

    conv_res = client.post("/api/conversations", json={"title": "Approval Flow", "model": "Qwen4-test"}, headers=auth)
    cid = conv_res.json()["id"]
    try:
        res = client.post(
            f"/api/conversations/{cid}/chat",
            json={"message": "Esegui echo hi", "agent_mode": True, "web_search": False},
            headers=auth,
        )
        assert res.status_code == 200
        events = _parse_sse_events(res.text)
        types = [e["type"] for e in events]
        assert "plan_steps" in types
        assert "tool_call" in types
        assert "tool_approval_required" in types
        assert "tool_result" in types
        assert types[-1] == "done"
        assert events[-1]["content"] == "Comando completato."
    finally:
        client.delete(f"/api/conversations/{cid}", headers=auth)


def test_sse_contract_auto_continues_response_truncated_by_token_limit(client, auth, monkeypatch):
    import routers.chat as chat_router

    _setup_local_target(monkeypatch, chat_router)

    truncated_lines = [
        "data: " + json.dumps({"choices": [{"delta": {"content": "Prima parte della risposta "}, "finish_reason": None}]}),
        "data: " + json.dumps({"choices": [{"delta": {"content": "interrotta a metà"}, "finish_reason": "length"}]}),
        "data: " + json.dumps({"timings": {"predicted_n": 40, "prompt_n": 20, "predicted_per_second": 90.0}}),
        "data: [DONE]",
    ]
    continuation_lines = [
        "data: " + json.dumps({"choices": [{"delta": {"content": " e completata."}, "finish_reason": "stop"}]}),
        "data: " + json.dumps({"timings": {"predicted_n": 5, "prompt_n": 20, "predicted_per_second": 80.0}}),
        "data: [DONE]",
    ]
    calls = {"n": 0}

    class FakeContinuationClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def stream(self, method, url, json=None, headers=None):
            calls["n"] += 1
            if calls["n"] == 1:
                return _FakeSSEResponse(truncated_lines)
            return _FakeSSEResponse(continuation_lines)

    monkeypatch.setattr(httpx, "AsyncClient", FakeContinuationClient)

    conv_res = client.post("/api/conversations", json={"title": "Auto Continuation", "model": "Qwen4-test"}, headers=auth)
    cid = conv_res.json()["id"]
    try:
        res = client.post(
            f"/api/conversations/{cid}/chat",
            json={"message": "Spiega nel dettaglio", "web_search": False, "agent_mode": False, "reasoning_effort": "low"},
            headers=auth,
        )
        assert res.status_code == 200
        events = _parse_sse_events(res.text)
        assert calls["n"] == 2
        done = events[-1]
        assert done["type"] == "done"
        assert done["content"] == "Prima parte della risposta interrotta a metà e completata."
        assert any(e["type"] == "status" and "continuo" in e.get("message", "").lower() for e in events)
    finally:
        client.delete(f"/api/conversations/{cid}", headers=auth)
