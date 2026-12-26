"""Test stato app interne + strumenti agente per Expense Tracker."""
from __future__ import annotations

import pytest
pytest.importorskip("features.apps", reason="OmniLocal Pro module required")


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


# --- OL-02: revisione monotona e prevenzione sovrascritture ---


def test_revision_conflict_between_two_clients(client, auth):
    owner = _owner("ol02-conflict")
    # Stato iniziale assente -> revision 0
    r0 = client.get(f"/api/apps/expense-tracker/state?owner_id={owner}", headers=auth)
    assert r0.status_code == 200
    assert r0.json()["state"] is None
    assert r0.json()["revision"] == 0

    # Creazione iniziale (revision 0 -> 1)
    base = _sample_state()
    r1 = client.put(
        f"/api/apps/expense-tracker/state?owner_id={owner}",
        headers=auth,
        json={"state": base, "expected_revision": 0},
    )
    assert r1.status_code == 200, r1.text
    assert r1.json()["revision"] == 1

    # Client A e Client B leggono entrambi revision 1
    state_a = json.loads(json.dumps(base))
    state_a["state"]["transactions"].append(
        {"id": "a1", "date": "2026-12-10", "description": "Farmacia", "amount": -18.5, "currency": "EUR", "category": "groceries", "account": "Revolut"}
    )
    state_b = json.loads(json.dumps(base))
    state_b["state"]["budgets"][0]["monthlyLimit"] = 250.0

    # A salva per primo -> avanza a revision 2
    ra = client.put(
        f"/api/apps/expense-tracker/state?owner_id={owner}",
        headers=auth,
        json={"state": state_a, "expected_revision": 1},
    )
    assert ra.status_code == 200, ra.text
    assert ra.json()["revision"] == 2

    # B invia con revisione obsoleta 1 -> 409 con stato e revisione correnti
    rb = client.put(
        f"/api/apps/expense-tracker/state?owner_id={owner}",
        headers=auth,
        json={"state": state_b, "expected_revision": 1},
    )
    assert rb.status_code == 409, rb.text
    body = rb.json()
    assert body["code"] == "revision_conflict"
    assert body["expected_revision"] == 1
    assert body["current_revision"] == 2
    assert any(t["id"] == "a1" for t in body["current_state"]["state"]["transactions"])

    # Lo stato remoto resta quello di A, non sovrascritto da B
    r_after = client.get(f"/api/apps/expense-tracker/state?owner_id={owner}", headers=auth).json()
    assert r_after["revision"] == 2
    assert any(t["id"] == "a1" for t in r_after["state"]["state"]["transactions"])
    assert r_after["state"]["state"]["budgets"][0]["monthlyLimit"] == 100.0


def test_concurrent_creation_and_profile_isolation(client, auth):
    owner1 = _owner("ol02-create-1")
    owner2 = _owner("ol02-create-2")

    # Creazione contemporanea sullo stesso profilo: solo il primo riesce
    r1 = client.put(
        f"/api/apps/expense-tracker/state?owner_id={owner1}",
        headers=auth,
        json={"state": {"v": "first"}, "expected_revision": 0},
    )
    assert r1.status_code == 200
    assert r1.json()["revision"] == 1

    r2 = client.put(
        f"/api/apps/expense-tracker/state?owner_id={owner1}",
        headers=auth,
        json={"state": {"v": "second"}, "expected_revision": 0},
    )
    assert r2.status_code == 409
    assert r2.json()["current_revision"] == 1
    assert r2.json()["current_state"] == {"v": "first"}

    # Profilo separato ha revisione indipendente
    r_other = client.put(
        f"/api/apps/expense-tracker/state?owner_id={owner2}",
        headers=auth,
        json={"state": {"v": "other-profile"}, "expected_revision": 0},
    )
    assert r_other.status_code == 200
    assert r_other.json()["revision"] == 1

    # Compatibilità client legacy (senza expected_revision): incrementa comunque revision
    r_legacy = client.put(
        f"/api/apps/expense-tracker/state?owner_id={owner1}",
        headers=auth,
        json={"state": {"v": "legacy"}},
    )
    assert r_legacy.status_code == 200
    assert r_legacy.json()["revision"] == 2


