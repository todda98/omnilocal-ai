"""Regression tests for bugs discovered during the full-stack OmniLocal audit."""
from __future__ import annotations

import pytest
pytest.importorskip("agent_runner", reason="OmniLocal Pro module required")


import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from starlette.websockets import WebSocketDisconnect

import agent_runner
import agent_scheduler
import database
import extensions_engine
import llama_manager as llama_mod
import pc_agent
from features.pantry import service as pantry_service
from features.pantry import tools as pantry_tools
from features.training import service as training_service


@pytest.fixture()
def isolated_db(tmp_path, monkeypatch):
    db_file = tmp_path / "audit_regression.db"
    monkeypatch.setattr(database, "DB_PATH", db_file)
    database.init_db()
    return db_file


def test_put_memory_updates_content_without_domain_column_error(client, auth, isolated_db):
    r_create = client.post(
        "/api/memories",
        headers=auth,
        json={"content": "Bevo caffè amaro", "category": "preference", "scope": "global"},
    )
    assert r_create.status_code == 200
    mem_id = (r_create.json().get("memory") or r_create.json())["id"]

    r_put = client.put(
        f"/api/memories/{mem_id}",
        headers=auth,
        json={"content": "Bevo caffè espresso senza zucchero", "category": "preference"},
    )
    assert r_put.status_code == 200, r_put.text
    body = r_put.json()
    assert body["success"] is True
    assert body["content"] == "Bevo caffè espresso senza zucchero"

    rows = database.list_memories(limit=10)
    assert any(r["id"] == mem_id and "espresso" in r["content"] for r in rows)


def test_compact_conversation_persists_summary(client, auth, isolated_db):
    conv = client.post("/api/conversations", headers=auth, json={"title": "Compattazione"}).json()
    cid = conv["id"]
    for i in range(10):
        database.add_message(cid, "user", f"Messaggio utente {i} " + ("dettagli " * 80))
        database.add_message(cid, "assistant", f"Risposta assistente {i} " + ("contenuto " * 80))

    r = client.post(f"/api/conversations/{cid}/compact", headers=auth)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["ok"] is True
    assert data["compacted"] is True

    summaries = database.list_recent_conversation_summaries(limit=10)
    assert any(s["conversation_id"] == cid and s["summary"] for s in summaries)


def test_read_skill_tool_no_workspace_root_name_error():
    res = asyncio.run(pc_agent.execute_tool("read_skill", {"name": "nonexistent_audit_skill_xyz"}))
    assert "NameError" not in res
    assert "WORKSPACE_ROOT" not in res
    assert "non trovata" in res.lower()
    assert pc_agent.WORKSPACE_ROOT == pc_agent.DEFAULT_CWD


def test_pantry_import_text_offline_llm_returns_503_not_500(client, auth, isolated_db):
    database.save_settings({"llm_provider": "local"})
    with patch("features.pantry.ingest.llama_manager.server_url", "http://127.0.0.1:19999"):
        r = client.post("/api/pantry/import/text", headers=auth, json={"text": "aggiungi 2 litri di latte"})
    assert r.status_code == 503, r.text
    assert "non raggiungibile" in r.json()["detail"].lower()


def test_pantry_tools_italian_decimal_unit_preview_and_zero_update(isolated_db):
    # Comma decimal string ('1,5') should not raise ValueError
    raw_draft = pantry_tools.handle_tool(
        "pantry_add",
        {"name": "Farina", "quantity": "1,5", "unit": "kg", "confirmed": False},
    )
    assert raw_draft is not None
    draft = json.loads(raw_draft)
    assert draft["needs_confirmation"] is True
    assert draft["quantity"] == 1.5

    # Confirm adding 1.5 kg
    raw_ok = pantry_tools.handle_tool(
        "pantry_add",
        {"name": "Farina", "quantity": "1,5", "unit": "kg", "confirmed": True},
    )
    assert json.loads(raw_ok)["item"]["quantity"] == 1.5

    # Preview adding different unit ('pz') must NOT sum kg + pz
    raw_diff = pantry_tools.handle_tool(
        "pantry_add",
        {"name": "Farina", "quantity": 2, "unit": "pz", "confirmed": False},
    )
    diff = json.loads(raw_diff)
    assert diff["existing"] is False
    assert diff["resulting_quantity"] == 2.0

    # Explicit quantity=0 update must actually set quantity to 0
    items = pantry_service.list_items("default")
    item_id = items[0]["id"]
    raw_zero = pantry_tools.handle_tool(
        "pantry_update",
        {"item_id": item_id, "quantity": 0, "confirmed": True},
    )
    zero_res = json.loads(raw_zero)
    assert zero_res["ok"] is True
    assert zero_res["item"]["quantity"] == 0.0


