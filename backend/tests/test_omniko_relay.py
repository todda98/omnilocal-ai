"""Tests for Omniko Relay (Pro fixed-URL reverse-tunnel architecture)."""
from __future__ import annotations

import asyncio
import base64
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

relay_client = pytest.importorskip("relay_client", reason="OmniLocal Pro module required")

import database


@pytest.fixture()
def isolated_relay_db(tmp_path, monkeypatch):
    db_file = tmp_path / "relay_test.db"
    monkeypatch.setattr(database, "DB_PATH", db_file)
    database.init_db()
    relay_client.stop_relay()
    yield db_file
    relay_client.stop_relay()


def test_relay_status_and_persistent_fixed_url(client, auth, isolated_relay_db):
    r1 = client.get("/api/system/relay/status", headers=auth)
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert d1["available"] is True
    assert d1["url"].startswith("https://relay.omniko.space/r/pc-")
    assert d1["url"].endswith(d1["relay_id"])

    # Subsequent calls return the exact same persistent fixed URL
    r2 = client.get("/api/system/relay/status", headers=auth)
    assert r2.json()["url"] == d1["url"]
    assert r2.json()["relay_id"] == d1["relay_id"]


def test_relay_blocked_when_local_only_is_active(client, auth, isolated_relay_db):
    database.save_settings({"local_only": "true"})
    st = client.get("/api/system/relay/status", headers=auth).json()
    assert st["local_only_blocked"] is True

    r = client.post("/api/system/relay/start", headers=auth, json={"port": 8000})
    assert r.status_code == 403
    assert "local_only" in r.text.lower() or "privacy lock" in r.text.lower()


def test_relay_revoke_rotates_id_and_url(client, auth, isolated_relay_db):
    before = client.get("/api/system/relay/status", headers=auth).json()
    r = client.post("/api/system/relay/revoke", headers=auth, json={"notify_remote": False})
    assert r.status_code == 200, r.text
    after = r.json()
    assert after["revoked_previous_id"] == before["relay_id"]
    assert after["relay_id"] != before["relay_id"]
    assert after["url"] != before["url"]


def test_relay_http_frame_forwards_sse_and_blocks_ssrf_paths():
    class _EchoHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def do_GET(self):
            if self.path == "/api/sse":
                body = b"data: {\"chunk\":1}\n\ndata: [DONE]\n\n"
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(404)
            self.end_headers()

    srv = ThreadingHTTPServer(("127.0.0.1", 0), _EchoHandler)
    port = int(srv.server_address[1])
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        sent = []

        async def capture(msg):
            sent.append(msg)

        # 1) Valid loopback SSE forwarding
        asyncio.run(
            relay_client.handle_relay_http_frame(
                {"id": "req-1", "method": "GET", "path": "/api/sse", "headers": {"X-OmniLocal-Token": "tok"}},
                capture,
                local_port=port,
            )
        )
        types = [m["type"] for m in sent]
        assert types[0] == "http_res_head"
        assert sent[0]["status"] == 200
        assert "http_res_chunk" in types
        assert types[-1] == "http_res_end"
        payload = b"".join(base64.b64decode(m["chunk_b64"]) for m in sent if m["type"] == "http_res_chunk")
        assert b"data: [DONE]" in payload

        # 2) SSRF / scheme injection path rejected
        sent.clear()
        asyncio.run(
            relay_client.handle_relay_http_frame(
                {"id": "req-evil", "method": "GET", "path": "//evil.example/steal", "headers": {}},
                capture,
                local_port=port,
            )
        )
        assert len(sent) == 1
        assert sent[0]["type"] == "http_res_error"
    finally:
        srv.shutdown()
        srv.server_close()