def test_migration_from_old_db_without_revision_column(tmp_path):
    """Simula il ripristino di un vecchio DB senza colonna revision."""
    import sqlite3
    from migrations import apply_migrations

    db_file = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_file))
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE schema_migrations (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL);
        CREATE TABLE app_states (
            owner_id TEXT NOT NULL DEFAULT 'default',
            app_id TEXT NOT NULL,
            state_json TEXT NOT NULL DEFAULT '{}',
            updated_at TEXT NOT NULL,
            PRIMARY KEY (owner_id, app_id)
        );
        INSERT INTO schema_migrations (version, applied_at) VALUES
            ('001_personal_os', '2026-01-01T00:00:00Z'),
            ('002_finance_ai', '2026-01-01T00:00:00Z'),
            ('003_program_webapp', '2026-01-01T00:00:00Z'),
            ('004_app_states', '2026-01-01T00:00:00Z'),
            ('005_personal_training', '2026-01-01T00:00:00Z');
        INSERT INTO app_states (owner_id, app_id, state_json, updated_at)
        VALUES ('default', 'expense-tracker', '{"legacy": true}', '2026-01-01T00:00:00Z');
        """
    )
    conn.commit()

    applied = apply_migrations(conn)
    assert "006_app_state_revision" in applied
    row = conn.execute(
        "SELECT state_json, revision FROM app_states WHERE owner_id='default' AND app_id='expense-tracker'"
    ).fetchone()
    assert row["revision"] == 1
    assert json.loads(row["state_json"]) == {"legacy": True}
    conn.close()


# --- OL-13: limite in byte UTF-8 reali ---


def test_state_byte_limit_ascii_accents_and_emoji(client, auth, monkeypatch):
    from features.apps import service as apps_service

    owner = _owner("ol13-bytes")
    # Stato iniziale valido
    seed = client.put(
        f"/api/apps/expense-tracker/state?owner_id={owner}",
        headers=auth,
        json={"state": {"k": "ok"}, "expected_revision": 0},
    )
    assert seed.status_code == 200
    rev = seed.json()["revision"]

    # Soglia ridotta a 40 byte UTF-8
    monkeypatch.setattr(apps_service, "MAX_STATE_BYTES", 40)

    # 1. ASCII esattamente a 40 byte: '{"t": "' (7) + 31*'a' + '"}' (2) = 40 byte
    ascii_exact = {"t": "a" * 31}
    assert len(apps_service.serialize_state(ascii_exact).encode("utf-8")) == 40
    r = client.put(
        f"/api/apps/expense-tracker/state?owner_id={owner}",
        headers=auth,
        json={"state": ascii_exact, "expected_revision": rev},
    )
    assert r.status_code == 200, r.text
    rev = r.json()["revision"]

    # ASCII a 41 byte -> 413, stato precedente invariato
    ascii_over = {"t": "a" * 32}
    assert len(apps_service.serialize_state(ascii_over).encode("utf-8")) == 41
    r = client.put(
        f"/api/apps/expense-tracker/state?owner_id={owner}",
        headers=auth,
        json={"state": ascii_over, "expected_revision": rev},
    )
    assert r.status_code == 413, r.text
    assert r.json()["code"] == "state_too_large"
    assert r.json()["size_bytes"] == 41
    assert r.json()["max_bytes"] == 40

    # 2. Accenti (2 byte ciascuno): 16*'à' = 32 byte + 9 overhead = 41 byte, ma solo 25 caratteri!
    accent_over = {"t": "à" * 16}
    assert len(apps_service.serialize_state(accent_over)) == 25
    assert len(apps_service.serialize_state(accent_over).encode("utf-8")) == 41
    r = client.put(
        f"/api/apps/expense-tracker/state?owner_id={owner}",
        headers=auth,
        json={"state": accent_over, "expected_revision": rev},
    )
    assert r.status_code == 413, r.text
    assert r.json()["size_bytes"] == 41

    # 15*'à' = 30 byte + 9 overhead = 39 byte -> accettato
    accent_ok = {"t": "à" * 15}
    assert len(apps_service.serialize_state(accent_ok).encode("utf-8")) == 39
    r = client.put(
        f"/api/apps/expense-tracker/state?owner_id={owner}",
        headers=auth,
        json={"state": accent_ok, "expected_revision": rev},
    )
    assert r.status_code == 200, r.text
    rev = r.json()["revision"]

    # 3. Emoji (4 byte ciascuna): 8*'🍕' = 32 byte + 9 overhead = 41 byte, ma solo 17 caratteri!
    emoji_over = {"t": "🍕" * 8}
    assert len(apps_service.serialize_state(emoji_over)) == 17
    assert len(apps_service.serialize_state(emoji_over).encode("utf-8")) == 41
    r = client.put(
        f"/api/apps/expense-tracker/state?owner_id={owner}",
        headers=auth,
        json={"state": emoji_over, "expected_revision": rev},
    )
    assert r.status_code == 413, r.text
    assert r.json()["size_bytes"] == 41

    # Stato remoto rimasto invariato (accent_ok, stessa revisione)
    final_row = client.get(f"/api/apps/expense-tracker/state?owner_id={owner}", headers=auth).json()
    assert final_row["revision"] == rev
    assert final_row["state"] == accent_ok


# --- P1-7: validazione identificativi e policy di isolamento stato ---


def test_state_owner_and_app_id_validation_rejects_malformed_values(client, auth):
    bad_owners = ["", "..", "../etc", "bad/id", "bad id", "a" * 65, "café", "user..name"]
    for owner in bad_owners:
        r_get = client.get("/api/apps/expense-tracker/state", params={"owner_id": owner}, headers=auth)
        assert r_get.status_code == 400, (owner, r_get.text)
        assert "owner_id" in r_get.json()["detail"]
        r_put = client.put(
            "/api/apps/expense-tracker/state",
            params={"owner_id": owner},
            headers=auth,
            json={"state": {"x": 1}},
        )
        assert r_put.status_code == 400, (owner, r_put.text)
        assert "owner_id" in r_put.json()["detail"]

        r_summary = client.get(
            "/api/apps/expense-tracker/summary",
            params={"owner_id": owner},
            headers=auth,
        )
        assert r_summary.status_code == 400, (owner, r_summary.text)

    for app_id in ["bad..id", "bad id", "a" * 129]:
        r_get = client.get(
            f"/api/apps/{app_id}/state",
            params={"owner_id": "default"},
            headers=auth,
        )
        assert r_get.status_code == 400, (app_id, r_get.text)
        assert "app_id" in r_get.json()["detail"]

    # Formati legittimi (email-like, punti, underscore, trattini) restano accettati.
    good_owner = "user.name_1@example-local"
    r = client.put(
        "/api/apps/expense-tracker/state",
        params={"owner_id": good_owner},
        headers=auth,
        json={"state": {"ok": True}},
    )
    assert r.status_code == 200, r.text
    r = client.get(
        "/api/apps/expense-tracker/state",
        params={"owner_id": good_owner},
        headers=auth,
    )
    assert r.status_code == 200, r.text
    assert r.json()["state"] == {"ok": True}


def test_state_owner_policy_same_token_and_no_scope_bypass(client, auth):
    """Policy P1-7: un solo utente fidato, token unico.

    Con lo stesso token è possibile leggere/scrivere più `owner_id` (non è
    autenticazione per-owner), ma ogni owner resta una partizione separata e
    nessun header/parametro può leggere lo stato di un altro owner oltre a
    quello dichiarato nella richiesta.
    """
    owner1 = _owner("policy-1")
    owner2 = _owner("policy-2")

    r = client.put(
        "/api/apps/expense-tracker/state",
        params={"owner_id": owner1},
        headers=auth,
        json={"state": {"owner": "one"}, "expected_revision": 0},
    )
    assert r.status_code == 200, r.text
    r2 = client.put(
        "/api/apps/expense-tracker/state",
        params={"owner_id": owner2},
        headers=auth,
        json={"state": {"owner": "two"}, "expected_revision": 0},
    )
    assert r2.status_code == 200, r2.text

    # Un header forgiato non cambia la partizione: vince solo owner_id in query.
    got1 = client.get(
        "/api/apps/expense-tracker/state",
        params={"owner_id": owner1},
        headers={**auth, "X-Owner-Id": owner2},
    )
    got2 = client.get(
        "/api/apps/expense-tracker/state",
        params={"owner_id": owner2},
        headers={**auth, "X-Owner-Id": owner1},
    )
    assert got1.status_code == 200 and got1.json()["state"] == {"owner": "one"}
    assert got2.status_code == 200 and got2.json()["state"] == {"owner": "two"}

    # Scrivere owner2 non tocca owner1 né la sua revisione.
    rev1 = got1.json()["revision"]
    upd = client.put(
        "/api/apps/expense-tracker/state",
        params={"owner_id": owner2},
        headers=auth,
        json={"state": {"owner": "two-updated"}, "expected_revision": got2.json()["revision"]},
    )
    assert upd.status_code == 200, upd.text
    got1_after = client.get(
        "/api/apps/expense-tracker/state",
        params={"owner_id": owner1},
        headers=auth,
    )
    assert got1_after.status_code == 200
    assert got1_after.json()["state"] == {"owner": "one"}
    assert got1_after.json()["revision"] == rev1

    # Senza token o con token errato lo stato non è raggiungibile (401).
    no_auth = client.get(
        "/api/apps/expense-tracker/state",
        params={"owner_id": owner1},
    )
    assert no_auth.status_code == 401
    wrong_auth = client.get(
        "/api/apps/expense-tracker/state",
        params={"owner_id": owner1},
        headers={"X-OmniLocal-Token": "wrong-token"},
    )
    assert wrong_auth.status_code == 401