def test_voice_live_pantry_two_turn_insertion_even_with_agent_mode_off(client, auth, isolated_db):
    """Simulates a real 2-turn Voice Live -> Pantry product insertion:
    Turn 1: 'Aggiungi 2 litri di latte in dispensa' (agent_mode=False, voice_mode=True)
            -> backend enables safe pantry-only tools -> pantry_add(confirmed=False)
    Turn 2: 'Ok' (confirmation reply that used to be blocked by _SMALLTALK_RE!)
            -> backend keeps pantry-only tools enabled -> pantry_add(confirmed=True)
            -> DB now contains Latte 2 L!
    """
    database.save_settings({
        "llm_provider": "api",
        "api_base_url": "http://127.0.0.1:19999/v1",
        "api_key": "test-key",
        "api_model": "mock-model",
        "agent_mode": "off",
    })
    conv = client.post("/api/conversations", headers=auth, json={"title": "Voice Pantry Test"}).json()
    cid = conv["id"]

    captured_allowlists = []

    async def fake_stream_agent_chat(**kwargs):
        captured_allowlists.append(kwargs.get("tool_allowlist"))
        last_user = str(kwargs["messages"][-1]["content"]).lower()
        if "latte" in last_user:
            tool_out = pantry_tools.handle_tool(
                "pantry_add",
                {"name": "Latte", "quantity": 2, "unit": "L", "category": "Latticini", "confirmed": False},
            )
            yield {"type": "tool_call", "name": "pantry_add", "arguments": {"name": "Latte", "quantity": 2, "unit": "L", "confirmed": False}}
            yield {"type": "tool_result", "name": "pantry_add", "output": tool_out}
            msg = "Confermi di aggiungere 2 litri di Latte in dispensa?"
            yield {"type": "content", "text": msg}
            yield {"type": "agent_done", "full_text": msg, "tool_events": [{"name": "pantry_add", "status": "ok"}]}
        else:
            tool_out = pantry_tools.handle_tool(
                "pantry_add",
                {"name": "Latte", "quantity": 2, "unit": "L", "category": "Latticini", "confirmed": True},
            )
            yield {"type": "tool_call", "name": "pantry_add", "arguments": {"name": "Latte", "quantity": 2, "unit": "L", "confirmed": True}}
            yield {"type": "tool_result", "name": "pantry_add", "output": tool_out}
            msg = "Fatto! Ho aggiunto 2 litri di Latte alla tua dispensa."
            yield {"type": "content", "text": msg}
            yield {"type": "agent_done", "full_text": msg, "tool_events": [{"name": "pantry_add", "status": "ok"}]}

    with patch("routers.chat.pc_agent.stream_agent_chat", side_effect=fake_stream_agent_chat), \
         patch("routers.chat.voice_engine.synthesize_speech", return_value=b"RIFF\x24\x00\x00\x00WAVEfmt "):
        # Turn 1: Voice Live request with agent_mode=False
        r1 = client.post(
            f"/api/conversations/{cid}/chat",
            headers=auth,
            json={"message": "Aggiungi 2 litri di latte in dispensa", "agent_mode": False, "voice_mode": True},
        )
        assert r1.status_code == 200, r1.text
        assert "Confermi di aggiungere 2 litri di Latte" in r1.text
        # Nothing written yet before confirmation!
        assert pantry_service.list_items("default") == []

        # Turn 2: User replies 'Ok' (short confirmation)
        r2 = client.post(
            f"/api/conversations/{cid}/chat",
            headers=auth,
            json={"message": "Ok", "agent_mode": False, "voice_mode": True},
        )
        assert r2.status_code == 200, r2.text
        assert "aggiunto 2 litri di Latte" in r2.text

    # Verify both turns used pantry-only safe allowlist (no shell/FS tools)
    assert len(captured_allowlists) == 2
    for al in captured_allowlists:
        assert al is not None
        assert "pantry_add" in al
        assert "run_command" not in al
        assert "write_file" not in al

    # Verify product was ACTUALLY persisted in Pantry DB!
    items = pantry_service.list_items("default")
    assert len(items) == 1
    assert items[0]["name"] == "Latte"
    assert items[0]["quantity"] == 2.0
    assert items[0]["unit"] == "L"


