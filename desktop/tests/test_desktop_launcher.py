"""Test unitari per il launcher Desktop nativo di OmniLocal AI."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

DESKTOP_DIR = Path(__file__).resolve().parent.parent
if str(DESKTOP_DIR) not in sys.path:
    sys.path.insert(0, str(DESKTOP_DIR))

import generate_icon
import omnilocal_desktop as app


def test_resolve_project_root_from_repo_and_pointer_file(tmp_path):
    # 1. Rilevamento diretto nella repo reale
    real_root = app.resolve_project_root(DESKTOP_DIR)
    assert real_root is not None
    assert (real_root / "backend" / "main.py").is_file()

    # 2. Rilevamento via file `omnilocal_root.txt` (es. quando l'exe viene spostato sul Desktop)
    fake_desktop = tmp_path / "UserDesktop"
    fake_desktop.mkdir()
    fake_repo = tmp_path / "custom_install"
    (fake_repo / "backend").mkdir(parents=True)
    (fake_repo / "backend" / "main.py").write_text("# stub\n", encoding="utf-8")
    (fake_desktop / "omnilocal_root.txt").write_text(str(fake_repo), encoding="utf-8")

    found = app.resolve_project_root(fake_desktop)
    assert found == fake_repo.resolve()


def test_resolve_server_endpoint_reads_config_json(tmp_path, monkeypatch):
    monkeypatch.delenv("OMNILOCAL_PORT", raising=False)
    monkeypatch.delenv("OMNILOCAL_API_TOKEN", raising=False)
    monkeypatch.delenv("OMNILOCAL_DATA_DIR", raising=False)

    fake_repo = tmp_path / "repo"
    (fake_repo / "backend").mkdir(parents=True)
    (fake_repo / "backend" / "config.json").write_text(
        json.dumps({"server_port": 8123, "api_token": "tok-desktop-123"}),
        encoding="utf-8",
    )

    url, port, token = app.resolve_server_endpoint(fake_repo)
    assert url == "http://127.0.0.1:8123"
    assert port == 8123
    assert token == "tok-desktop-123"


def test_splash_html_and_icon_generation():
    html = app.build_splash_html("Avvio test...")
    assert "OmniLocal AI" in html
    assert "Avvio test..." in html
    assert "Alt + Spazio" in html

    img = generate_icon.build_logo_image(64)
    assert img.size == (64, 64)
    assert img.mode == "RGBA"


def test_cli_version_reports_version_without_gui():
    env = os.environ.copy()
    env["OMNILOCAL_DESKTOP_VERSION"] = "9.8.7-test"
    result = subprocess.run(
        [sys.executable, str(DESKTOP_DIR / "omnilocal_desktop.py"), "--version"],
        capture_output=True,
        text=True,
        timeout=15,
        env=env,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "OmniLocal AI 9.8.7-test"
