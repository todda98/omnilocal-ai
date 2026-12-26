"""Test piattaforma Personal OS: migrazioni, Dispensa, Dashboard, Programmi, Finanze."""
from __future__ import annotations

import pytest
pytest.importorskip("features.pantry", reason="OmniLocal Pro module required")


import sys
import uuid
from datetime import date
from pathlib import Path

import pytest

import database


def _owner(prefix: str) -> str:
    return f"test-{prefix}-{uuid.uuid4().hex[:8]}"


# ---------------------------------------------------------------------------
# Migrazioni
# ---------------------------------------------------------------------------
def test_migrations_applied_and_idempotent():
    with database.get_connection() as conn:
        versions = [r["version"] for r in conn.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()]
    assert "001_personal_os" in versions
    from migrations import apply_migrations
    with database.get_connection() as conn:
        again = apply_migrations(conn)
    assert again == []
    for table in ("pantry_items", "pantry_movements", "shopping_list", "llm_usage",
                  "resource_samples", "programs", "program_runs", "finance_accounts",
                  "finance_transactions", "finance_budgets", "finance_holdings"):
        with database.get_connection() as conn:
            row = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
        assert row is not None, f"tabella mancante: {table}"


# ---------------------------------------------------------------------------
# Dispensa
# ---------------------------------------------------------------------------
def test_pantry_flow_and_confirmation(client, auth):
    owner = _owner("pantry")
    r = client.post(f"/api/pantry/items?owner_id={owner}", headers=auth, json={
        "name": "Latte", "quantity": 2, "unit": "pz", "category": "Alimentari",
        "min_threshold": 1, "expires_on": date.today().isoformat(),
    })
    assert r.status_code == 200, r.text
    item = r.json()["item"]
    assert item["quantity"] == 2 and item["low"] is False
    item_id = item["id"]

    # Aggiunta dello stesso articolo: unisce le quantità
    r = client.post(f"/api/pantry/items?owner_id={owner}", headers=auth, json={"name": "Latte", "quantity": 3, "unit": "pz"})
    assert r.json()["item"]["quantity"] == 5

    # Consumo NON confermato: nessuna modifica
    r = client.post(f"/api/pantry/items/{item_id}/consume?owner_id={owner}", headers=auth, json={"quantity": 4, "confirmed": False})
    assert r.status_code == 200
    assert r.json()["needs_confirmation"] is True
    items = client.get(f"/api/pantry/items?owner_id={owner}", headers=auth).json()["items"]
    assert items[0]["quantity"] == 5

    # Consumo confermato
    r = client.post(f"/api/pantry/items/{item_id}/consume?owner_id={owner}", headers=auth, json={"quantity": 4, "confirmed": True})
    assert r.status_code == 200
    items = client.get(f"/api/pantry/items?owner_id={owner}", headers=auth).json()["items"]
    assert items[0]["quantity"] == 1
    assert items[0]["low"] is True

    alerts = client.get(f"/api/pantry/alerts?owner_id={owner}&days=7", headers=auth).json()
    types = {a["type"] for a in alerts["alerts"]}
    assert "low_stock" in types and "expiring" in types

    r = client.post(f"/api/pantry/shopping/from-low?owner_id={owner}", headers=auth)
    assert r.status_code == 200
    shopping = client.get(f"/api/pantry/shopping?owner_id={owner}", headers=auth).json()["shopping_list"]
    assert any(s["name"] == "Latte" for s in shopping)

    r = client.post(f"/api/pantry/shopping?owner_id={owner}", headers=auth, json={"name": "Pane", "quantity": 1, "unit": "pz"})
    pane_id = r.json()["item"]["id"]
    r = client.patch(f"/api/pantry/shopping/{pane_id}?owner_id={owner}", headers=auth, json={"checked": True})
    assert r.json()["item"]["checked"] is True
    r = client.post(f"/api/pantry/shopping/clear-checked?owner_id={owner}", headers=auth)
    assert r.json()["removed"] >= 1

    # Bozza via /drafts/confirm
    r = client.post(f"/api/pantry/drafts/confirm?owner_id={owner}", headers=auth, json={"kind": "consume", "item_id": item_id, "quantity": 1, "confirmed": False})
    assert r.json()["needs_confirmation"] is True
    r = client.post(f"/api/pantry/drafts/confirm?owner_id={owner}", headers=auth, json={"kind": "consume", "item_id": item_id, "quantity": 1, "confirmed": True})
    assert r.json()["needs_confirmation"] is False
    overview = client.get(f"/api/pantry/overview?owner_id={owner}", headers=auth).json()
    assert overview["summary"]["out_of_stock"] >= 1


