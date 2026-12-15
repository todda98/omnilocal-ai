"""Test end-to-end Connessioni: Secrets Vault, Email IMAP/SMTP, Samsung Health/HC, Client MCP reale."""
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
        raw_msg.set_content("Ciao Matteo, ecco i valori della ferritina: 85 ng/mL.")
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
        assert "ferritina: 85" in full_mail["body"]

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
        res_ping = asyncio.run(pc_agent.execute_tool(ping_name, {"name": "Matteo"}, owner_id=owner, domain="home"))
        assert "pong:Matteo" in res_ping

        # In modalita read_only=True il tool mutativo deve essere bloccato
        res_write_blocked = asyncio.run(pc_agent.execute_tool(write_name, {"text": "x"}, owner_id=owner, domain="home"))
        assert "Sola Lettura" in res_write_blocked

        # Sbloccando read_only=False il tool mutativo richiede approvazione umana
        client.patch(f"/api/integrations/mcp/servers/{srv_id}", headers=auth, json={"read_only": False})
        assert pc_agent._requires_human_approval(write_name, {"text": "x"}, owner_id=owner) is True
        assert pc_agent._requires_human_approval(ping_name, {"name": "x"}, owner_id=owner) is False
    finally:
        client.delete(f"/api/integrations/mcp/servers/{srv_id}", headers=auth)