def test_chat_explicit_gguf_switch_does_not_raise_os_or_path_name_error(client, auth, isolated_db, tmp_path):
    fake_gguf = tmp_path / "custom_model.gguf"
    fake_gguf.write_bytes(b"GGUF")
    conv = client.post("/api/conversations", headers=auth, json={"title": "GGUF Switch"}).json()
    cid = conv["id"]
    database.save_settings({"llm_provider": "local"})
    database.upsert_persona_override(
        "default",
        runtime_config=json.dumps({"execution_mode": "llm", "provider": "local", "model_id": str(fake_gguf)}),
    )
    with patch("routers.chat.llama_manager.check_health", return_value=True), \
         patch("routers.chat.llama_manager.current_model_info", {"path": str(tmp_path / "other.gguf")}), \
         patch("routers.chat.ensure_llama_server", return_value=False):
        r = client.post(f"/api/conversations/{cid}/chat", headers=auth, json={"message": "ciao"})
    assert r.status_code == 200
    assert "NameError" not in r.text
    assert "not defined" not in r.text


def test_agent_scheduler_handles_tz_aware_last_run_at():
    now_naive = datetime(2026, 12, 19, 9, 0, 0)
    agent_iso_z = {
        "schedule": "daily",
        "enabled": 1,
        "schedule_time": "08:00",
        "last_run_at": "2026-12-19T08:05:00Z",
    }
    # Must not raise TypeError comparing naive vs aware datetimes
    res = agent_scheduler.is_due(agent_iso_z, now_naive)
    assert isinstance(res, bool)

    now_aware = datetime(2026, 12, 19, 9, 0, 0, tzinfo=timezone.utc)
    agent_naive = {
        "schedule": "daily",
        "enabled": 1,
        "schedule_time": "08:00",
        "last_run_at": "2026-12-19T08:05:00",
    }
    assert agent_scheduler.is_due(agent_naive, now_aware) is False


def test_custom_agent_local_only_blocks_cloud_and_surfaces_stream_errors(isolated_db):
    ag = database.create_custom_agent("LocalPrivacyBot", "Test", ["ciao"], "off", "08:00", 1, "standard")
    with database.get_connection() as conn:
        conn.execute("UPDATE custom_agents SET local_only = 1 WHERE id = ?", (ag["id"],))
        conn.commit()
    database.save_settings({
        "llm_provider": "api",
        "api_base_url": "https://openrouter.ai/api/v1",
        "api_key": "sk-test",
        "api_model": "gpt-4o",
    })
    with patch("agent_runner.llama_manager.check_health", return_value=False), \
         patch("llm_providers.detect_strata_instances", return_value=[]), \
         patch("agent_runner.pc_agent.stream_agent_chat") as mock_stream:
        res = asyncio.run(agent_runner.run_custom_agent(ag["id"], trigger="manual"))
    assert res["ok"] is False
    assert not mock_stream.called

    # Stream error event must record status='error', not status='ok'
    ag2 = database.create_custom_agent("StreamErrBot", "Test", ["ciao"], "off", "08:00", 1, "standard")

    async def _err_gen(**kwargs):
        yield {"type": "error", "error": "Upstream 502 Bad Gateway"}

    with patch("agent_runner.pc_agent.stream_agent_chat", side_effect=_err_gen):
        res_err = asyncio.run(agent_runner.run_custom_agent(ag2["id"], trigger="manual"))
    assert res_err["ok"] is False
    assert "502" in res_err["output"]
    runs = database.list_agent_runs(agent_id=ag2["id"], limit=1)
    assert runs and runs[0]["status"] == "error"


