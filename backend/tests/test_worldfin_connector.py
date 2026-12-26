"""Test per il connettore e proxy WorldFin."""

import pytest
pytest.importorskip("worldfin_connector", reason="OmniLocal Pro module required")

import asyncio

import worldfin_connector


def test_worldfin_overview_and_ticker_validation(client, auth, monkeypatch):
    async def fake_get_json(path: str, timeout: float = 8.0):
        if path == "/health":
            return {"status": "ok"}
        if path == "/portfolio":
            return {"cash": 10000.0, "positions": []}
        if path == "/api/watchlists":
            return {"watchlists": [{"name": "Tech", "symbols": ["AAPL", "NVDA"]}]}
        if path == "/tick/AAPL/quote":
            return {"symbol": "AAPL", "price": 240.5}
        return None

    monkeypatch.setattr(worldfin_connector, "_wf_get_json", fake_get_json)

    r = client.get("/api/integrations/worldfin/overview", headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert body["worldfin_online"] is True
    assert body["portfolio"]["cash"] == 10000.0

    bad = asyncio.run(worldfin_connector.analyze_worldfin_ticker(""))
    assert bad["ok"] is False

    good = asyncio.run(worldfin_connector.analyze_worldfin_ticker("aapl", ["quote"]))
    assert good["ok"] is True
    assert good["symbol"] == "AAPL"
    assert good["data"]["quote"]["price"] == 240.5
