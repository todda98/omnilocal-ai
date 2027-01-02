"""Security & reliability tests for the Pro desktop delta updater & patch builder."""
from __future__ import annotations

import importlib.util
import sys
import zipfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
PRO_SCRIPTS = REPO_ROOT / "omnilocal_pro" / "scripts"


def _load_script_module(name: str, filename: str):
    path = PRO_SCRIPTS / filename
    if not path.is_file():
        pytest.skip(f"Pro script not present in Core checkout: {path}")
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_build_inno_patch_excludes_apk_by_default_and_uses_omniko_repo(tmp_path):
    mod = _load_script_module("test_build_inno_patch_mod", "build_inno_patch.py")
    assert mod.REPO_SLUG == "todda98/omniko"

    stage = tmp_path / "stage"
    (stage / "frontend" / "dist").mkdir(parents=True)
    (stage / "frontend" / "dist" / "index.html").write_text("<html>ok</html>", encoding="utf-8")
    (stage / "omnilocal-ai.apk").write_bytes(b"PK\x03\x04fake-apk")

    manifest_default = mod.build_manifest(stage)
    assert "frontend/dist/index.html" in manifest_default
    assert "omnilocal-ai.apk" not in manifest_default

    manifest_with_apk = mod.build_manifest(stage, include_apk=True)
    assert "omnilocal-ai.apk" in manifest_with_apk


def test_updater_blocks_zip_slip_and_protected_user_data(tmp_path):
    launcher = _load_script_module("test_pro_launcher_mod", "pro_launcher.py")

    # 1. Zip-slip traversal rejected (including sibling-prefix attack `../files_evil/pwn.dll`)
    evil_zip = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil_zip, "w") as zf:
        zf.writestr("../files_evil/pwn.dll", b"bad")
    with pytest.raises(ValueError, match="traversal"):
        launcher.validate_patch_archive(evil_zip, tmp_path / "files")

    # 2. Archive trying to overwrite SQLite DB or license.json rejected
    data_zip = tmp_path / "data_overwrite.zip"
    with zipfile.ZipFile(data_zip, "w") as zf:
        zf.writestr("data/app_data.db", b"corrupt")
    with pytest.raises(ValueError, match="protected user data"):
        launcher.validate_patch_archive(data_zip, tmp_path / "files")

    # 3. Removed paths filter blocks traversal and protected files
    safe_removed = launcher.filter_safe_removed_paths(
        tmp_path,
        [
            "frontend/dist/old.js",
            "../outside.txt",
            "data/app_data.db",
            "license.json",
            "config.json",
        ],
    )
    assert len(safe_removed) == 1
    assert safe_removed[0].name == "old.js"


def test_updater_atomic_rollback_preserves_install_on_copy_error(tmp_path, monkeypatch):
    launcher = _load_script_module("test_pro_launcher_rb_mod", "pro_launcher.py")

    monkeypatch.setenv("OMNILOCAL_DISABLE_AUTO_UPDATE", "1")
    assert launcher.is_auto_update_disabled() is True
    monkeypatch.delenv("OMNILOCAL_DISABLE_AUTO_UPDATE", raising=False)
    assert launcher.is_auto_update_disabled() is False

    base = tmp_path / "install"
    src = tmp_path / "staged"
    (base / "frontend").mkdir(parents=True)
    (src / "frontend").mkdir(parents=True)
    (base / "frontend" / "a.js").write_text("v1-a", encoding="utf-8")
    (base / "frontend" / "b.js").write_text("v1-b", encoding="utf-8")
    (base / "version.txt").write_text("3.1.0\n", encoding="utf-8")
    (src / "frontend" / "a.js").write_text("v2-a", encoding="utf-8")
    (src / "frontend" / "b.js").write_text("v2-b", encoding="utf-8")
    (src / "frontend" / "c.js").write_text("v2-c", encoding="utf-8")

    # Simulate an I/O error on the second file (e.g. locked DLL)
    call_count = {"n": 0}
    real_copy = launcher.shutil.copy2

    def flaky_copy(s, d):
        call_count["n"] += 1
        if call_count["n"] == 2:
            raise PermissionError("Locked file during update")
        return real_copy(s, d)

    res = launcher.apply_patch_dir_with_rollback(base, src, [], "3.1.1", copy_fn=flaky_copy)
    assert res["ok"] is False
    assert res["rolled_back"] is True
    # Original files must be 100% restored and version unchanged
    assert (base / "frontend" / "a.js").read_text(encoding="utf-8") == "v1-a"
    assert (base / "frontend" / "b.js").read_text(encoding="utf-8") == "v1-b"
    assert not (base / "frontend" / "c.js").exists()
    assert (base / "version.txt").read_text(encoding="utf-8").strip() == "3.1.0"

    # Clean apply succeeds and updates version.txt
    ok_res = launcher.apply_patch_dir_with_rollback(base, src, [], "3.1.1")
    assert ok_res["ok"] is True
    assert (base / "frontend" / "a.js").read_text(encoding="utf-8") == "v2-a"
    assert (base / "frontend" / "c.js").read_text(encoding="utf-8") == "v2-c"
    assert (base / "version.txt").read_text(encoding="utf-8").strip() == "3.1.1"


def test_msix_packaged_install_disables_self_patching(tmp_path, monkeypatch):
    launcher = _load_script_module("test_pro_launcher_msix_mod", "pro_launcher.py")
    monkeypatch.delenv("OMNILOCAL_DISABLE_AUTO_UPDATE", raising=False)
    monkeypatch.delenv("OMNIKO_DISABLE_AUTO_UPDATE", raising=False)
    monkeypatch.delenv("OMNIKO_MSIX_PACKAGED", raising=False)

    regular_dir = tmp_path / "regular_install"
    regular_dir.mkdir()
    assert launcher.is_msix_packaged(regular_dir) is False
    assert launcher.is_auto_update_disabled(regular_dir) is False

    # Presence of AppxManifest.xml or WindowsApps path disables internal self-updater
    msix_dir = tmp_path / "msix_install"
    msix_dir.mkdir()
    (msix_dir / "AppxManifest.xml").write_text("<Package/>", encoding="utf-8")
    assert launcher.is_msix_packaged(msix_dir) is True
    assert launcher.is_auto_update_disabled(msix_dir) is True

    monkeypatch.setenv("OMNIKO_MSIX_PACKAGED", "1")
    assert launcher.is_msix_packaged(regular_dir) is True
    assert launcher.is_auto_update_disabled(regular_dir) is True
