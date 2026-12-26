"""Test Finanze: import estratti conto, auto-categorizzazione, regole e AI."""
from __future__ import annotations

import pytest
pytest.importorskip("features.finance", reason="OmniLocal Pro module required")


import uuid

import pytest


def _owner(prefix: str) -> str:
    return f"test-{prefix}-{uuid.uuid4().hex[:8]}"


REVOLUT_CSV = """Type,Product,Started Date,Completed Date,Description,Amount,Fee,Currency,State,Balance
CARD_PAYMENT,Current,2024-03-01 10:00:00,2024-03-01 10:00:05,Esselunga,-52.30,0.00,EUR,COMPLETED,947.70
TOPUP,Current,2024-03-02 09:00:00,2024-03-02 09:00:05,Stipendio Marzo,2100.00,0.00,EUR,COMPLETED,3047.70
CARD_PAYMENT,Current,2024-03-03 20:00:00,2024-03-03 20:00:05,Netflix,-12.99,0.00,EUR,COMPLETED,3034.71
CARD_PAYMENT,Current,2024-03-04 11:00:00,2024-03-04 11:00:05,Farmacia Comunale,-9.80,0.00,EUR,COMPLETED,3024.91
CARD_PAYMENT,Current,2024-03-05 12:00:00,2024-03-05 12:00:05,Mercante Sconosciuto XYZ,-1.00,0.00,EUR,COMPLETED,3023.91
CARD_PAYMENT,Current,2024-03-06 12:00:00,2024-03-06 12:00:05,Acquisto annullato,-5.00,0.00,EUR,REVERTED,3023.91
"""

GENERIC_CSV = """Data;Descrizione;Dare;Avere
01/03/2024;Bonifico affitto marzo;800,00;
05/03/2024;Accredito stipendio;;2000,00
07/03/2024;bar centrale;4,50;
"""


def _account(client, auth, owner: str, name: str = "Conto test") -> str:
    r = client.post(f"/api/finance/accounts?owner_id={owner}", headers=auth, json={"name": name})
    assert r.status_code == 200, r.text
    return r.json()["account"]["id"]


def _cats(client, auth, owner: str) -> dict:
    r = client.get(f"/api/finance/categories?owner_id={owner}", headers=auth)
    assert r.status_code == 200
    return {c["name"]: c for c in r.json()["categories"]}


def test_revolut_preview_analyze_and_import(client, auth):
    owner = _owner("fin-revolut")
    account_id = _account(client, auth, owner)
    cats = _cats(client, auth, owner)
    assert "keywords" in cats["Alimentari"]

    # Preview: formato riconosciuto e mappatura automatica
    r = client.post(f"/api/finance/import/preview?owner_id={owner}", headers=auth, json={"csv_text": REVOLUT_CSV})
    assert r.status_code == 200, r.text
    prev = r.json()
    assert prev["format"] == "revolut"
    assert prev["suggested_mapping"]["date"] == "Started Date"
    assert prev["suggested_mapping"]["amount"] == "Amount"

    # Analisi senza AI: regole a parole chiave
    r = client.post(f"/api/finance/import/analyze?owner_id={owner}", headers=auth,
                    json={"csv_text": REVOLUT_CSV, "suggested_mapping": {}, "use_ai": False})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["format"] == "revolut"
    assert data["summary"]["total_rows"] == 6
    rows = {r["description"]: r for r in data["rows"] if not r["error"]}
    assert rows["Esselunga"]["category_name"] == "Alimentari"
    assert rows["Esselunga"]["source"] == "rule"
    assert rows["Stipendio Marzo"]["category_name"] == "Stipendio"
    assert rows["Netflix"]["category_name"] == "Abbonamenti"
    assert rows["Farmacia Comunale"]["category_name"] == "Salute"
    assert rows["Mercante Sconosciuto XYZ"]["category_id"] == ""
    assert any(r["error"] for r in data["rows"])  # riga REVERTED

    # Import con assegnazione rivista per la riga incerta (indice 4)
    unknown_row = next(r for r in data["rows"] if r["description"] == "Mercante Sconosciuto XYZ")
    r = client.post(f"/api/finance/import?owner_id={owner}", headers=auth, json={
        "account_id": account_id, "csv_text": REVOLUT_CSV,
        "assignments": {str(unknown_row["index"]): cats["Svago"]["id"]},
    })
    assert r.status_code == 200, r.text
    result = r.json()
    assert result["imported"] == 5 and result["skipped"] == 1
    assert result["categorized"] == 5

    txs = client.get(f"/api/finance/transactions?owner_id={owner}", headers=auth).json()["transactions"]
    by_desc = {t["description"]: t for t in txs}
    assert by_desc["Esselunga"]["category_id"] == cats["Alimentari"]["id"]
    assert by_desc["Esselunga"]["category_source"] == "rule"
    assert by_desc["Esselunga"]["category_locked"] == 0
    assert by_desc["Mercante Sconosciuto XYZ"]["category_id"] == cats["Svago"]["id"]
    assert by_desc["Mercante Sconosciuto XYZ"]["category_source"] == "manual"
    assert by_desc["Mercante Sconosciuto XYZ"]["category_locked"] == 1
    assert abs(by_desc["Esselunga"]["amount"] + 52.30) < 0.001

    # Re-import: deduplicazione
    r = client.post(f"/api/finance/import?owner_id={owner}", headers=auth, json={
        "account_id": account_id, "csv_text": REVOLUT_CSV,
    })
    assert r.json()["imported"] == 0 and r.json()["skipped"] == 6


