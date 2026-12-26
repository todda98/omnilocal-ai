"""Test Fase 6: agenti personalizzati — scheduler, DB CRUD, API, runner."""

import pytest
pytest.importorskip("agent_scheduler", reason="OmniLocal Pro module required")

from datetime import datetime, timedelta

import pytest


# --- 6.1 Logica scheduler (pure) ---------------------------------------------

def test_parse_hhmm_valid():
    import agent_scheduler

    assert agent_scheduler.parse_hhmm("08:30") == timedelta(hours=8, minutes=30)


def test_parse_hhmm_invalid():
    import agent_scheduler

    assert agent_scheduler.parse_hhmm("25:00") is None
    assert agent_scheduler.parse_hhmm("abc") is None
    assert agent_scheduler.parse_hhmm("") is None


def test_compute_next_run_daily_before_time():
    import agent_scheduler

    agent = {"schedule": "daily", "schedule_time": "08:00", "enabled": 1}
    now = datetime(2026, 1, 5, 7, 0)  # lunedì 07:00
    nxt = agent_scheduler.compute_next_run(agent, now)
    assert nxt == datetime(2026, 1, 5, 8, 0)


def test_compute_next_run_daily_after_time():
    import agent_scheduler

    agent = {"schedule": "daily", "schedule_time": "08:00", "enabled": 1}
    now = datetime(2026, 1, 5, 9, 30)
    nxt = agent_scheduler.compute_next_run(agent, now)
    assert nxt == datetime(2026, 1, 6, 8, 0)


def test_compute_next_run_weekly():
    import agent_scheduler

    # schedule_day 4 = venerdì; ora: lunedì 2026-01-05 07:00
    agent = {"schedule": "weekly", "schedule_time": "18:00", "schedule_day": 4, "enabled": 1}
    now = datetime(2026, 1, 5, 7, 0)
    nxt = agent_scheduler.compute_next_run(agent, now)
    assert nxt == datetime(2026, 1, 9, 18, 0)  # venerdì stesso giorno


def test_compute_next_run_off_or_disabled():
    import agent_scheduler

    assert agent_scheduler.compute_next_run({"schedule": "off", "enabled": 1}, datetime.now()) is None
    assert agent_scheduler.compute_next_run({"schedule": "daily", "enabled": 0}, datetime.now()) is None


def test_is_due_daily_not_run_yet():
    import agent_scheduler

    agent = {"schedule": "daily", "schedule_time": "08:00", "enabled": 1, "last_run_at": None}
    now = datetime(2026, 1, 5, 8, 30)
    assert agent_scheduler.is_due(agent, now) is True


def test_is_due_daily_already_run_today():
    import agent_scheduler

    agent = {
        "schedule": "daily",
        "schedule_time": "08:00",
        "enabled": 1,
        "last_run_at": "2026-01-05T08:05:00",
    }
    now = datetime(2026, 1, 5, 20, 0)
    assert agent_scheduler.is_due(agent, now) is False


def test_is_due_daily_before_time():
    import agent_scheduler

    agent = {"schedule": "daily", "schedule_time": "08:00", "enabled": 1, "last_run_at": None}
    now = datetime(2026, 1, 5, 7, 59)
    assert agent_scheduler.is_due(agent, now) is False


def test_is_due_weekly_right_day():
    import agent_scheduler

    agent = {
        "schedule": "weekly",
        "schedule_time": "09:00",
        "schedule_day": 4,  # venerdì
        "enabled": 1,
        "last_run_at": "2026-01-02T09:00:00",  # venerdì precedente
    }
    now = datetime(2026, 1, 9, 9, 30)  # venerdì
    assert agent_scheduler.is_due(agent, now) is True


def test_is_due_weekly_wrong_day():
    import agent_scheduler

    agent = {"schedule": "weekly", "schedule_time": "09:00", "schedule_day": 4, "enabled": 1}
    now = datetime(2026, 1, 6, 9, 30)  # martedì
    assert agent_scheduler.is_due(agent, now) is False


def test_due_agents_filters():
    import agent_scheduler

    now = datetime(2026, 1, 5, 8, 30)
    agents = [
        {"id": "a", "schedule": "daily", "schedule_time": "08:00", "enabled": 1, "last_run_at": None},
        {"id": "b", "schedule": "off", "enabled": 1},
        {"id": "c", "schedule": "daily", "schedule_time": "08:00", "enabled": 0, "last_run_at": None},
    ]
    due = agent_scheduler.due_agents(agents, now)
    assert [a["id"] for a in due] == ["a"]


# --- 6.2 DB: CRUD agenti + run ------------------------------------------------

@pytest.fixture()
def tmp_db(tmp_path, monkeypatch):
    import database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "agents_test.db")
    database.init_db()
    return database


