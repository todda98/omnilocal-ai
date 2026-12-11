"""Test Fase 2 — token API auto al primo avvio + endpoint /api/local-token."""
from fastapi.testclient import TestClient

import config as config_mod
import main


def _loopback_client():
    return TestClient(main.app, client=("127.0.0.1", 55000))


def test_local_token_from_loopback():
    client = _loopback_client()
    r = client.get("/api/local-token")
    assert r.status_code == 200
    assert r.json()["token"] == "test-token-123"


def test_local_token_rejected_from_remote():
    # Il client di default di TestClient non e' loopback
    r2 = TestClient(main.app).get("/api/local-token")
    assert r2.status_code == 403


def test_local_token_rejects_external_origin():
    client = _loopback_client()
    r = client.get("/api/local-token", headers={"Origin": "http://evil.example"})
    assert r.status_code == 403


def test_local_token_allows_same_origin():
    client = _loopback_client()
    r = client.get(
        "/api/local-token", headers={"Origin": "http://127.0.0.1:8000"}
    )
    assert r.status_code == 200


def test_first_run_generates_and_persists_token(tmp_path, monkeypatch):
    cfg_file = tmp_path / "config.json"
    monkeypatch.setattr(config_mod, "CONFIG_FILE", cfg_file)
    monkeypatch.delenv("OMNILOCAL_API_TOKEN", raising=False)

    cfg = config_mod.load_config()
    assert cfg_file.is_file(), "config.json deve essere creato al primo avvio"
    token = cfg.get("api_token", "")
    assert len(token) >= 32, "token API auto-generato troppo corto"

    # Persistenza: il secondo caricamento rilegge lo stesso token
    cfg2 = config_mod.load_config()
    assert cfg2["api_token"] == token