def test_pantry_tools_require_confirmation():
    from features.pantry import tools

    owner = _owner("pantry-tool")
    res = tools.handle_tool("pantry_add", {"name": "Uova", "quantity": 6, "unit": "pz"}, owner)
    assert "needs_confirmation" in res and '"needs_confirmation": true' in res
    from features.pantry import service
    assert service.list_items(owner) == []

    res = tools.handle_tool("pantry_add", {"name": "Uova", "quantity": 6, "unit": "pz", "confirmed": True}, owner)
    assert '"needs_confirmation": false' in res
    assert len(service.list_items(owner)) == 1
    low = tools.handle_tool("pantry_low_stock", {"days": 3}, owner)
    assert "alerts" in low
    assert tools.handle_tool("unknown_tool", {}, owner) is None


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
def test_stats_activity_and_resources(client, auth):
    owner = _owner("stats")
    r = client.get(f"/api/stats/activity?owner_id={owner}&days=30", headers=auth)
    assert r.status_code == 200
    data = r.json()
    assert data["range_days"] == 30
    assert len(data["by_day"]) == 30
    assert data["total_tokens"] == 0

    r = client.post(f"/api/stats/usage?owner_id={owner}", headers=auth, json={
        "model": "TestModel", "prompt_tokens": 100, "completion_tokens": 50, "duration_ms": 1200,
    })
    assert r.status_code == 200
    data = client.get(f"/api/stats/activity?owner_id={owner}&days=30", headers=auth).json()
    assert data["total_tokens"] == 150
    assert data["total_prompt_tokens"] == 100
    assert data["top_models"][0]["model"] == "TestModel"
    today = next(d for d in data["by_day"] if d["date"] == date.today().isoformat())
    assert today["tokens"] == 150

    r = client.get(f"/api/stats/resources?owner_id={owner}&hours=4", headers=auth)
    assert r.status_code == 200
    res = r.json()
    for key in ("cpu_pct", "ram_used_mb", "ram_total_mb", "disk_used_gb", "disk_total_gb",
                "gpu_used_mb", "gpu_total_mb", "gpu_temp_c", "gpu_util_pct", "created_at"):
        assert key in res["current"]
    assert res["current"]["ram_total_mb"] > 0
    assert res["current"]["disk_total_gb"] > 0
    assert res["history"]
    assert res["retention_days"] == 30


def test_resource_collector_prune():
    from features.stats import collector, repository as repo
    old_iso = "2000-01-01T00:00:00+00:00"
    repo.insert_resource_sample({"cpu_pct": 1, "ram_used_mb": 1, "ram_total_mb": 2, "disk_used_gb": 1, "disk_total_gb": 2,
                                 "gpu_used_mb": 0, "gpu_total_mb": 0, "gpu_temp_c": 0, "gpu_util_pct": 0, "created_at": old_iso})
    deleted = repo.prune_resource_samples("2001-01-01T00:00:00+00:00")
    assert deleted >= 1
    sample = collector.sample_once(cpu_interval=0)
    assert sample["ram_total_mb"] > 0
    assert sample["created_at"]


