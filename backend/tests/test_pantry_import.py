"""Test import dispensa da foto/comando vocale: bozze senza scrittura, conferma esplicita."""
from __future__ import annotations

import pytest
pytest.importorskip("features.pantry", reason="OmniLocal Pro module required")


import uuid

from features.pantry import ingest


def _owner(tag: str) -> str:
    return f"test-pantry-import-{tag}-{uuid.uuid4().hex[:8]}"


def test_normalize_items_from_llm_json():
    raw = {"items": [
        {"name": "Latte intero", "quantity": "1,5", "unit": "lt", "category": "latticini", "expires_on": "20/12/2026"},
        {"name": "Pasta", "quantity": 2, "unit": "confezioni", "category": "dispensa", "expires_on": ""},
        {"name": "", "quantity": 1},
    ]}
    items = ingest._normalize_items(raw)
    assert len(items) == 2
    assert items[0] == {"name": "Latte intero", "quantity": 1.5, "unit": "L", "category": "Latticini", "expires_on": "2026-12-20"}
    assert items[1]["unit"] == "conf" and items[1]["expires_on"] == "" and items[1]["category"] == "Dispensa"


def test_import_photo_returns_drafts_without_writing(client, auth, monkeypatch):
    owner = _owner("photo")
    monkeypatch.setattr(ingest, "extract_items_from_photo", lambda data_url, hint="": [
        {"name": "Yogurt greco", "quantity": 2, "unit": "pz", "category": "Latticini", "expires_on": ""},
    ])
    fake_img = "data:image/jpeg;base64," + "A" * 64
    r = client.post(f"/api/pantry/import/photo?owner_id={owner}", headers=auth, json={"image_data_url": fake_img})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["needs_confirmation"] is True
    assert body["items"][0]["name"] == "Yogurt greco"
    assert body["items"][0]["existing"] is False
    # nessuna scrittura
    items = client.get(f"/api/pantry/items?owner_id={owner}", headers=auth).json()["items"]
    assert items == []


def test_import_text_requires_explicit_confirm(client, auth, monkeypatch):
    owner = _owner("voice")
    monkeypatch.setattr(ingest, "extract_items_from_text", lambda text: [
        {"name": "Pasta", "quantity": 2, "unit": "conf", "category": "Dispensa", "expires_on": ""},
    ])
    r = client.post(f"/api/pantry/import/text?owner_id={owner}", headers=auth, json={"text": "aggiungi due confezioni di pasta"})
    assert r.status_code == 200, r.text
    assert r.json()["items"][0]["existing"] is False

    # senza confirmed=true non scrive
    bad = client.post(f"/api/pantry/import/confirm?owner_id={owner}", headers=auth, json={
        "items": [{"name": "Pasta", "quantity": 2, "unit": "conf", "category": "Dispensa"}],
        "source": "voice",
    })
    assert bad.status_code == 400
    items = client.get(f"/api/pantry/items?owner_id={owner}", headers=auth).json()["items"]
    assert items == []

    ok = client.post(f"/api/pantry/import/confirm?owner_id={owner}", headers=auth, json={
        "items": [{"name": "Pasta", "quantity": 2, "unit": "conf", "category": "Dispensa"}],
        "source": "voice", "confirmed": True,
    })
    assert ok.status_code == 200, ok.text
    assert ok.json()["count"] == 1
    items = client.get(f"/api/pantry/items?owner_id={owner}", headers=auth).json()["items"]
    assert len(items) == 1 and items[0]["name"] == "Pasta" and items[0]["quantity"] == 2


def test_import_confirm_merges_existing(client, auth):
    owner = _owner("merge")
    client.post(f"/api/pantry/items?owner_id={owner}", headers=auth, json={"name": "Riso", "quantity": 1, "unit": "kg"})
    r = client.post(f"/api/pantry/import/confirm?owner_id={owner}", headers=auth, json={
        "items": [{"name": "Riso", "quantity": 2, "unit": "kg", "category": "Dispensa"}],
        "source": "photo", "confirmed": True,
    })
    assert r.status_code == 200, r.text
    items = client.get(f"/api/pantry/items?owner_id={owner}", headers=auth).json()["items"]
    assert len(items) == 1 and items[0]["quantity"] == 3


def test_food_personas_expose_pantry_tools():
    import personas
    for pid in ("casa", "coach", "salute"):
        tools = personas.PERSONAS[pid]["allowed_tools"] or []
        assert "pantry_add" in tools and "pantry_list" in tools, pid
