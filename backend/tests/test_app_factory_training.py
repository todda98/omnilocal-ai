"""Test App Factory (app dinamiche sotto programs/) e training personale."""
from __future__ import annotations

import pytest
pytest.importorskip("features.apps", reason="OmniLocal Pro module required")


import json
import shutil
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

import database
import main
from features.apps import factory
from features.training import service as training


def _owner(prefix: str) -> str:
    return f"test-{prefix}-{uuid.uuid4().hex[:8]}"


def _cleanup_owner(owner: str) -> None:
    with database.get_connection() as conn:
        conn.execute("DELETE FROM training_examples WHERE owner_id = ?", (owner,))
        conn.execute("DELETE FROM training_runs WHERE owner_id = ?", (owner,))
        conn.execute("DELETE FROM training_settings WHERE owner_id = ?", (owner,))
        conn.execute("DELETE FROM programs WHERE owner_id = ?", (owner,))
        conv_ids = [r["id"] for r in conn.execute(
            "SELECT id FROM conversations WHERE owner_id = ?", (owner,)
        ).fetchall()]
        for cid in conv_ids:
            conn.execute("DELETE FROM messages WHERE conversation_id = ?", (cid,))
        conn.execute("DELETE FROM conversations WHERE owner_id = ?", (owner,))
        conn.commit()
    shutil.rmtree(training.TRAINING_ROOT / "datasets" / owner, ignore_errors=True)
    shutil.rmtree(training.TRAINING_ROOT / "adapters" / owner, ignore_errors=True)