def test_generic_debit_credit_and_manual_lock(client, auth):
    owner = _owner("fin-generic")
    account_id = _account(client, auth, owner)
    cats = _cats(client, auth, owner)

    r = client.post(f"/api/finance/import/preview?owner_id={owner}", headers=auth, json={"csv_text": GENERIC_CSV})
    prev = r.json()
    assert prev["format"] == "generic"
    assert prev["suggested_mapping"]["debit"] == "Dare"
    assert prev["suggested_mapping"]["credit"] == "Avere"

    r = client.post(f"/api/finance/import?owner_id={owner}", headers=auth, json={
        "account_id": account_id, "csv_text": GENERIC_CSV,
    })
    assert r.status_code == 200, r.text
    assert r.json()["imported"] == 3
    txs = {t["description"]: t for t in
           client.get(f"/api/finance/transactions?owner_id={owner}", headers=auth).json()["transactions"]}
    assert txs["Bonifico affitto marzo"]["amount"] == -800.0
    assert txs["Bonifico affitto marzo"]["category_id"] == cats["Casa"]["id"]
    assert txs["Accredito stipendio"]["amount"] == 2000.0
    assert txs["Accredito stipendio"]["category_id"] == cats["Stipendio"]["id"]
    assert txs["bar centrale"]["category_id"] == cats["Svago"]["id"]

    # Modifica manuale della categoria: resta bloccata
    tx_id = txs["bar centrale"]["id"]
    r = client.patch(f"/api/finance/transactions/{tx_id}?owner_id={owner}", headers=auth,
                     json={"category_id": cats["Altro"]["id"]})
    assert r.status_code == 200, r.text
    tx = r.json()["transaction"]
    assert tx["category_id"] == cats["Altro"]["id"]
    assert tx["category_locked"] == 1
    assert tx["category_source"] == "manual"


def test_category_keywords_patch_and_create(client, auth):
    owner = _owner("fin-rules")
    cats = _cats(client, auth, owner)
    r = client.patch(f"/api/finance/categories/{cats['Alimentari']['id']}?owner_id={owner}",
                     headers=auth, json={"keywords": "mercato, bottega"})
    assert r.status_code == 200, r.text
    assert r.json()["category"]["keywords"] == "mercato, bottega"

    r = client.post(f"/api/finance/categories?owner_id={owner}", headers=auth, json={
        "name": "Viaggi", "kind": "expense", "color": "#0ea5e9", "keywords": "aereo, crociera, traghetto",
    })
    assert r.status_code == 200, r.text
    assert r.json()["category"]["keywords"] == "aereo, crociera, traghetto"

    from features.finance import service
    updated = client.get(f"/api/finance/categories?owner_id={owner}", headers=auth).json()["categories"]
    cid, src = service.categorize_description("Bottega del paese", -12.0, updated)
    assert cid == cats["Alimentari"]["id"] and src == "rule"
    cid, _ = service.categorize_description("Prenotazione Crociera", -200.0, updated)
    assert cid == r.json()["category"]["id"]


def test_analyze_uses_ai_for_unknown_merchant(client, auth, monkeypatch):
    owner = _owner("fin-ai")
    _account(client, auth, owner)
    cats = _cats(client, auth, owner)

    def fake_ai(items, categories):
        assert items and items[0]["key"] == "m0"
        return {"m0": cats["Svago"]["id"]}, ""

    from features.finance import service
    monkeypatch.setattr(service, "_ai_categorize_merchants", fake_ai)

    r = client.post(f"/api/finance/import/analyze?owner_id={owner}", headers=auth, json={
        "csv_text": REVOLUT_CSV, "use_ai": True,
    })
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["ai_used"] is True
    row = next(r for r in data["rows"] if r["description"] == "Mercante Sconosciuto XYZ")
    assert row["category_id"] == cats["Svago"]["id"]
    assert row["source"] == "ai"
    assert data["summary"]["by_ai"] == 1

    # Se l'AI non risponde, l'analisi resta valida con le sole regole
    monkeypatch.setattr(service, "_ai_categorize_merchants", lambda items, categories: ({}, "offline"))
    r = client.post(f"/api/finance/import/analyze?owner_id={owner}", headers=auth, json={
        "csv_text": REVOLUT_CSV, "use_ai": True,
    })
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["ai_used"] is False and data["ai_error"]
    assert data["summary"]["uncategorized"] == 1
