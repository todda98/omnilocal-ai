"""Test API di base: stato, modelli, conversazioni (CRUD con cleanup)."""


def test_status_endpoint_ok(client):
    r = client.get("/api/status")
    assert r.status_code == 200
    assert isinstance(r.json(), dict)


def test_models_active_ok(client, auth):
    assert client.get("/api/models/active", headers=auth).status_code == 200


def test_voice_languages_ok(client, auth):
    assert client.get("/api/voice/languages", headers=auth).status_code == 200


def test_unknown_api_route_returns_404_not_spa(client, auth):
    r = client.get("/api/pytest-route-che-non-esiste", headers=auth)
    assert r.status_code == 404


def test_conversation_full_lifecycle(client, auth):
    # create
    r = client.post("/api/conversations", json={"title": "pytest-lifecycle"}, headers=auth)
    assert r.status_code == 200
    conv_id = r.json()["id"]
    try:
        # read
        detail = client.get(f"/api/conversations/{conv_id}", headers=auth).json()
        assert detail["title"] == "pytest-lifecycle"
        # appears in list
        listing = client.get("/api/conversations", headers=auth).json()
        items = listing if isinstance(listing, list) else listing.get("conversations", [])
        assert any(c.get("id") == conv_id for c in items)
        # update
        upd = client.patch(f"/api/conversations/{conv_id}", json={"title": "pytest-renamed"}, headers=auth)
        assert upd.json()["success"] is True
        assert client.get(f"/api/conversations/{conv_id}", headers=auth).json()["title"] == "pytest-renamed"
        # delete
        dele = client.delete(f"/api/conversations/{conv_id}", headers=auth)
        assert dele.json()["success"] is True
        assert client.get(f"/api/conversations/{conv_id}", headers=auth).status_code == 404
    finally:
        client.delete(f"/api/conversations/{conv_id}", headers=auth)  # cleanup idempotente


def test_conversation_not_found(client, auth):
    assert client.get("/api/conversations/id-fantasma-12345", headers=auth).status_code == 404


def test_delete_message_and_trailing_messages(client, auth):
    from database import add_message

    r = client.post("/api/conversations", json={"title": "pytest-msg-delete"}, headers=auth)
    assert r.status_code == 200
    conv_id = r.json()["id"]
    try:
        m1 = add_message(conv_id, "user", "ciao")
        m2 = add_message(conv_id, "assistant", "ciao! come posso aiutarti?")
        m3 = add_message(conv_id, "user", "seconda domanda")
        # eliminando m2 devono sparire anche i messaggi successivi (m3)
        dele = client.delete(f"/api/conversations/{conv_id}/messages/{m2['id']}", headers=auth)
        assert dele.json()["success"] is True
        assert dele.json()["deleted"] == 2
        detail = client.get(f"/api/conversations/{conv_id}", headers=auth).json()
        remaining = [m["id"] for m in detail["messages"]]
        assert m1["id"] in remaining
        assert m2["id"] not in remaining
        assert m3["id"] not in remaining
        # messaggio inesistente → 404
        r404 = client.delete(f"/api/conversations/{conv_id}/messages/{m3['id']}", headers=auth)
        assert r404.status_code == 404
        # conversazione inesistente → 404
        r404b = client.delete("/api/conversations/id-fantasma-12345/messages/xyz", headers=auth)
        assert r404b.status_code == 404
    finally:
        client.delete(f"/api/conversations/{conv_id}", headers=auth)  # cleanup idempotente