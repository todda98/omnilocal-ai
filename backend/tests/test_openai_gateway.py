"""Test per il gateway OpenAI-compatibile (/v1/*)."""


def test_v1_models_requires_auth(client):
    r = client.get("/v1/models")
    assert r.status_code == 401
    assert r.json()["error"]["type"] == "authentication_error"


def test_v1_models_list(client, auth):
    r = client.get("/v1/models", headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert body["object"] == "list"
    assert isinstance(body["data"], list) and body["data"]
    model = body["data"][0]
    assert model["object"] == "model"
    assert model["owned_by"] == "omnilocal"
    assert model["id"]


def test_v1_chat_wrong_token(client):
    r = client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": "ciao"}]},
        headers={"Authorization": "Bearer token-sbagliato"},
    )
    assert r.status_code == 401
    assert r.json()["error"]["type"] == "authentication_error"


def test_v1_chat_empty_messages(client, auth):
    r = client.post("/v1/chat/completions", json={"messages": []}, headers=auth)
    assert r.status_code == 400
    assert r.json()["error"]["type"] == "invalid_request_error"


def test_v1_chat_bad_json(client, auth):
    r = client.post(
        "/v1/chat/completions",
        content=b"non-json",
        headers={**auth, "Content-Type": "application/json"},
    )
    assert r.status_code == 400
    assert r.json()["error"]["type"] == "invalid_request_error"


def test_v1_blocked_in_worker_mode(client, auth, monkeypatch):
    monkeypatch.setenv("OMNILOCAL_ROLE", "worker")
    r = client.get("/v1/models", headers=auth)
    assert r.status_code == 403