"""Test stato app interne + strumenti agente per Expense Tracker."""
from __future__ import annotations

import json
import uuid
from datetime import date


def _owner(prefix: str) -> str:
    return f"test-{prefix}-{uuid.uuid4().hex[:8]}"


def _sample_state() -> dict:
    month = date.today().isoformat()[:7]
    return {
        "state": {
            "transactions": [
                {"id": "1", "date": f"{month}-02", "description": "Stipendio", "amount": 2000.0, "currency": "EUR", "category": "income", "account": "Revolut"},
                {"id": "2", "date": f"{month}-03", "description": "Esselunga", "amount": -52.30, "currency": "EUR", "category": "groceries", "account": "Revolut"},
                {"id": "3", "date": f"{month}-05", "description": "Netflix", "amount": -12.99, "currency": "EUR", "category": "subscriptions", "account": "Revolut"},
                {"id": "4", "date": f"{month}-06", "description": "Esselunga", "amount": -20.00, "currency": "EUR", "category": "groceries", "account": "Revolut"},
                {"id": "5", "date": f"{month}-07", "description": "Trasferimento conto", "amount": -500.00, "currency": "EUR", "category": "transfer", "account": "Revolut"},
            ],
            "categories": [
                {"id": "income", "name": "Entrate", "keywords": []},
                {"id": "groceries", "name": "Spesa / Alimentari", "keywords": ["esselunga"]},
                {"id": "subscriptions", "name": "Abbonamenti", "keywords": ["netflix"]},
                {"id": "transfer", "name": "Trasferimento", "keywords": []},
            ],
            "budgets": [
                {"categoryId": "groceries", "monthlyLimit": 100.0},
                {"categoryId": "subscriptions", "monthlyLimit": 10.0},
            ],
            "investments": [
                {"broker": "degiro", "date": f"{month}-01", "type": "buy", "product": "ETF World", "isin": "IE00TEST", "quantity": 2, "amountEur": -200.0},
                {"broker": "degiro", "date": f"{month}-04", "type": "dividend", "product": "ETF World", "isin": "IE00TEST", "quantity": 0, "amountEur": 3.5},
                {"broker": "degiro", "date": f"{month}-05", "type": "fee", "product": "", "isin": "", "quantity": 0, "amountEur": -1.0},
            ],
            "accountBalances": {"Revolut": 1414.71},
        },
        "version": 1,
    }


def test_state_put_get_and_summary(client, auth):
    owner = _owner("apps")
    state = _sample_state()
    r = client.put(f"/api/apps/expense-tracker/state?owner_id={owner}", headers=auth, json={"state": state})
    assert r.status_code == 200, r.text
    assert r.json()["state"]["version"] == 1

    r = client.get(f"/api/apps/expense-tracker/state?owner_id={owner}", headers=auth)
    assert r.status_code == 200
    assert r.json()["state"]["state"]["transactions"][0]["description"] == "Stipendio"

    r = client.get(f"/api/apps/expense-tracker/summary?owner_id={owner}&period=current", headers=auth)
    assert r.status_code == 200, r.text
    summary = r.json()
    assert summary["has_data"] is True
    s = summary["summary"]
    # Il trasferimento è escluso da entrate/spese
    assert s["income"] == 2000.0
    assert s["expenses"] == 85.29
    assert s["net"] == 1914.71
    cats = {c["category_id"]: c["spent"] for c in s["by_category"]}
    assert cats["groceries"] == 72.3
    assert cats["subscriptions"] == 12.99
    budgets = {b["category_id"]: b for b in s["budgets"]}
    assert budgets["groceries"]["remaining"] == 27.7
    assert budgets["subscriptions"]["over_budget"] is True
    assert s["accounts"][0]["balance"] == 1414.71
    assert summary["investments"]["positions"][0]["quantity"] == 2
    assert summary["investments"]["dividends_eur"] == 3.5
    assert summary["monthly_last_6"][-1]["month"] == date.today().isoformat()[:7]


def test_summary_empty_and_tools(client, auth):
    owner = _owner("apps-empty")
    r = client.get(f"/api/apps/expense-tracker/summary?owner_id={owner}", headers=auth)
    assert r.status_code == 200
    assert r.json()["has_data"] is False

    client.put(f"/api/apps/expense-tracker/state?owner_id={owner}", headers=auth, json={"state": _sample_state()})

    from features.apps import tools
    res = json.loads(tools.handle_tool("expense_tracker_summary", {"period": "current", "recent_limit": 2}, owner))
    assert res["has_data"] is True
    assert len(res["recent_transactions"]) == 2

    res = json.loads(tools.handle_tool(
        "expense_tracker_search_transactions",
        {"query": "esselunga", "min_amount": 30, "limit": 10},
        owner,
    ))
    assert res["matching_total"] == 1
    assert res["transactions"][0]["description"] == "Esselunga"
    assert res["transactions"][0]["category"] == "Spesa / Alimentari"

    assert tools.handle_tool("unknown_tool", {}, owner) is None