# ---------------------------------------------------------------------------
# Programmi
# ---------------------------------------------------------------------------
def test_programs_builtin_cli_approval_allowlist_and_timeout(client, auth):
    owner = _owner("programs")
    r = client.get(f"/api/programs/overview?owner_id={owner}", headers=auth)
    assert r.status_code == 200
    data = r.json()
    names = {p["name"] for p in data["programs"]}
    assert {"Spese — Expense Tracker", "Dispensa"} <= names
    assert "Finanze" not in names  # unificata nell'app Spese
    fin = next(p for p in data["programs"] if p["name"] == "Spese — Expense Tracker")
    assert fin["builtin"] is True

    # Non si possono modificare i builtin
    r = client.patch(f"/api/programs/{fin['id']}?owner_id={owner}", headers=auth, json={"name": "Hack"})
    assert r.status_code == 400
    r = client.delete(f"/api/programs/{fin['id']}?owner_id={owner}", headers=auth)
    assert r.status_code == 400

    exe = str(Path(sys.executable))
    r = client.post(f"/api/programs?owner_id={owner}", headers=auth, json={
        "name": "Echo test", "kind": "cli", "command": f'"{exe}"', "args": ["-c", "print('hello')"],
        "allowlist": [Path(exe).name], "requires_approval": True, "timeout_sec": 10,
    })
    assert r.status_code == 200, r.text
    prog = r.json()["program"]

    # Senza approvazione: non esegue
    r = client.post(f"/api/programs/{prog['id']}/run?owner_id={owner}", headers=auth, json={"approved": False})
    assert r.status_code == 200
    assert r.json()["needs_approval"] is True
    assert client.get(f"/api/programs/{prog['id']}/runs?owner_id={owner}", headers=auth).json()["runs"] == []

    # Con approvazione: esegue
    r = client.post(f"/api/programs/{prog['id']}/run?owner_id={owner}", headers=auth, json={"approved": True})
    body = r.json()
    assert body["ok"] is True and body["status"] == "ok"
    assert "hello" in body["run"]["stdout"]
    runs = client.get(f"/api/programs/{prog['id']}/runs?owner_id={owner}", headers=auth).json()["runs"]
    assert len(runs) == 1

    # Allowlist: comando non consentito
    r = client.post(f"/api/programs?owner_id={owner}", headers=auth, json={
        "name": "Bloccato", "kind": "cli", "command": f'"{exe}"', "args": ["-c", "print('no')"],
        "allowlist": ["git"], "requires_approval": False,
    })
    blocked_id = r.json()["program"]["id"]
    r = client.post(f"/api/programs/{blocked_id}/run?owner_id={owner}", headers=auth, json={"approved": True})
    assert r.json()["ok"] is False
    assert "allowlist" in r.json()["error"].lower()

    # Timeout
    r = client.post(f"/api/programs?owner_id={owner}", headers=auth, json={
        "name": "Lento", "kind": "cli", "command": f'"{exe}"', "args": ["-c", "import time; time.sleep(3)"],
        "allowlist": [Path(exe).name], "requires_approval": False, "timeout_sec": 1,
    })
    slow_id = r.json()["program"]["id"]
    r = client.post(f"/api/programs/{slow_id}/run?owner_id={owner}", headers=auth, json={"approved": True})
    assert r.json()["status"] == "timeout"

    # Validazione: CLI senza allowlist
    r = client.post(f"/api/programs?owner_id={owner}", headers=auth, json={"name": "NoList", "kind": "cli", "command": "python"})
    assert r.status_code == 400

    # Programma interno: non esegue comandi
    r = client.post(f"/api/programs/{fin['id']}/run?owner_id={owner}", headers=auth, json={"approved": True})
    assert r.json()["kind"] == "webapp"
    assert r.json()["target_url"] == "/apps/expense-tracker/"

    # Eliminazione
    r = client.delete(f"/api/programs/{prog['id']}?owner_id={owner}", headers=auth)
    assert r.status_code == 200


# ---------------------------------------------------------------------------
# Finanze
# ---------------------------------------------------------------------------
def test_finance_accounts_budgets_recurring_holdings(client, auth):
    owner = _owner("finance")
    period = date.today().strftime("%Y-%m")
    r = client.post(f"/api/finance/accounts?owner_id={owner}", headers=auth, json={"name": "Conto", "initial_balance": 100})
    assert r.status_code == 200
    account = r.json()["account"]

    cats = client.get(f"/api/finance/categories?owner_id={owner}", headers=auth).json()["categories"]
    food = next(c for c in cats if c["name"] == "Alimentari")
    salary = next(c for c in cats if c["name"] == "Stipendio")

    r = client.post(f"/api/finance/transactions?owner_id={owner}", headers=auth, json={
        "account_id": account["id"], "category_id": salary["id"], "amount": 1500, "description": "Stipendio", "date": date.today().isoformat(),
    })
    assert r.status_code == 200
    r = client.post(f"/api/finance/transactions?owner_id={owner}", headers=auth, json={
        "account_id": account["id"], "category_id": food["id"], "amount": -45.5, "description": "Spesa", "date": date.today().isoformat(),
    })
    assert r.status_code == 200
    r = client.post(f"/api/finance/transactions?owner_id={owner}", headers=auth, json={
        "account_id": account["id"], "amount": -10, "description": "Aperitivo", "date": date.today().isoformat(),
    })
    aperitivo_id = r.json()["transaction"]["id"]

    r = client.post(f"/api/finance/budgets?owner_id={owner}", headers=auth, json={"category_id": food["id"], "period": period, "amount_limit": 100})
    assert r.status_code == 200
    budget_id = r.json()["budget"]["id"]

    r = client.post(f"/api/finance/recurring?owner_id={owner}", headers=auth, json={
        "name": "Affitto", "account_id": account["id"], "category_id": "", "amount": 500,
        "frequency": "monthly", "day_of_month": 1, "next_date": date.today().isoformat(),
    })
    assert r.status_code == 200
    rec = r.json()["recurring"]
    r = client.post(f"/api/finance/recurring/{rec['id']}/post?owner_id={owner}", headers=auth)
    assert r.status_code == 200
    assert r.json()["transaction"]["amount"] == -500
    assert r.json()["recurring"]["next_date"] != rec["next_date"]

    r = client.post(f"/api/finance/holdings?owner_id={owner}", headers=auth, json={
        "name": "ETF World", "ticker": "SWDA", "quantity": 2, "avg_price": 80, "current_price": 100,
    })
    assert r.status_code == 200
    holding_id = r.json()["holding"]["id"]

    overview = client.get(f"/api/finance/overview?owner_id={owner}&period={period}", headers=auth).json()
    assert overview["summary"]["income"] == 1500
    assert overview["summary"]["expenses"] == pytest.approx(555.5)
    assert overview["summary"]["balance_total"] == pytest.approx(100 + 1500 - 45.5 - 10 - 500)
    assert overview["accounts"][0]["balance"] == pytest.approx(overview["summary"]["balance_total"])
    budget = next(b for b in overview["budgets"] if b["id"] == budget_id)
    assert budget["spent"] == pytest.approx(45.5)
    assert budget["pct"] == pytest.approx(45.5)
    assert overview["portfolio"]["value"] == 200
    assert overview["portfolio"]["pnl"] == 40
    assert len(overview["trend"]) == 6

    # Modifica ed eliminazione
    r = client.patch(f"/api/finance/transactions/{aperitivo_id}?owner_id={owner}", headers=auth, json={"amount": -12})
    assert r.json()["transaction"]["amount"] == -12
    r = client.patch(f"/api/finance/holdings/{holding_id}?owner_id={owner}", headers=auth, json={"current_price": 110})
    assert r.json()["holding"]["current_price"] == 110
    r = client.delete(f"/api/finance/transactions/{aperitivo_id}?owner_id={owner}", headers=auth)
    assert r.status_code == 200
    r = client.delete(f"/api/finance/budgets/{budget_id}?owner_id={owner}", headers=auth)
    assert r.status_code == 200