def test_agent_crud(tmp_db):
    a = tmp_db.create_custom_agent("News", "Raccogli notizie", ["cerca notizie AI"], "daily", "08:00", 1, "standard")
    assert a["name"] == "News"
    assert a["tasks"] == ["cerca notizie AI"]
    assert a["enabled"] == 1
    lst = tmp_db.list_custom_agents()
    assert len(lst) == 1
    got = tmp_db.get_custom_agent(a["id"])
    assert got["purpose"] == "Raccogli notizie"
    ok = tmp_db.update_custom_agent(a["id"], {"enabled": False, "schedule_time": "09:15"})
    assert ok
    got = tmp_db.get_custom_agent(a["id"])
    assert got["enabled"] == 0
    assert got["schedule_time"] == "09:15"
    assert tmp_db.delete_custom_agent(a["id"]) is True
    assert tmp_db.list_custom_agents() == []


def test_agent_update_rejects_unknown_fields(tmp_db):
    a = tmp_db.create_custom_agent("X", "", [], "off", "08:00", 1, "standard")
    assert tmp_db.update_custom_agent(a["id"], {"evil": 1}) is False


def test_agent_runs_lifecycle_and_cascade(tmp_db):
    a = tmp_db.create_custom_agent("X", "", [], "off", "08:00", 1, "standard")
    run_id = tmp_db.start_agent_run(a["id"], "manual")
    runs = tmp_db.list_agent_runs(agent_id=a["id"])
    assert len(runs) == 1
    assert runs[0]["status"] == "running"
    tmp_db.finish_agent_run(run_id, "ok", "fatto")
    runs = tmp_db.list_agent_runs(agent_id=a["id"])
    assert runs[0]["status"] == "ok"
    assert runs[0]["output"] == "fatto"
    assert runs[0]["finished_at"]
    # cascade: cancellando l'agente spariscono i run
    tmp_db.delete_custom_agent(a["id"])
    assert tmp_db.list_agent_runs() == []


# --- 6.3 Runner: validazioni e sicurezza ---------------------------------------

def test_run_unknown_agent(tmp_db):
    import asyncio

    import agent_runner

    res = asyncio.run(agent_runner.run_custom_agent("non-esiste", trigger="manual"))
    assert res["ok"] is False
    assert "non trovato" in res["error"]


def test_safe_allowlist_has_no_destructive_tools():
    import agent_runner

    destructive = {"write_file", "edit_file", "delete_path", "run_command", "delegate_subagent"}
    assert not (destructive & set(agent_runner.SAFE_TOOL_ALLOWLIST))


def test_build_system_prompt_contains_name_and_purpose(tmp_db):
    import agent_runner

    agent = {"name": "Assistente News", "purpose": "riassumere il tech"}
    prompt = agent_runner.build_agent_system_prompt(agent, allow_web_search=True, access_level="standard")
    assert "Assistente News" in prompt
    assert "riassumere il tech" in prompt


def test_tasks_to_message_numbered():
    import agent_runner

    agent = {"tasks": ["primo", "secondo"]}
    msg = agent_runner._tasks_to_message(agent)
    assert "1. primo" in msg
    assert "2. secondo" in msg


def test_tasks_to_message_falls_back_to_purpose():
    import agent_runner

    agent = {"tasks": [], "purpose": "riassumere le notizie AI"}
    msg = agent_runner._tasks_to_message(agent)
    assert "riassumere le notizie AI" in msg


# --- 6.4 API: validazione e CRUD ------------------------------------------------

def test_api_create_agent_invalid_schedule(client, auth):
    r = client.post("/api/agents", json={"name": "X", "schedule": "monthly"}, headers=auth)
    assert r.status_code == 400


def test_api_create_agent_invalid_time(client, auth):
    r = client.post("/api/agents", json={"name": "X", "schedule": "daily", "schedule_time": "99:99"}, headers=auth)
    assert r.status_code == 400


def test_api_create_agent_invalid_access(client, auth):
    r = client.post("/api/agents", json={"name": "X", "access_level": "root"}, headers=auth)
    assert r.status_code == 400


def test_api_crud_cycle(client, auth):
    r = client.post(
        "/api/agents",
        json={"name": "API Test", "purpose": "p", "tasks": ["t1"], "schedule": "weekly", "schedule_day": 2},
        headers=auth,
    )
    assert r.status_code == 200
    agent_id = r.json()["id"]
    try:
        r = client.get("/api/agents", headers=auth)
        assert any(a["id"] == agent_id for a in r.json())
        r = client.put(f"/api/agents/{agent_id}", json={"enabled": False}, headers=auth)
        assert r.status_code == 200
        assert r.json()["enabled"] == 0
        r = client.get(f"/api/agents/runs?agent_id={agent_id}", headers=auth)
        assert r.status_code == 200
        r = client.delete(f"/api/agents/{agent_id}", headers=auth)
        assert r.status_code == 200
    finally:
        client.delete(f"/api/agents/{agent_id}", headers=auth)


