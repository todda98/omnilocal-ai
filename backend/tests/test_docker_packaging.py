"""Test di coerenza per packaging Docker, volumi /data e app web interne (OL-12)."""
from __future__ import annotations

import importlib
from pathlib import Path


def test_config_uses_omnilocal_data_dir_for_db_and_media(tmp_path, monkeypatch):
    import config as cfg_mod

    monkeypatch.setenv("OMNILOCAL_DATA_DIR", str(tmp_path))
    reloaded = importlib.reload(cfg_mod)
    try:
        assert reloaded.DATA_DIR == tmp_path
        assert reloaded.DEFAULT_CONFIG["media_dir"] == str(tmp_path / "media")
        assert reloaded.DEFAULT_CONFIG["database_path"] == str(tmp_path / "app_data.db")
    finally:
        monkeypatch.delenv("OMNILOCAL_DATA_DIR", raising=False)
        importlib.reload(cfg_mod)


def test_app_root_for_dist_and_unavailable_vite_profile(tmp_path, monkeypatch):
    import pytest

    pytest.importorskip("features.apps", reason="OmniLocal Pro module required")
    from features.apps import factory
    from features.programs import service as programs_service

    monkeypatch.setattr(factory, "PROGRAMS_ROOT", tmp_path)
    monkeypatch.setattr(factory, "USER_PROGRAMS_ROOT", tmp_path)

    # App Vite con package.json ma SENZA dist -> non servire /src/index.html grezzo
    et_dir = tmp_path / "expense-tracker"
    et_dir.mkdir(parents=True)
    (et_dir / "package.json").write_text('{"name":"expense-tracker"}', encoding="utf-8")
    (et_dir / "index.html").write_text('<script type="module" src="/src/main.tsx"></script>', encoding="utf-8")
    assert factory.app_root_for("expense-tracker") is None

    serialized = programs_service.serialize_program({
        "id": "builtin-expense-tracker",
        "name": "Spese",
        "kind": "webapp",
        "target_tab": "expense-tracker",
        "target_url": "/apps/expense-tracker/",
        "enabled": 1,
        "requires_approval": 0,
        "builtin": 1,
        "args_json": "[]",
        "env_json": "{}",
        "allowlist_json": "[]",
    })
    assert serialized["available"] is False
    assert "non disponibile" in serialized["unavailable_reason"].lower()

    # Con dist/index.html compilato diventa disponibile
    dist = et_dir / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html><body>ok</body></html>", encoding="utf-8")
    assert factory.app_root_for("expense-tracker") == dist


def test_serve_expense_tracker_index_and_js_mime(client, auth):
    import pytest
    import pro_bridge

    pytest.importorskip("features.apps", reason="OmniLocal Pro module required")
    # Verifica sulla build locale reale di programs/expense-tracker/dist
    r = client.get("/apps/expense-tracker/")
    assert r.status_code == 200
    assert "text/html" in r.headers.get("content-type", "")

    # Individua un bundle JS reale in dist/assets per verificare il MIME
    dist_assets = pro_bridge.get_programs_root() / "expense-tracker" / "dist" / "assets"
    js_files = list(dist_assets.glob("*.js")) if dist_assets.is_dir() else []
    assert js_files, "Atteso almeno un file .js in programs/expense-tracker/dist/assets"
    js_resp = client.get(f"/apps/expense-tracker/assets/{js_files[0].name}")
    assert js_resp.status_code == 200
    ctype = js_resp.headers.get("content-type", "").lower()
    assert "javascript" in ctype, f"MIME inatteso per JS: {ctype}"