def test_openai_gateway_handles_unreachable_upstream_as_502(client, auth, isolated_db):
    database.save_settings({
        "llm_provider": "api",
        "api_base_url": "http://127.0.0.1:19999/v1",
        "api_key": "test-key",
        "api_model": "test-model",
    })
    r = client.post(
        "/v1/chat/completions",
        headers=auth,
        json={"messages": [{"role": "user", "content": "hello"}], "stream": False},
    )
    assert r.status_code == 502, r.text
    assert "error" in r.json()


def test_models_load_failure_preserves_existing_llm_provider(client, auth, isolated_db):
    database.save_settings({"llm_provider": "api"})
    with patch("routers.models.llama_manager.find_flagship_model", return_value=(None, None)):
        r = client.post("/api/models/load", headers=auth, json={"model_id": "nonexistent_xyz.gguf"})
    assert r.status_code == 404
    assert database.get_settings().get("llm_provider") == "api"


def test_llama_manager_rocm_telemetry_has_json_import():
    assert hasattr(llama_mod, "json")
    mgr = llama_mod.LlamaServerManager()
    fake_proc = type("R", (), {"returncode": 0, "stdout": '{"card0":{"Card Series":"AMD RX","VRAM Total Memory (B)":8589934592,"VRAM Total Used Memory (B)":1073741824}}'})()
    with patch("llama_manager.subprocess.run", side_effect=[FileNotFoundError(), fake_proc]):
        tel = mgr.get_gpu_telemetry()
    assert tel["backend"] == "rocm"
    assert tel["vram_total_mb"] == 8192


def test_pantry_tools_normalize_italian_units_categories_and_reject_blank_patch(client, auth, isolated_db):
    # Adding with natural Italian unit/category normalizes to canonical 'L' / 'Freschi'
    r1 = json.loads(pantry_tools.handle_tool(
        "pantry_add",
        {"name": "Latte Fresco", "quantity": "2", "unit": "litri", "category": "Frigo", "confirmed": True},
    ))
    assert r1["ok"] is True
    assert r1["item"]["unit"] == "L"
    assert r1["item"]["category"] == "Freschi"

    # Adding again with 'l' sums into the SAME item instead of creating a duplicate
    r2 = json.loads(pantry_tools.handle_tool(
        "pantry_add",
        {"name": "Latte Fresco", "quantity": "1,5", "unit": "l", "confirmed": True},
    ))
    assert r2["ok"] is True
    assert r2["item"]["quantity"] == 3.5
    items = pantry_service.list_items("default")
    assert len(items) == 1

    # Negative string quantity does not extract positive '2.0'
    assert pantry_tools._parse_qty("-2 litri") == 0.0

    # Blank whitespace name on PATCH is rejected with HTTP 400 (not 404), never blanks the DB row
    item_id = items[0]["id"]
    r_bad = client.patch(f"/api/pantry/items/{item_id}", headers=auth, json={"name": "   "})
    assert r_bad.status_code == 400, r_bad.text
    assert pantry_service.list_items("default")[0]["name"] == "Latte Fresco"

    # Missing item still returns HTTP 404
    r_missing = client.patch("/api/pantry/items/does-not-exist-xyz", headers=auth, json={"name": "Riso"})
    assert r_missing.status_code == 404

    # Shopping item PATCH rejects whitespace-only name with HTTP 400
    shop = pantry_service.shopping_add("default", {"name": "Pane", "quantity": 1})
    r_shop_bad = client.patch(f"/api/pantry/shopping/{shop['id']}", headers=auth, json={"name": "   "})
    assert r_shop_bad.status_code == 400, r_shop_bad.text
    assert pantry_service.repo.list_shopping("default")[0]["name"] == "Pane"


