"""Test del middleware di autenticazione token (Bearer / X-OmniLocal-Token / esempt)."""


def test_protected_route_without_token_returns_401(client):
    r = client.get("/api/settings")
    assert r.status_code == 401


def test_protected_route_with_wrong_token_returns_401(client):
    r = client.get("/api/settings", headers={"Authorization": "Bearer token-sbagliato"})
    assert r.status_code == 401


def test_protected_route_with_malformed_header_returns_401(client):
    r = client.get("/api/settings", headers={"Authorization": "Basic abc123"})
    assert r.status_code == 401


def test_protected_route_with_valid_bearer_ok(client, auth):
    r = client.get("/api/settings", headers=auth)
    assert r.status_code == 200


def test_protected_route_with_x_omnilocal_token_ok(client):
    r = client.get("/api/settings", headers={"X-OmniLocal-Token": "test-token-123"})
    assert r.status_code == 200


def test_exempt_routes_do_not_require_token(client):
    import pro_bridge

    # /api/status è whitelistato dal middleware (usato da health-check/estensioni)
    assert client.get("/api/status").status_code == 200
    if pro_bridge.has_pro_module("routers.mesh"):
        assert client.get("/api/mesh/status").status_code == 200


def test_exempt_route_still_works_with_token(client, auth):
    assert client.get("/api/status", headers=auth).status_code == 200


def test_settings_response_has_no_secrets(client, auth):
    data = client.get("/api/settings", headers=auth).json()
    blob = str(data).lower()
    assert "test-token-123" not in blob