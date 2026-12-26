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


def test_v1_images_requires_auth(client):
    r = client.post("/v1/images/generations", json={"prompt": "un gatto"})
    assert r.status_code == 401
    assert r.json()["error"]["type"] == "authentication_error"


def test_v1_images_empty_prompt(client, auth):
    r = client.post("/v1/images/generations", json={"prompt": "  "}, headers=auth)
    assert r.status_code == 400
    assert r.json()["error"]["type"] == "invalid_request_error"


def test_v1_images_bad_response_format(client, auth):
    r = client.post(
        "/v1/images/generations",
        json={"prompt": "un gatto", "response_format": "raw"},
        headers=auth,
    )
    assert r.status_code == 400
    assert r.json()["error"]["type"] == "invalid_request_error"


def test_v1_images_success_b64(client, auth, monkeypatch, tmp_path):
    import base64
    import pytest

    media_engine = pytest.importorskip("media_engine", reason="OmniLocal Pro module required")
    import routers.openai_gateway as gw

    png_bytes = b"\x89PNG\r\n\x1a\nfake"
    (tmp_path / "img-test.png").write_bytes(png_bytes)

    async def fake_start(**kwargs):
        assert kwargs["prompt"].startswith("un gatto")
        assert kwargs["aspect_ratio"] == "16:9"
        media_engine.current_job = {
            "status": "done",
            "result": {"filename": "img-test.png", "url": "/api/media/file/img-test.png"},
        }
        return {"success": True, "job": media_engine.current_job}

    monkeypatch.setattr(gw, "start_image_generation", fake_start)
    monkeypatch.setattr(gw, "MEDIA_DIR", tmp_path)

    r = client.post(
        "/v1/images/generations",
        json={"prompt": "un gatto astronauta", "size": "1792x1024"},
        headers=auth,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["object"] if "object" in body else True
    assert len(body["data"]) == 1
    assert base64.b64decode(body["data"][0]["b64_json"]) == png_bytes


def test_v1_images_busy_engine(client, auth, monkeypatch):
    import pytest

    pytest.importorskip("media_engine", reason="OmniLocal Pro module required")
    import routers.openai_gateway as gw

    async def fake_start(**kwargs):
        return {"success": False, "error": "Un'altra generazione in corso."}

    monkeypatch.setattr(gw, "start_image_generation", fake_start)
    r = client.post("/v1/images/generations", json={"prompt": "un gatto"}, headers=auth)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "media_busy"