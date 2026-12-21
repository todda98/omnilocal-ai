"""Smoke test end-to-end dell'API su database temporaneo e provider finto.

Avvia un vero processo uvicorn con ``OMNILOCAL_DATA_DIR`` in una cartella
temporanea e un upstream OpenAI-compatibile locale. Nessuna rete esterna,
nessuna GPU e nessun modello reale vengono usati.
"""
from __future__ import annotations

import io
import json
import os
import socket
import subprocess
import sys
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest

pytestmark = pytest.mark.e2e

BACKEND_DIR = Path(__file__).resolve().parents[2]
TOKEN = "e2e-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
FAKE_REPLY = "Ciao dal provider finto"


class _FakeProviderHandler(BaseHTTPRequestHandler):
    """Upstream OpenAI-compatibile minimale: /v1/models e /v1/chat/completions."""

    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):  # noqa: A002 - silenzia l'output del server
        pass

    def _send_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802 - API http.server
        if self.path.rstrip("/") in ("/v1/models", "/models"):
            self._send_json({"object": "list", "data": [{"id": "fake-model", "object": "model"}]})
            return
        self._send_json({"error": "not found"}, status=404)

    def do_POST(self):  # noqa: N802 - API http.server
        if not self.path.rstrip("/").endswith("/chat/completions"):
            self._send_json({"error": "not found"}, status=404)
            return
        length = int(self.headers.get("Content-Length") or 0)
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            payload = {}

        if not payload.get("stream"):
            self._send_json(
                {
                    "id": "chatcmpl-fake",
                    "object": "chat.completion",
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": FAKE_REPLY},
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10},
                }
            )
            return

        chunks = [
            {"choices": [{"index": 0, "delta": {"role": "assistant", "content": "Ciao "}}]},
            {"choices": [{"index": 0, "delta": {"content": "dal provider finto"}}]},
            {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
             "usage": {"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10}},
        ]
        body = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
        raw = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _parse_sse(raw_text: str) -> list[dict]:
    events = []
    for line in raw_text.splitlines():
        if line.startswith("data: "):
            data = line[6:].strip()
            if data and data != "[DONE]":
                events.append(json.loads(data))
    return events


@pytest.fixture(scope="module")
def live_stack(tmp_path_factory):
    """Avvia provider finto e backend uvicorn su porte libere e dati temporanei."""
    tmp_path = tmp_path_factory.mktemp("e2e-smoke")
    data_dir = tmp_path / "data"
    data_dir.mkdir()

    fake = ThreadingHTTPServer(("127.0.0.1", 0), _FakeProviderHandler)
    fake_port = int(fake.server_address[1])
    fake_thread = threading.Thread(target=fake.serve_forever, daemon=True)
    fake_thread.start()

    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    stdout_path = tmp_path / "uvicorn.out.log"
    stderr_path = tmp_path / "uvicorn.err.log"
    env = os.environ.copy()
    env.update(
        {
            "OMNILOCAL_DATA_DIR": str(data_dir),
            "OMNILOCAL_API_TOKEN": TOKEN,
            "OMNILOCAL_AUTO_DOWNLOAD_GGUF": "0",
            "OMNILOCAL_MEMORY_V2_EMBEDDINGS": "off",
            "HF_HUB_OFFLINE": "1",
            "PYTHONUNBUFFERED": "1",
        }
    )

    with stdout_path.open("wb") as out, stderr_path.open("wb") as err:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--log-level",
                "warning",
            ],
            cwd=str(BACKEND_DIR),
            env=env,
            stdout=out,
            stderr=err,
        )

    try:
        deadline = time.monotonic() + 90
        last_error: Exception | None = None
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                stderr_text = stderr_path.read_text(encoding="utf-8", errors="replace")
                raise AssertionError(
                    f"uvicorn terminato prima di essere pronto (exit {proc.returncode}):\n{stderr_text}"
                )
            try:
                res = httpx.get(f"{base_url}/api/version", timeout=2.0)
                if res.status_code == 200:
                    break
            except Exception as exc:  # server non ancora in ascolto
                last_error = exc
            time.sleep(0.25)
        else:
            stderr_text = stderr_path.read_text(encoding="utf-8", errors="replace")
            raise AssertionError(f"uvicorn non pronto entro il timeout: {last_error}\n{stderr_text}")
        yield {"base_url": base_url, "fake_url": f"http://127.0.0.1:{fake_port}"}
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=15)
        fake.shutdown()
        fake.server_close()