def test_api_get_missing_agent_404(client, auth):
    r = client.get("/api/agents/inesistente", headers=auth)
    assert r.status_code == 404


def test_api_run_missing_agent_404(client, auth):
    r = client.post("/api/agents/inesistente/run", headers=auth)
    assert r.status_code == 404


# --- 6.5 Chat personale dell'agente --------------------------------------------

def test_agent_messages_lifecycle_and_cascade(tmp_db):
    a = tmp_db.create_custom_agent("Chat", "scopo", [], "off", "08:00", 1, "standard")
    tmp_db.add_agent_message(a["id"], "user", "ciao")
    tmp_db.add_agent_message(a["id"], "assistant", "ciaoo, come posso aiutarti?")
    msgs = tmp_db.list_agent_messages(a["id"])
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user"
    assert msgs[1]["role"] == "assistant"
    tmp_db.clear_agent_messages(a["id"])
    assert tmp_db.list_agent_messages(a["id"]) == []
    # cascade: cancellando l'agente sparisce anche la chat
    tmp_db.add_agent_message(a["id"], "user", "ciao")
    tmp_db.delete_custom_agent(a["id"])
    assert tmp_db.list_agent_messages(a["id"]) == []


def test_chat_unknown_agent(tmp_db):
    import asyncio

    import agent_runner

    res = asyncio.run(agent_runner.chat_with_agent("non-esiste", "ciao"))
    assert res["ok"] is False
    assert "non trovato" in res["error"]


def test_chat_empty_message(tmp_db):
    import asyncio

    import agent_runner

    a = tmp_db.create_custom_agent("Chat", "scopo", [], "off", "08:00", 1, "standard")
    res = asyncio.run(agent_runner.chat_with_agent(a["id"], "   "))
    assert res["ok"] is False
    assert "vuoto" in res["error"]


def test_api_chat_missing_agent_404(client, auth):
    r = client.post("/api/agents/inesistente/chat", json={"message": "ciao"}, headers=auth)
    assert r.status_code == 404


def test_api_chat_empty_message_rejected(client, auth):
    r = client.post("/api/agents", json={"name": "ChatTest"}, headers=auth)
    agent_id = r.json()["id"]
    try:
        r = client.post(f"/api/agents/{agent_id}/chat", json={"message": ""}, headers=auth)
        assert r.status_code in (400, 422)
    finally:
        client.delete(f"/api/agents/{agent_id}", headers=auth)


def test_api_messages_and_clear(client, auth):
    r = client.post("/api/agents", json={"name": "ChatTest2"}, headers=auth)
    agent_id = r.json()["id"]
    try:
        r = client.get(f"/api/agents/{agent_id}/messages", headers=auth)
        assert r.status_code == 200
        assert r.json() == []
        r = client.delete(f"/api/agents/{agent_id}/messages", headers=auth)
        assert r.status_code == 200
        assert r.json()["ok"] is True
    finally:
        client.delete(f"/api/agents/{agent_id}", headers=auth)


def test_api_messages_missing_agent_404(client, auth):
    r = client.get("/api/agents/inesistente/messages", headers=auth)
    assert r.status_code == 404
    r = client.delete("/api/agents/inesistente/messages", headers=auth)
    assert r.status_code == 404


# --- 6.6 Agenti che si consultano + @menzioni ----------------------------------

def test_agent_interactions_lifecycle_and_cascade(tmp_db):
    a = tmp_db.create_custom_agent("A", "", [], "off", "08:00", 1, "standard")
    b = tmp_db.create_custom_agent("B", "", [], "off", "08:00", 1, "standard")
    tmp_db.log_agent_interaction(a["id"], b["id"], "che ne pensi?", "penso di sì")
    inter = tmp_db.list_agent_interactions()
    assert len(inter) == 1
    assert inter[0]["from_agent"] == a["id"]
    assert inter[0]["to_agent"] == b["id"]
    # filtro per agente coinvolto (entrambe le direzioni)
    assert len(tmp_db.list_agent_interactions(agent_id=a["id"])) == 1
    assert len(tmp_db.list_agent_interactions(agent_id=b["id"])) == 1
    # cascade: cancellando B sparisce lo scambio
    tmp_db.delete_custom_agent(b["id"])
    assert tmp_db.list_agent_interactions() == []


def test_parse_mentions_resolves_names():
    import agent_runner

    agents = [
        {"id": "id-1", "name": "Assistente News"},
        {"id": "id-2", "name": "Coder"},
    ]
    found = agent_runner.parse_mentions("chiedi a @Assistente News e a @coder che ne pensano", agents)
    assert {a["id"] for a in found} == {"id-1", "id-2"}
    assert agent_runner.parse_mentions("nessuna menzione", agents) == []
    # menzione per id
    found = agent_runner.parse_mentions("usa @id-2", agents)
    assert [a["id"] for a in found] == ["id-2"]


