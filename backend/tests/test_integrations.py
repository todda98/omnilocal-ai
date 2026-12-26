"""Test end-to-end Connessioni: Secrets Vault, Email IMAP/SMTP, Samsung Health/HC, Client MCP reale."""

import pytest
pytest.importorskip("routers.integrations", reason="OmniLocal Pro module required")

import io
import json
import sys
import zipfile
from email.message import EmailMessage

import pytest


def test_secrets_vault_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("OMNILOCAL_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("OMNILOCAL_VAULT_KEY", raising=False)
    import secrets_vault

    enc = secrets_vault.encrypt_secret("super-secret-app-password")
    assert enc.startswith("enc:v1:")
    assert "super-secret-app-password" not in enc
    assert secrets_vault.decrypt_secret(enc) == "super-secret-app-password"
    assert secrets_vault.mask_secret(enc).endswith("rd")

    j_enc = secrets_vault.encrypt_json({"Authorization": "Bearer abc123"})
    assert secrets_vault.decrypt_json(j_enc) == {"Authorization": "Bearer abc123"}


def test_email_account_crud_and_imap_smtp_mock(client, auth, monkeypatch):
    import email_connector
    import pc_agent

    owner = "test_int_mail_owner"
    r_create = client.post(
        "/api/integrations/email/accounts",
        headers=auth,
        json={
            "owner_id": owner,
            "label": "Gmail Test",
            "provider": "gmail",
            "email_address": "tester@example.com",
            "imap_host": "imap.example.com",
            "imap_port": 993,
            "imap_ssl": True,
            "smtp_host": "smtp.example.com",
            "smtp_port": 465,
            "smtp_ssl": True,
            "password": "app-password-xyz",
        },
    )
    assert r_create.status_code == 200
    acc = r_create.json()["account"]
    acc_id = acc["id"]
    assert acc["has_password"] is True
    assert "app-password-xyz" not in json.dumps(acc)

    try:
        # Costruisce un vero messaggio MIME da far restituire al mock IMAP
        raw_msg = EmailMessage()
        raw_msg["From"] = "Mario Rossi <mario@example.com>"
        raw_msg["To"] = "tester@example.com"
        raw_msg["Subject"] = "Referto analisi del sangue"
        raw_msg["Date"] = "Mon, 15 Dec 2026 09:00:00 +0100"
        raw_msg.set_content("Hello Alex, here are the ferritin lab results: 85 ng/mL.")
        raw_bytes = raw_msg.as_bytes()

        class FakeImap:
            def login(self, u, p):
                assert u == "tester@example.com"
                assert p == "app-password-xyz"
                return "OK", [b"logged in"]

            def select(self, folder="INBOX", readonly=True):
                return "OK", [b"1"]

            def uid(self, cmd, *args):
                if cmd == "search":
                    return "OK", [b"42"]
                if cmd == "fetch":
                    return "OK", [(b"42 (FLAGS () RFC822 {100})", raw_bytes)]
                return "NO", []

            def logout(self):
                return "BYE", []

        sent_messages = []

        class FakeSmtp:
            def login(self, u, p):
                return 235, b"ok"

            def send_message(self, m):
                sent_messages.append(m)

            def quit(self):
                return 221, b"bye"

        monkeypatch.setattr(email_connector, "_open_imap", lambda a, timeout_s=15.0: FakeImap())
        monkeypatch.setattr(email_connector, "_open_smtp", lambda a, timeout_s=15.0: FakeSmtp())

        r_test = client.post(f"/api/integrations/email/accounts/{acc_id}/test", headers=auth)
        assert r_test.status_code == 200
        assert r_test.json()["ok"] is True
        assert r_test.json()["inbox_count"] == 1

        listed = email_connector.list_email_messages(owner_id=owner, limit=5)
        assert listed["ok"] is True
        assert len(listed["messages"]) == 1
        assert listed["messages"][0]["subject"] == "Referto analisi del sangue"
        assert listed["messages"][0]["unread"] is True

        full_mail = email_connector.read_email_message("42", owner_id=owner)
        assert full_mail["ok"] is True
        assert "ferritin lab results: 85" in full_mail["body"]

        # Invio sempre soggetto ad approvazione umana
        assert pc_agent._requires_human_approval("email_send_message", {"to": "a@b.it"}) is True

        send_res = email_connector.send_email_message(
            to="dest@example.com",
            subject="Conferma",
            body="Tutto ok",
            owner_id=owner,
        )
        assert send_res["ok"] is True
        assert len(sent_messages) == 1
        assert sent_messages[0]["To"] == "dest@example.com"
    finally:
        client.delete(f"/api/integrations/email/accounts/{acc_id}", headers=auth)


def test_samsung_health_zip_import_and_health_connect_sync(client, auth):
    owner = "test_int_health_owner"
    try:
        # 1. Export ZIP in formato Samsung Health (riga 1 metadati, riga 2 header)
        steps_csv = (
            "com.samsung.shealth.tracker.pedometer_day_summary,1,1\n"
            "day_time,step_count,calorie,distance\n"
            "2026-12-14 00:00:00.000,8450,320,6100\n"
            "2026-12-15 00:00:00.000,9120,355,6600\n"
        )
        sleep_csv = (
            "com.samsung.shealth.sleep,1,1\n"
            "start_time,end_time,sleep_duration,efficiency\n"
            "2026-12-14 23:15:00.000,2026-12-15 06:45:00.000,450,89\n"
        )
        zbuf = io.BytesIO()
        with zipfile.ZipFile(zbuf, "w") as zf:
            zf.writestr("com.samsung.shealth.tracker.pedometer_day_summary.csv", steps_csv)
            zf.writestr("com.samsung.shealth.sleep.csv", sleep_csv)
        zbuf.seek(0)

        r_imp = client.post(
            f"/api/integrations/health/import?owner_id={owner}",
            headers=auth,
            files={"file": ("samsung_health_export.zip", zbuf.getvalue(), "application/zip")},
        )
        assert r_imp.status_code == 200
        d_imp = r_imp.json()
        assert d_imp["ok"] is True
        assert d_imp["parsed"] == 3
        assert d_imp["saved"] == 3
        assert d_imp["by_metric"]["steps"] == 2
        assert d_imp["by_metric"]["sleep"] == 1

        # 2. Sync diretto da Android Health Connect JSON
        r_sync = client.post(
            "/api/integrations/health/sync",
            headers=auth,
            json={
                "owner_id": owner,
                "source": "health_connect",
                "records": [
                    {
                        "metric_type": "heart_rate",
                        "recorded_at": "2026-12-15T08:30:00Z",
                        "value_num": 62,
                        "unit": "bpm",
                        "source_uid": "hc-hr-1",
                    },
                    {
                        "metric_type": "weight",
                        "recorded_at": "2026-12-15T08:35:00Z",
                        "value_num": 76.4,
                        "unit": "kg",
                        "source_uid": "hc-wt-1",
                    },
                ],
            },
        )
        assert r_sync.status_code == 200
        assert r_sync.json()["saved"] == 2

        r_sum = client.get(f"/api/integrations/health/summary?owner_id={owner}&days=30", headers=auth)
        assert r_sum.status_code == 200
        metrics = r_sum.json()["metrics"]
        assert metrics["steps"]["count"] == 2
        assert metrics["sleep"]["latest_value"] == 450.0
        assert metrics["heart_rate"]["latest_value"] == 62.0
        assert metrics["weight"]["latest_value"] == 76.4
    finally:
        client.delete(f"/api/integrations/health/records?owner_id={owner}", headers=auth)


def test_real_stdio_mcp_server_discovery_and_execution(client, auth, tmp_path):
    import asyncio
    import mcp_client
    import pc_agent

    # Mini server MCP reale (stdio) tramite MCPServer incluso nel pacchetto mcp 2.x
    srv_script = tmp_path / "dummy_mcp_srv.py"
    srv_script.write_text(
        "from mcp.server.mcpserver import MCPServer\n"
        "mcp = MCPServer('TestOmniMCP')\n"
        "@mcp.tool()\n"
        "def ping(name: str) -> str:\n"
        "    return f'pong:{name}'\n"
        "@mcp.tool()\n"
        "def write_note(text: str) -> str:\n"
        "    return f'wrote:{text}'\n"
        "if __name__ == '__main__':\n"
        "    mcp.run(transport='stdio')\n",
        encoding="utf-8",
    )

    owner = "test_int_mcp_owner"
    r_add = client.post(
        "/api/integrations/mcp/servers",
        headers=auth,
        json={
            "owner_id": owner,
            "name": "Dummy MCP",
            "transport": "stdio",
            "command": sys.executable,
            "args": [str(srv_script)],
            "allowed_domains": ["home"],
            "read_only": True,
            "enabled": True,
        },
    )
    assert r_add.status_code == 200
    srv_id = r_add.json()["server"]["id"]

    try:
        r_sync = client.post(f"/api/integrations/mcp/servers/{srv_id}/sync", headers=auth)
        assert r_sync.status_code == 200
        sync_data = r_sync.json()
        assert sync_data["ok"] is True, sync_data.get("error")
        assert sync_data["count"] == 2

        # Tool visibility isolata per dominio ("home" sì, "health" no)
        home_tools = mcp_client.get_mcp_tools_for_domain(domain="home", owner_id=owner)
        health_tools = mcp_client.get_mcp_tools_for_domain(domain="health", owner_id=owner)
        assert len(home_tools) == 2
        assert len(health_tools) == 0

        ping_name = next(t["function"]["name"] for t in home_tools if t["function"]["name"].endswith("__ping"))
        write_name = next(t["function"]["name"] for t in home_tools if t["function"]["name"].endswith("__write_note"))

        # Esecuzione reale stdio del tool read-only
        res_ping = asyncio.run(pc_agent.execute_tool(ping_name, {"name": "Alex"}, owner_id=owner, domain="home"))
        assert "pong:Alex" in res_ping

        # In modalita read_only=True il tool mutativo deve essere bloccato
        res_write_blocked = asyncio.run(pc_agent.execute_tool(write_name, {"text": "x"}, owner_id=owner, domain="home"))
        assert "Sola Lettura" in res_write_blocked
        lazy_write_args = {"tool_name": write_name, "arguments": {"text": "x"}}
        assert pc_agent._requires_human_approval("mcp_call_tool", lazy_write_args, owner_id=owner) is False

        # Sbloccando read_only=False il tool mutativo richiede approvazione umana
        client.patch(f"/api/integrations/mcp/servers/{srv_id}", headers=auth, json={"read_only": False})
        assert pc_agent._requires_human_approval(write_name, {"text": "x"}, owner_id=owner) is True
        assert pc_agent._requires_human_approval(ping_name, {"name": "x"}, owner_id=owner) is False
        # Anche in modalita lazy il wrapper eredita l'approvazione del tool interno
        assert pc_agent._requires_human_approval("mcp_call_tool", lazy_write_args, owner_id=owner) is True
        assert pc_agent._requires_human_approval(
            "mcp_call_tool", {"tool_name": ping_name, "arguments": {"name": "x"}}, owner_id=owner
        ) is False
    finally:
        client.delete(f"/api/integrations/mcp/servers/{srv_id}", headers=auth)


def test_google_oauth_flow_gmail_and_calendar(client, auth, monkeypatch):
    import base64
    import database
    import email_connector
    import google_connector
    import pc_agent

    owner = "test_int_google_owner"
    raw_secret_json = json.dumps({
        "web": {
            "client_id": "12345.apps.googleusercontent.com",
            "client_secret": "gsecret-xyz-999",
            "redirect_uris": ["http://127.0.0.1:8000/api/integrations/google/callback"],
        }
    })
    r_cfg = client.post(
        "/api/integrations/google/client-config",
        headers=auth,
        json={"owner_id": owner, "raw_json": raw_secret_json},
    )
    assert r_cfg.status_code == 200
    assert r_cfg.json()["client_config"]["configured"] is True

    # Verifica che un file App Desktop ('installed') forzi sempre loopback :8000 ignorando eventuale redirect Tailscale
    installed_json = json.dumps({
        "installed": {
            "client_id": "12345.apps.googleusercontent.com",
            "client_secret": "gsecret-xyz-999",
            "redirect_uris": ["http://localhost"],
        }
    })
    r_inst = client.post(
        "/api/integrations/google/client-config",
        headers=auth,
        json={
            "owner_id": owner,
            "raw_json": installed_json,
            "redirect_uri": "https://demo-node.example.ts.net:8443/api/integrations/google/callback",
        },
    )
    assert r_inst.status_code == 200
    assert r_inst.json()["client_config"]["redirect_uri"] == "http://127.0.0.1:8000/api/integrations/google/callback"

    r_start = client.post(
        "/api/integrations/google/auth-start",
        headers=auth,
        json={"owner_id": owner},
    )
    assert r_start.status_code == 200
    auth_url = r_start.json()["auth_url"]
    state = r_start.json()["state"]
    assert "accounts.google.com/o/oauth2/v2/auth" in auth_url
    assert "calendar.events" in auth_url

    monkeypatch.setattr(
        google_connector,
        "_exchange_code_for_tokens_sync",
        lambda **kwargs: {
            "token": {
                "access_token": "ya29.test-access",
                "refresh_token": "1//test-refresh",
                "expires_in": 3600,
                "scope": "openid email profile https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/gmail.send https://www.googleapis.com/auth/calendar.events",
            },
            "userinfo": {"email": "alex.test@example.com", "name": "Alex Test", "picture": ""},
        },
    )

    acc_id = None
    try:
        # Callback pubblico (senza X-OmniLocal-Token) protetto dallo state monouso
        r_cb = client.get(f"/api/integrations/google/callback?code=auth-code-1&state={state}")
        assert r_cb.status_code == 200
        assert "omnilocal-google-linked" in r_cb.text
        assert "alex.test@example.com" in r_cb.text

        # Il riuso dello stesso state viene rifiutato
        r_cb_reuse = client.get(f"/api/integrations/google/callback?code=auth-code-1&state={state}")
        assert r_cb_reuse.status_code == 400

        accs = database.list_google_accounts(owner_id=owner)
        assert len(accs) == 1
        acc_id = accs[0]["id"]

        # Mock HTTP verso Gmail + Calendar REST APIs
        body_b64 = base64.urlsafe_b64encode(b"Hello Alex, meeting at 16:00.").decode("ascii")

        class FakeResp:
            def __init__(self, status_code, data):
                self.status_code = status_code
                self._data = data
                self.text = json.dumps(data)

            def json(self):
                return self._data

        class FakeHttpxClient:
            def __init__(self, *a, **kw):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def get(self, url, params=None, headers=None):
                if url.endswith("/messages"):
                    return FakeResp(200, {"messages": [{"id": "gm_101"}]})
                if url.endswith("/messages/gm_101"):
                    if (params or {}).get("format") == "metadata":
                        return FakeResp(200, {
                            "id": "gm_101",
                            "labelIds": ["UNREAD"],
                            "snippet": "Hello Alex...",
                            "payload": {"headers": [
                                {"name": "Subject", "value": "Conferma visita"},
                                {"name": "From", "value": "studio@med.it"},
                            ]},
                        })
                    return FakeResp(200, {
                        "id": "gm_101",
                        "payload": {
                            "mimeType": "text/plain",
                            "headers": [{"name": "Subject", "value": "Conferma visita"}],
                            "body": {"data": body_b64},
                        },
                    })
                if url.endswith("/calendars/primary/events"):
                    return FakeResp(200, {"items": [{
                        "id": "ev_1",
                        "summary": "Allenamento Gambe",
                        "start": {"dateTime": "2026-12-16T18:00:00+01:00"},
                        "end": {"dateTime": "2026-12-16T19:00:00+01:00"},
                    }]})
                return FakeResp(404, {})

            def post(self, url, headers=None, json=None):
                if url.endswith("/calendars/primary/events"):
                    return FakeResp(201, {"id": "ev_new", "summary": (json or {}).get("summary"), "htmlLink": "https://cal.google/ev_new"})
                if url.endswith("/messages/send"):
                    return FakeResp(200, {"id": "gm_sent_1"})
                return FakeResp(400, {})

        monkeypatch.setattr(google_connector.httpx, "Client", FakeHttpxClient)

        listed = email_connector.list_email_messages(owner_id=owner, limit=5)
        assert listed["ok"] is True
        assert any(m["uid"] == f"gmail:{acc_id}:gm_101" for m in listed["messages"])

        read_g = email_connector.read_email_message(f"gmail:{acc_id}:gm_101", owner_id=owner)
        assert read_g["ok"] is True
        assert "meeting at 16:00" in read_g["body"]

        cal_ev = google_connector.list_calendar_events(owner_id=owner, days_ahead=7)
        assert cal_ev["ok"] is True
        assert cal_ev["events"][0]["summary"] == "Allenamento Gambe"

        assert pc_agent._requires_human_approval("google_calendar_create_event", {"summary": "Test"}) is True
        created = google_connector.create_calendar_event(summary="Call progetto", start_iso="2026-12-17T10:00:00+01:00", owner_id=owner)
        assert created["ok"] is True
        assert created["id"] == "ev_new"
    finally:
        if acc_id:
            client.delete(f"/api/integrations/google/accounts/{acc_id}", headers=auth)
        with database.get_connection() as conn:
            conn.execute("DELETE FROM google_oauth_clients WHERE owner_id = ?", (owner,))
            conn.commit()