def test_finance_csv_import_preview_and_dedupe(client, auth):
    owner = _owner("finance-csv")
    account = client.post(f"/api/finance/accounts?owner_id={owner}", headers=auth, json={"name": "Banca"}).json()["account"]
    csv_text = (
        "Data;Descrizione;Importo\n"
        f"{date.today().strftime('%d/%m/%Y')};Supermercato;-12,50\n"
        f"{date.today().strftime('%d/%m/%Y')};Rimborso;+30,00\n"
        "data-storta;Riga rotta;abc\n"
    )
    preview = client.post("/api/finance/import/preview", headers=auth, json={"csv_text": csv_text}).json()
    assert preview["delimiter"] == ";"
    assert preview["suggested_mapping"]["date"] == "Data"
    assert preview["suggested_mapping"]["amount"] == "Importo"
    assert len(preview["rows"]) == 3

    r = client.post(f"/api/finance/import?owner_id={owner}", headers=auth, json={"account_id": account["id"], "csv_text": csv_text})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["imported"] == 2 and body["skipped"] == 1

    txs = client.get(f"/api/finance/transactions?owner_id={owner}", headers=auth).json()["transactions"]
    assert {t["amount"] for t in txs} == {-12.5, 30.0}

    # Re-import: duplicati ignorati
    r = client.post(f"/api/finance/import?owner_id={owner}", headers=auth, json={"account_id": account["id"], "csv_text": csv_text})
    assert r.json()["imported"] == 0 and r.json()["skipped"] == 3

    # Import con mappatura esplicita ed inversione segni
    csv2 = "Quando;Che cosa;Valore\n15/01/2026;Bar;5,00\n"
    r = client.post(f"/api/finance/import?owner_id={owner}", headers=auth, json={
        "account_id": account["id"], "csv_text": csv2, "invert_amounts": True,
        "mapping": {"date": "Quando", "amount": "Valore", "description": "Che cosa"},
    })
    assert r.json()["imported"] == 1
    txs = client.get(f"/api/finance/transactions?owner_id={owner}&search=Bar", headers=auth).json()["transactions"]
    assert txs[0]["amount"] == -5.0

    # CSV senza colonne obbligatorie
    r = client.post(f"/api/finance/import?owner_id={owner}", headers=auth, json={"account_id": account["id"], "csv_text": "a,b\n1,2\n"})
    assert r.status_code == 400


# ---------------------------------------------------------------------------
# Strumenti agente e scheduler
# ---------------------------------------------------------------------------
def test_pantry_tools_and_digest_registered():
    import pc_agent_catalog
    names = {t["function"]["name"] for t in pc_agent_catalog.AGENT_TOOLS}
    assert {"pantry_list", "pantry_add", "pantry_consume", "pantry_update", "pantry_low_stock", "shopping_add"} <= names
    import agent_runner
    assert "pantry_list" in agent_runner.SAFE_TOOL_ALLOWLIST
    assert "pantry_add" not in agent_runner.SAFE_TOOL_ALLOWLIST
    import agent_scheduler
    assert hasattr(agent_scheduler, "maybe_pantry_digest")