def test_api_smoke_status_auth_chat_backup(live_stack):
    base_url = live_stack["base_url"]
    fake_url = live_stack["fake_url"]

    with httpx.Client(base_url=base_url, timeout=60.0) as client:
        # 1) Stato pubblico
        status = client.get("/api/status")
        assert status.status_code == 200
        assert status.json()["status"] == "online"
        assert status.json()["auth_required"] is True

        # 2) Auth: senza token 401, con token 200
        assert client.get("/api/system/config").status_code == 401
        cfg = client.get("/api/system/config", headers=AUTH)
        assert cfg.status_code == 200
        assert "api_token" in cfg.json()

        # 3) Provider finto locale configurato via API
        saved = client.post(
            "/api/settings",
            headers=AUTH,
            json={
                "llm_provider": "api",
                "api_provider_preset": "custom",
                "api_base_url": f"{fake_url}/v1",
                "api_key": "fake-key",
                "api_model": "fake-model",
                "web_search": "off",
                "agent_mode": "off",
                "memory_enabled": "off",
                "memory_v2_live": "off",
                "autoload_on_startup": "off",
            },
        )
        assert saved.status_code == 200, saved.text
        assert saved.json()["success"] is True

        # 4) Chat SSE con provider finto e persistenza conversazione
        conv = client.post(
            "/api/conversations",
            headers=AUTH,
            json={"title": "E2E Smoke", "model": "fake-model"},
        )
        assert conv.status_code == 200, conv.text
        cid = conv.json()["id"]
        try:
            chat = client.post(
                f"/api/conversations/{cid}/chat",
                headers=AUTH,
                json={
                    "message": "Saluta",
                    "web_search": False,
                    "agent_mode": False,
                    "reasoning_effort": "off",
                },
            )
            assert chat.status_code == 200, chat.text
            events = _parse_sse(chat.text)
            assert events and events[-1]["type"] == "done"
            assert events[-1]["content"] == FAKE_REPLY

            detail = client.get(f"/api/conversations/{cid}", headers=AUTH)
            assert detail.status_code == 200
            messages = detail.json()["messages"]
            assert [m["role"] for m in messages] == ["user", "assistant"]
            assert messages[-1]["content"] == FAKE_REPLY
        finally:
            client.delete(f"/api/conversations/{cid}", headers=AUTH)

        # 5) Export backup zip
        export = client.get("/api/backup/export", headers=AUTH)
        assert export.status_code == 200, export.text
        assert export.headers["content-type"].startswith("application/zip")
        archive = export.content
        with zipfile.ZipFile(io.BytesIO(archive)) as zf:
            names = set(zf.namelist())
            assert "app_data.db" in names
            assert "manifest.json" in names
            assert "config.json" in names
            manifest = json.loads(zf.read("manifest.json"))
            assert manifest["app"] == "omnilocal-ai"

        # 6) Ripristino modalita' solo dati: il DB torna allo snapshot
        restore = client.post(
            "/api/backup/restore?mode=data_only",
            headers={**AUTH, "Content-Type": "application/zip"},
            content=archive,
        )
        assert restore.status_code == 200, restore.text
        result = restore.json()
        assert result["success"] is True
        assert result["restore_mode"] == "data_only"

        after = client.get("/api/status")
        assert after.status_code == 200
        assert after.json()["status"] == "online"
