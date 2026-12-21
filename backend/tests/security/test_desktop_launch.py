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


class _FakeWinregKey:
    def __init__(self, values):
        self.values = values

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeWinreg:
    HKEY_LOCAL_MACHINE = "HKLM"
    HKEY_CURRENT_USER = "HKCU"
    KEY_READ = 1

    def __init__(self, values=None):
        self.values = values or {}

    def OpenKey(self, root, subkey, reserved=0, access=0):
        if (root, subkey) in self.values:
            return _FakeWinregKey(self.values[(root, subkey)])
        raise FileNotFoundError(subkey)

    def QueryValueEx(self, key, name):
        if name in key.values:
            return key.values[name], 1
        raise FileNotFoundError(name)


def test_webview2_detection_uses_registry_and_rejects_zero_version(monkeypatch):
    fake_missing = _FakeWinreg()
    monkeypatch.setattr(desktop.sys, "platform", "win32")
    monkeypatch.setitem(sys.modules, "winreg", fake_missing)
    assert desktop.is_webview2_installed() is False

    key = (fake_missing.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{desktop.WEBVIEW2_CLIENT_GUID}")
    fake_zero = _FakeWinreg({key: {"pv": "0.0.0.0"}})
    monkeypatch.setitem(sys.modules, "winreg", fake_zero)
    assert desktop.is_webview2_installed() is False

    fake_present = _FakeWinreg({key: {"pv": "127.0.0.1"}})
    monkeypatch.setitem(sys.modules, "winreg", fake_present)
    assert desktop.is_webview2_installed() is True


def test_webview2_detection_skips_non_windows(monkeypatch):
    monkeypatch.setattr(desktop.sys, "platform", "linux")
    assert desktop.is_webview2_installed() is True


def test_desktop_version_reads_env_bundled_file_and_fallback(tmp_path, monkeypatch):
    monkeypatch.delenv("OMNILOCAL_DESKTOP_VERSION", raising=False)
    monkeypatch.setattr(desktop.sys, "frozen", False, raising=False)
    monkeypatch.setattr(desktop, "__file__", str(tmp_path / "omnilocal_desktop.py"))
    assert desktop.get_app_version() == desktop.DESKTOP_VERSION

    (tmp_path / desktop.VERSION_FILE_NAME).write_text("2.9.0\n", encoding="utf-8")
    assert desktop.get_app_version() == "2.9.0"

    monkeypatch.setenv("OMNILOCAL_DESKTOP_VERSION", "3.0.0-env")
    assert desktop.get_app_version() == "3.0.0-env"
