"""Il desktop non deve esporre il backend su LAN senza token."""
import json
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.security

ROOT = Path(__file__).resolve().parents[3]
DESKTOP_DIR = ROOT / "desktop"
if str(DESKTOP_DIR) not in sys.path:
    sys.path.insert(0, str(DESKTOP_DIR))

import omnilocal_desktop as desktop


def _make_project(tmp_path: Path, cfg: dict) -> Path:
    (tmp_path / "backend").mkdir(parents=True, exist_ok=True)
    (tmp_path / "backend" / "run_server.py").write_text("# stub\n", encoding="utf-8")
    (tmp_path / "backend" / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    return tmp_path


def test_no_token_forces_loopback_and_drops_insecure_override(tmp_path, monkeypatch):
    monkeypatch.delenv("OMNILOCAL_API_TOKEN", raising=False)
    monkeypatch.setenv("OMNILOCAL_INSECURE_LAN", "1")
    project = _make_project(
        tmp_path,
        {"server_port": 8123, "server_host": "0.0.0.0"},
    )

    cmd, env = desktop.build_backend_launch(project, 8123, "")

    assert cmd[2:] == ["--host", "127.0.0.1", "--port", "8123"]
    assert "OMNILOCAL_INSECURE_LAN" not in env
    assert env["PYTHONUNBUFFERED"] == "1"


def test_token_allows_configured_host_and_passes_port(tmp_path, monkeypatch):
    monkeypatch.delenv("OMNILOCAL_API_TOKEN", raising=False)
    project = _make_project(
        tmp_path,
        {"api_token": "tok-segreto", "server_host": "192.168.1.7"},
    )

    cmd, env = desktop.build_backend_launch(project, 9001, "tok-segreto")

    assert cmd[2:] == ["--host", "192.168.1.7", "--port", "9001"]
    assert "OMNILOCAL_INSECURE_LAN" not in env


def test_token_without_server_host_uses_lan_default(tmp_path, monkeypatch):
    monkeypatch.delenv("OMNILOCAL_API_TOKEN", raising=False)
    project = _make_project(tmp_path, {"api_token": "tok-segreto"})

    cmd, _env = desktop.build_backend_launch(project, 8000, "tok-segreto")

    assert cmd[2:] == ["--host", "0.0.0.0", "--port", "8000"]