def test_factory_create_serve_write_and_state(client):
    headers = {"X-OmniLocal-Token": "test-token-123"}
    owner = _owner("factory")
    slug = f"t-{uuid.uuid4().hex[:10]}"
    app_path = factory.app_dir(slug)
    try:
        r = client.post(
            f"/api/apps/factory/create?owner_id={owner}", headers=headers,
            json={"name": "Test App", "description": "demo", "slug": slug},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["ok"] is True and body["slug"] == slug
        assert body["target_url"] == f"/apps/{slug}/"
        assert (app_path / "index.html").is_file()
        assert (app_path / "app.json").is_file()

        # Scrittura file e blocco path traversal / manifest
        r = client.post(
            f"/api/apps/factory/{slug}/files?owner_id={owner}", headers=headers,
            json={"files": {"app.js": "console.log('ok');"}},
        )
        assert r.status_code == 200, r.text
        assert "app.js" in r.json()["written"]
        assert "console.log('ok');" in (app_path / "app.js").read_text(encoding="utf-8")

        r = client.post(
            f"/api/apps/factory/{slug}/files?owner_id={owner}", headers=headers,
            json={"files": {"../escape.txt": "x"}},
        )
        assert r.status_code == 400
        r = client.post(
            f"/api/apps/factory/{slug}/files?owner_id={owner}", headers=headers,
            json={"files": {"app.json": "{}"}},
        )
        assert r.status_code == 400
        assert not (app_path.parent / "escape.txt").exists()

        # Lista app generate e pagina servita dinamicamente
        r = client.get(f"/api/apps/factory/apps?owner_id={owner}", headers=headers)
        assert r.status_code == 200
        assert any(a["id"] == body["app_id"] for a in r.json()["apps"])

        r = client.get(f"/apps/{slug}/")
        assert r.status_code == 200
        assert "text/html" in r.headers.get("content-type", "")
        assert "Test App" in r.text

        r = client.get(f"/apps/{slug}/app.js")
        assert r.status_code == 200
        assert "console.log" in r.text

        # Stato condiviso app
        r = client.put(f"/api/apps/{slug}/state?owner_id={owner}", headers=headers, json={"state": {"items": [1, 2]}})
        assert r.status_code == 200, r.text
        r = client.get(f"/api/apps/{slug}/state?owner_id={owner}", headers=headers)
        assert r.json()["state"] == {"items": [1, 2]}

        # Slug duplicato rifiutato
        r = client.post(
            f"/api/apps/factory/create?owner_id={owner}", headers=headers,
            json={"name": "Test App", "slug": slug},
        )
        assert r.status_code == 400
    finally:
        shutil.rmtree(app_path, ignore_errors=True)
        _cleanup_owner(owner)


def test_factory_tool_dispatch_reads_file():
    from features.apps import tools as app_tools
    owner = _owner("tool")
    slug = f"t-{uuid.uuid4().hex[:10]}"
    app_path = factory.app_dir(slug)
    try:
        res = json.loads(app_tools.handle_tool("program_factory_create", {"name": "Tool App", "slug": slug}, owner))
        assert res["ok"] is True, res
        res = json.loads(app_tools.handle_tool(
            "program_factory_write_files",
            {"slug": slug, "files": json.dumps({"index.html": "<h1>ciao tool</h1>"})},
            owner,
        ))
        assert res["ok"] is True, res
        res = json.loads(app_tools.handle_tool("program_factory_read_file", {"slug": slug, "path": "index.html"}, owner))
        assert res["ok"] is True and "ciao tool" in res["content"]
        res = json.loads(app_tools.handle_tool("program_factory_read_file", {"slug": slug, "path": "../app.json"}, owner))
        assert res["ok"] is False

        # app_list + app_state_set (save + merge + protected system app rejection)
        listed = json.loads(app_tools.handle_tool("app_list", {}, owner))
        assert listed["ok"] is True
        assert any(a["slug"] == slug for a in listed["apps"])

        saved1 = json.loads(app_tools.handle_tool(
            "app_state_set",
            {"app_id": slug, "state": {"prs": {"panca": 90}, "days": ["A"]}},
            owner,
        ))
        assert saved1["ok"] is True, saved1

        saved2 = json.loads(app_tools.handle_tool(
            "app_state_set",
            {"app_id": slug, "state": {"days": ["A", "B", "C"]}, "merge": True},
            owner,
        ))
        assert saved2["ok"] is True, saved2
        got = json.loads(app_tools.handle_tool("app_state_get", {"app_id": slug}, owner))
        assert got["state"]["prs"] == {"panca": 90}
        assert got["state"]["days"] == ["A", "B", "C"]

        blocked = json.loads(app_tools.handle_tool(
            "app_state_set",
            {"app_id": "expense-tracker", "state": {"hacked": True}},
            owner,
        ))
        assert blocked["ok"] is False

        # @coach deve poter leggere/scrivere lo stato delle app interne
        import personas as personas_mod
        coach_tools = set(personas_mod.get_persona_profile("coach")["allowed_tools"])
        assert {"app_list", "app_state_get", "app_state_set", "program_factory_read_file"} <= coach_tools

        # Richiesta "fammi un'app per l'allenamento" non deve essere dirottata a @coach/@casa
        from routers import chat as chat_router
        prof, reason = chat_router._resolve_turn_persona(
            "Fammi un'app per l'allenamento in palestra con timer e massimali",
            "Fammi un'app per l'allenamento in palestra con timer e massimali",
            "default",
        )
        assert prof["id"] == "default"
        assert reason is None
    finally:
        shutil.rmtree(app_path, ignore_errors=True)
        _cleanup_owner(owner)


def test_training_examples_dataset_and_due(client, auth):
    owner = _owner("train")
    try:
        r = client.get(f"/api/training/status?owner_id={owner}", headers=auth)
        assert r.status_code == 200, r.text
        status = r.json()
        assert status["can_train"] == (not status["dependencies_missing"])
        assert "cadence_days" in status["settings"]

        # Impostazioni: valori non validi rifiutati
        r = client.patch(f"/api/training/settings?owner_id={owner}", headers=auth, json={"cadence_days": 0})
        assert r.status_code == 400
        r = client.patch(
            f"/api/training/settings?owner_id={owner}", headers=auth,
            json={"cadence_days": 15, "min_new_items": 3, "auto_train": False},
        )
        assert r.status_code == 200, r.text
        assert r.json()["settings"]["cadence_days"] == 15

        # Esempi curati: CRUD
        r = client.post(
            f"/api/training/examples?owner_id={owner}", headers=auth,
            json={"prompt": "Che cosa preferisco a colazione?", "response": "Di solito caffè e pane integrale."},
        )
        assert r.status_code == 200, r.text
        ex_id = r.json()["example"]["id"]
        r = client.patch(
            f"/api/training/examples/{ex_id}?owner_id={owner}", headers=auth,
            json={"response": "Caffè e pane integrale, senza zucchero."},
        )
        assert r.status_code == 200 and "senza zucchero" in r.json()["example"]["response"]

        # Conversazione reale: coppia utente/assistente
        conv = database.create_conversation(title="Test training", owner_id=owner)
        database.add_message(conv["id"], "user", "Ricordami che il conto luce scade il 12.", model="test")
        database.add_message(conv["id"], "assistant", "Va bene, il conto luce scade il 12 del mese.", model="test")
        # La chat digest training va esclusa dal dataset
        digest = database.create_conversation(title="Training personale · Promemoria", owner_id=owner)
        database.add_message(digest["id"], "user", "messaggio digest da escludere", model="test")
        database.add_message(digest["id"], "assistant", "risposta digest da escludere", model="test")

        r = client.post(f"/api/training/dataset/build?owner_id={owner}", headers=auth, json={"max_examples": 50})
        assert r.status_code == 200, r.text
        built = r.json()
        assert built["examples_count"] == 2, built
        dataset_file = Path(training.ROOT) / built["dataset_path"]
        assert dataset_file.is_file()
        rows = [json.loads(line) for line in dataset_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        assert len(rows) == 2
        for row in rows:
            roles = [m["role"] for m in row["messages"]]
            assert roles == ["system", "user", "assistant"]
            assert "conto luce" not in row["messages"][1]["content"] or "scade" in row["messages"][2]["content"]
        assert not any("digest da escludere" in row["messages"][1]["content"] for row in rows)

        # Dopo l'export non ci sono nuovi dati -> non due
        r = client.get(f"/api/training/status?owner_id={owner}", headers=auth)
        assert r.json()["due"] is False
        assert r.json()["latest_dataset"]["examples_count"] == 2

        # Cancellazione esempio
        r = client.delete(f"/api/training/examples/{ex_id}?owner_id={owner}", headers=auth)
        assert r.status_code == 200 and r.json()["ok"] is True
    finally:
        _cleanup_owner(owner)


def test_training_launch_reports_missing_dependencies(client, auth, monkeypatch):
    owner = _owner("deps")
    monkeypatch.setattr(training, "_missing_deps", lambda: ["torch", "unsloth"])
    try:
        r = client.post(f"/api/training/train?owner_id={owner}", headers=auth, json={})
        assert r.status_code == 400
        assert "dipendenze" in r.json()["detail"].lower()
        r = client.post(
            f"/api/training/activate?owner_id={owner}", headers=auth,
            json={"adapter_path": "training_data/adapters/inesistente.gguf"},
        )
        assert r.status_code == 400
    finally:
        _cleanup_owner(owner)


def test_finance_tab_removed_and_builtin_cleaned():
    from features.programs import service as programs_service
    programs_service.ensure_builtins("default")
    with database.get_connection() as conn:
        rows = conn.execute(
            "SELECT id FROM programs WHERE builtin = 1 AND target_tab = 'finance'"
        ).fetchall()
    assert rows == []
    # La vista Finanze separata non è più montata nell'app React
    app_tsx = (Path(main.ROOT) / "frontend" / "src" / "App.tsx") if hasattr(main, "ROOT") else None
    if app_tsx is None:
        app_tsx = Path(__file__).resolve().parents[2] / "frontend" / "src" / "App.tsx"
    text = app_tsx.read_text(encoding="utf-8")
    assert "FinanceView" not in text
    assert "ProgramsView" in text
    programs_tsx = app_tsx.parent / "views" / "ProgramsView.tsx"
    assert "training/status" in programs_tsx.read_text(encoding="utf-8")

    # Pagina /apps/expense-tracker/ servita dal mount dinamico
    c = TestClient(main.app)
    r = c.get("/apps/expense-tracker/")
    assert r.status_code == 200
    assert "text/html" in r.headers.get("content-type", "")