def test_consult_agent_unknown_target(tmp_db):
    import asyncio

    import agent_runner

    res = asyncio.run(agent_runner.consult_agent(None, "inesistente", "ciao"))
    assert res.startswith("ERROR")
    assert "non trovato" in res


def test_consult_agent_self_blocked(tmp_db):
    import asyncio

    import agent_runner

    a = tmp_db.create_custom_agent("Solo", "", [], "off", "08:00", 1, "standard")
    res = asyncio.run(agent_runner.consult_agent(a["id"], "Solo", "ciao"))
    assert res.startswith("ERROR")


def test_consult_agent_logs_exchange(tmp_db, monkeypatch):
    import asyncio

    import agent_runner

    a = tmp_db.create_custom_agent("A", "", [], "off", "08:00", 1, "standard")
    b = tmp_db.create_custom_agent("B", "", [], "off", "08:00", 1, "standard")

    async def fake_llm(target, message):
        return f"risposta di {target['name']}"

    monkeypatch.setattr(agent_runner, "_consult_llm", fake_llm)
    res = asyncio.run(agent_runner.consult_agent(a["id"], "B", "domanda"))
    assert res == "risposta di B"
    inter = tmp_db.list_agent_interactions()
    assert len(inter) == 1
    assert inter[0]["message"] == "domanda"
    assert inter[0]["reply"] == "risposta di B"


def test_ask_agent_is_safe(tmp_db):
    import agent_runner

    assert "ask_agent" in agent_runner.SAFE_TOOL_ALLOWLIST


def test_system_prompt_lists_other_agents(tmp_db):
    import agent_runner

    a = tmp_db.create_custom_agent("Alpha", "scopo alpha", [], "off", "08:00", 1, "standard")
    tmp_db.create_custom_agent("Beta", "scopo beta", [], "off", "08:00", 1, "standard")
    prompt = agent_runner.build_agent_system_prompt(a, allow_web_search=False, access_level="standard")
    assert "Beta" in prompt
    assert "ask_agent" in prompt
    # se stesso non compare nell'elenco degli altri
    assert "ALTRI AGENTI" in prompt


def test_api_interactions_endpoint(client, auth):
    r = client.get("/api/agents/interactions", headers=auth)
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_agent_unread_count_and_notifications_endpoint(tmp_db, client, auth):
    a = tmp_db.create_custom_agent("Reporter", "report giornaliero", [], "daily", "10:00", 1, "standard")
    assert a["unread_count"] == 0
    tmp_db.add_agent_message(a["id"], "assistant", "**Report automatico**\nTutto OK")
    refreshed = tmp_db.get_custom_agent(a["id"])
    assert refreshed["unread_count"] == 1
    tmp_db.mark_agent_read(a["id"])
    assert tmp_db.get_custom_agent(a["id"])["unread_count"] == 0

    r_notif = client.get("/api/agents/notifications", headers=auth)
    assert r_notif.status_code == 200
    body = r_notif.json()
    assert "total_unread" in body
    assert "unread_by_agent" in body
    assert "recent_runs" in body


def test_run_custom_agent_and_delete_runs(tmp_db, client, auth, monkeypatch):
    import asyncio

    import agent_runner
    import pc_agent

    a = tmp_db.create_custom_agent("RunnerTest", "report veloce", ["task 1"], "daily", "10:00", 1, "standard")

    async def fake_stream(**kwargs):
        yield {"type": "agent_done", "full_text": "Report OK: +42 USD"}

    monkeypatch.setattr(pc_agent, "stream_agent_chat", fake_stream)
    res = asyncio.run(agent_runner.run_custom_agent(a["id"], trigger="manual"))
    assert res["ok"] is True
    assert "Report OK: +42 USD" in res["output"]
    run_id = res["run_id"]

    # Deve consegnare il report anche nella chat dell'agente con unread_count == 1
    assert tmp_db.get_custom_agent(a["id"])["unread_count"] == 1

    # Cancellazione singola e totale dello storico esecuzioni
    assert tmp_db.delete_agent_run(run_id) is True
    assert tmp_db.list_agent_runs(agent_id=a["id"]) == []

    r1 = tmp_db.start_agent_run(a["id"], "manual")
    r2 = tmp_db.start_agent_run(a["id"], "schedule")
    assert len(tmp_db.list_agent_runs(agent_id=a["id"])) == 2
    assert tmp_db.clear_agent_runs(agent_id=a["id"]) == 2
    assert tmp_db.list_agent_runs(agent_id=a["id"]) == []
    assert r1 != r2