def test_voice_ws_rejects_non_dict_json_handshake_cleanly(client):
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/api/voice/ws") as ws:
            ws.send_text("[]")
            ws.receive_text()
    assert exc_info.value.code == 1008


def test_projects_list_handles_git_url_and_missing_project_chat_returns_404(client, auth, isolated_db):
    with database.get_connection() as conn:
        conn.execute(
            """INSERT INTO projects (id, name, path, type, tech_stack, device_origin, is_favorite, last_scanned_at, created_at)
               VALUES (?, ?, ?, ?, ?, ?, 0, datetime('now'), datetime('now'))""",
            ("git-url-test", "RemoteRepo", "https://github.com/example/repo.git", "git", "[]", "Git"),
        )
        conn.commit()
    r_list = client.get("/api/projects", headers=auth)
    assert r_list.status_code == 200, r_list.text
    found = [p for p in r_list.json()["projects"] if p["id"] == "git-url-test"]
    assert found and found[0]["exists"] is True

    r_404 = client.post("/api/projects/does-not-exist-xyz/chat", headers=auth)
    assert r_404.status_code == 404

    # Blank path_or_url must be rejected with 400, never register server CWD with empty name
    r_blank = client.post("/api/projects", headers=auth, json={"path_or_url": "   "})
    assert r_blank.status_code == 400, r_blank.text


def test_extensions_engine_blocks_dot_and_parent_path_traversal(tmp_path, monkeypatch):
    monkeypatch.setenv("OMNILOCAL_DATA_DIR", str(tmp_path))
    ext_root = extensions_engine.get_extensions_root()
    extensions_engine.save_global_skill("canary-skill", "Canary", "Must survive traversal attempts")
    extensions_engine.save_global_rule("canary-rule.md", "Keep safe")
    canary_skill = ext_root / "skills" / "canary-skill" / "SKILL.md"
    canary_rule = ext_root / "rules" / "canary-rule.md"
    assert canary_skill.is_file() and canary_rule.is_file()

    for bad in ("..", ".", "../skills", "..\\skills", "", "   "):
        assert extensions_engine.delete_plugin(bad) is False
        assert extensions_engine.delete_global_skill(bad) is False
        assert extensions_engine.delete_global_rule(bad) is False
        with pytest.raises(FileNotFoundError):
            extensions_engine.toggle_plugin(bad, False)

    assert canary_skill.is_file()
    assert canary_rule.is_file()


def test_media_custom_models_validates_repo_id_and_size(client, auth):
    for bad_payload in (
        {"repo_id": "/"},
        {"repo_id": "a/"},
        {"repo_id": "/b"},
        {"repo_id": "org/model/extra"},
        {"repo_id": "org/model", "est_gb": -5},
        {"repo_id": "org/model", "est_gb": 0},
    ):
        r = client.post("/api/media/custom-models", headers=auth, json=bad_payload)
        assert r.status_code == 400, f"Expected 400 for {bad_payload}, got {r.status_code}: {r.text}"


def test_training_safe_owner_and_input_validation(client, auth, isolated_db):
    assert training_service._safe_owner("..") == "default"
    assert training_service._safe_owner(".") == "default"
    assert ".." not in training_service._safe_owner("../../etc")

    r_bad_max = client.post("/api/training/dataset/build", headers=auth, json={"max_examples": [1]})
    assert r_bad_max.status_code == 400, r_bad_max.text

    r_bad_scale = client.post("/api/training/activate", headers=auth, json={"adapter_path": "x", "scale": [1]})
    assert r_bad_scale.status_code == 400, r_bad_scale.text

    r_bad_limit = client.get("/api/training/runs?limit=-1", headers=auth)
    assert r_bad_limit.status_code == 422, r_bad_limit.text
