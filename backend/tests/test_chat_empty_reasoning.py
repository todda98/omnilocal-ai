"""Regression tests for reasoning-only empty content recovery & loading status."""
import asyncio
import json

import httpx
import pytest

import database


@pytest.fixture(autouse=True)
def _isolated_chat_db(tmp_path, monkeypatch):
    db_file = tmp_path / "chat_empty_reasoning.db"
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


def _make_sse_lines(*deltas, reasoning_deltas=()):
    lines = []
    for r in reasoning_deltas:
        lines.append("data: " + json.dumps({"choices": [{"delta": {"reasoning_content": r}}]}))
    for c in deltas:
        lines.append("data: " + json.dumps({"choices": [{"delta": {"content": c}}]}))
    lines.append("data: " + json.dumps({"timings": {"predicted_n": 12, "prompt_n": 20, "predicted_per_second": 100.0}}))
    lines.append("data: [DONE]")
    return lines


def test_stream_agent_chat_recovers_when_reasoning_only_empty_content(monkeypatch):
    import pc_agent

    seen_payloads = []

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def stream(self, method, url, json=None, headers=None):
            seen_payloads.append(json or {})
            if len(seen_payloads) == 1:
                return _FakeSSEResponse(
                    _make_sse_lines(reasoning_deltas=["Ho analizzato i dati dei mercati oggi."])
                )
            return _FakeSSEResponse(
                _make_sse_lines("Ecco il riassunto dei mercati di oggi.")
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    async def _collect():
        events = []
        async for ev in pc_agent.stream_agent_chat(
            server_url="http://127.0.0.1:8080/v1",
            model_id="LFM2.5-24B",
            messages=[
                {"role": "system", "content": "Sei utile."},
                {"role": "user", "content": "Riassunto mercati oggi"},
            ],
            temperature=0.5,
            max_tokens=1024,
            reasoning_effort="low",
            web_focus=True,
        ):
            events.append(ev)
        return events

    events = asyncio.run(_collect())
    assert len(seen_payloads) == 2
    assert "tools" in seen_payloads[0]
    assert "tools" not in seen_payloads[1]
    done = [e for e in events if e.get("type") == "agent_done"][-1]
    assert "Ecco il riassunto dei mercati di oggi." in done["full_text"]
    assert "Ho analizzato i dati dei mercati oggi." in done["full_reasoning"]


def test_chat_direct_stream_recovers_empty_content_after_reasoning(client, auth, monkeypatch):
    import routers.chat as chat_router
    from llama_manager import llama_manager

    monkeypatch.setattr(llama_manager, "check_health", lambda: True)
    monkeypatch.setattr(chat_router, "ensure_llama_server", lambda: True)
    monkeypatch.setattr(
        chat_router.llm_providers,
        "resolve_active_llm_target",
        lambda settings, lm, requested_model=None: {
            "provider": "local",
            "model_id": "LFM2.5-24B",
            "v1_url": "http://127.0.0.1:8080/v1",
            "headers": {"Content-Type": "application/json"},
            "is_local_llama": True,
            "configured": True,
            "supports_vision": False,
        },
    )

    calls = []

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def stream(self, method, url, json=None, headers=None):
            calls.append(json or {})
            if len(calls) == 1:
                return _FakeSSEResponse(
                    _make_sse_lines(reasoning_deltas=["Ragionamento interno completo."])
                )
            return _FakeSSEResponse(
                _make_sse_lines("Risposta recuperata dal ragionamento.")
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    r = client.post("/api/conversations", json={"title": "pytest-empty-reasoning"}, headers=auth)
    assert r.status_code == 200
    conv_id = r.json()["id"]
    try:
        resp = client.post(
            f"/api/conversations/{conv_id}/chat",
            json={
                "message": "ciao test",
                "agent_mode": False,
                "web_search": False,
                "reasoning_effort": "low",
            },
            headers=auth,
        )
        assert resp.status_code == 200
        assert len(calls) == 2
        assert "Risposta recuperata dal ragionamento." in resp.text

        detail = client.get(f"/api/conversations/{conv_id}", headers=auth).json()
        assistant_msgs = [m for m in detail["messages"] if m.get("role") == "assistant"]
        assert assistant_msgs
        assert assistant_msgs[-1]["content"] == "Risposta recuperata dal ragionamento."
        assert "Ragionamento interno completo." in assistant_msgs[-1]["reasoning_content"]
    finally:
        client.delete(f"/api/conversations/{conv_id}", headers=auth)


def test_status_exposes_engine_loading_and_message_during_load(client, monkeypatch):
    from llama_manager import llama_manager
    import routers.system as sys_router

    class _DownAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url, **kwargs):
            raise httpx.ConnectError("mock offline during load")

    monkeypatch.setattr(sys_router.httpx, "AsyncClient", _DownAsyncClient)
    monkeypatch.setattr(
        sys_router.llm_providers,
        "resolve_active_llm_target",
        lambda cfg, lm: {
            "provider": "llama_local",
            "label": "Motore Locale (llama.cpp)",
            "is_local_llama": True,
            "v1_url": f"{lm.server_url}/v1",
            "headers": {},
            "model_id": "",
            "configured": True,
        },
    )
    monkeypatch.setattr(llama_manager, "check_health", lambda: False)
    monkeypatch.setattr(llama_manager, "status", "loading")
    monkeypatch.setattr(llama_manager, "status_message", "Caricamento LFM2.5 in VRAM (45s)...")

    r = client.get("/api/status")
    assert r.status_code == 200
    data = r.json()
    assert data["engine_loading"] is True
    assert data["engine_online"] is False
    assert "LFM2.5" in data["active_model"]


def test_admits_no_answer_does_not_search_literal_web_challenge(client, auth, monkeypatch):
    import routers.chat as chat_router
    from llama_manager import llama_manager

    monkeypatch.setattr(llama_manager, "check_health", lambda: True)
    monkeypatch.setattr(chat_router, "ensure_llama_server", lambda: True)
    monkeypatch.setattr(
        chat_router.llm_providers,
        "resolve_active_llm_target",
        lambda settings, lm, requested_model=None: {
            "provider": "local",
            "model_id": "LFM2.5-24B",
            "v1_url": "http://127.0.0.1:8080/v1",
            "headers": {"Content-Type": "application/json"},
            "is_local_llama": True,
            "configured": True,
            "supports_vision": False,
        },
    )

    searched_queries = []
    monkeypatch.setattr(
        chat_router,
        "search_web",
        lambda q, max_results=6: searched_queries.append(q) or "",
    )

    calls = []

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def stream(self, method, url, json=None, headers=None):
            calls.append(json or {})
            if len(calls) == 1:
                return _FakeSSEResponse(_make_sse_lines("No, non ho accesso a internet."))
            return _FakeSSEResponse(_make_sse_lines("Sì, il web live è attivo: dimmi cosa cercare."))

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    r = client.post("/api/conversations", json={"title": "pytest-web-challenge"}, headers=auth)
    assert r.status_code == 200
    conv_id = r.json()["id"]
    try:
        resp = client.post(
            f"/api/conversations/{conv_id}/chat",
            json={
                "message": "si che hai accesso ad internet",
                "agent_mode": False,
                "web_search": True,
                "reasoning_effort": "low",
            },
            headers=auth,
        )
        assert resp.status_code == 200
        assert searched_queries == []
        done_lines = [l[6:] for l in resp.text.splitlines() if l.startswith("data: ") and '"type": "done"' in l]
        assert done_lines
        done_ev = json.loads(done_lines[-1])
        assert "Sì, il web live è attivo" in done_ev["content"]
        system_msg = calls[0]["messages"][0]["content"]
        assert "ACCESSO INTERNET" in system_msg
    finally:
        client.delete(f"/api/conversations/{conv_id}", headers=auth)
