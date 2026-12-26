"""Tests for OmniLocal AI Open-Core `pro_bridge` loader."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pro_bridge


def test_pro_capabilities_shape():
    caps = pro_bridge.get_pro_capabilities()
    assert isinstance(caps, dict)
    assert isinstance(caps["pro_available"], bool)
    assert isinstance(caps["modules"], dict)
    for key in ("media", "agents", "projects", "apps", "memory", "integrations"):
        assert key in caps["modules"]
        assert isinstance(caps["modules"][key], bool)


def test_status_exposes_pro_capabilities(client):
    res = client.get("/api/status")
    assert res.status_code == 200
    body = res.json()
    assert "pro" in body
    assert body["pro"]["pro_available"] == pro_bridge.is_pro_available()


def test_core_boots_cleanly_when_pro_disabled():
    """Verify the Open-Source Core boots cleanly without `omnilocal_pro/`."""
    backend_dir = Path(__file__).resolve().parents[1]
    env = dict(os.environ)
    env["OMNILOCAL_DISABLE_PRO"] = "1"
    env.setdefault("OMNILOCAL_API_TOKEN", "test-token-123")
    code = (
        "import pro_bridge, main; "
        "assert pro_bridge.is_pro_available() is False; "
        "assert pro_bridge.optional_import('media_engine') is None; "
        "assert pro_bridge.optional_import('agent_runner') is None; "
        "assert pro_bridge.optional_import('features.apps.router') is None; "
        "from fastapi.testclient import TestClient; "
        "c = TestClient(main.app); "
        "r = c.get('/api/status'); "
        "assert r.status_code == 200 and r.json()['pro']['pro_available'] is False; "
        "r_apps = c.get('/apps/expense-tracker/'); "
        "assert r_apps.status_code == 404; "
        "print('CORE_BOOT_OK')"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(backend_dir),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, f"stderr:\n{proc.stderr}\nstdout:\n{proc.stdout}"
    assert "CORE_BOOT_OK" in proc.stdout
