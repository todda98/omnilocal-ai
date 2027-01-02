"""Security tests for anti-RE / frozen Pro licensing hardening."""
from __future__ import annotations

import base64
import json

import licensing
import pro_bridge


def test_hardened_pro_runtime_ignores_dev_env_bypass(monkeypatch):
    monkeypatch.setenv("OMNILOCAL_LICENSE_MODE", "dev")
    monkeypatch.delenv("OMNILOCAL_LICENSE_KEY", raising=False)
    monkeypatch.setattr(licensing, "_PRO_BUILD_STRICT", True)

    assert licensing.is_hardened_pro_runtime() is True
    assert licensing.get_license_mode() == "strict"
    assert licensing.is_dev_unlock_active() is False
    assert licensing.is_feature_unlocked("media", tier="paid") is False
    assert licensing.is_feature_unlocked("chat", tier="free") is True


def test_frozen_sys_flag_enforces_strict_licensing(monkeypatch):
    monkeypatch.setenv("OMNILOCAL_LICENSE_MODE", "dev")
    monkeypatch.setattr(licensing, "_PRO_BUILD_STRICT", False)
    monkeypatch.setattr(licensing.sys, "frozen", True, raising=False)

    assert licensing.get_license_mode() == "strict"
    assert licensing.is_dev_unlock_active() is False


def test_hardened_runtime_blocks_pubkey_env_forgery(monkeypatch):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    attacker_priv = Ed25519PrivateKey.generate()
    attacker_pub_raw = attacker_priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    attacker_pub_b64 = base64.urlsafe_b64encode(attacker_pub_raw).decode("ascii").rstrip("=")

    payload = base64.urlsafe_b64encode(
        json.dumps({"tier": "pro", "features": ["*"], "holder": "attacker"}).encode("utf-8")
    ).decode("ascii").rstrip("=")
    sig = base64.urlsafe_b64encode(attacker_priv.sign(payload.encode("ascii"))).decode("ascii").rstrip("=")
    forged_token = f"OMNI1.{payload}.{sig}"

    # In unfrozen dev/test mode, explicit pubkey override still works for tests
    monkeypatch.setattr(licensing, "_PRO_BUILD_STRICT", False)
    monkeypatch.setattr(licensing.sys, "frozen", False, raising=False)
    monkeypatch.setenv("OMNILOCAL_LICENSE_PUBKEY", attacker_pub_b64)
    assert licensing.verify_offline_license_key(forged_token)["valid"] is True

    # In hardened/frozen Pro binary, OMNILOCAL_LICENSE_PUBKEY MUST be ignored -> forgery rejected!
    monkeypatch.setattr(licensing, "_PRO_BUILD_STRICT", True)
    res = licensing.verify_offline_license_key(forged_token)
    assert res["valid"] is False


def test_pro_bridge_fails_closed_when_frozen_licensing_errors(monkeypatch):
    monkeypatch.setattr(pro_bridge.sys, "frozen", True, raising=False)
    monkeypatch.delenv("OMNILOCAL_DISABLE_PRO", raising=False)
    monkeypatch.setattr(licensing, "get_licensing_status", lambda: (_ for _ in ()).throw(RuntimeError("tampered")))

    assert pro_bridge.is_pro_available() is False
    caps = pro_bridge.list_capabilities()
    assert all(v is False for v in caps.values())


def test_pro_bridge_detects_compiled_pyd_extension(tmp_path):
    (tmp_path / "memory_v2.cp312-win_amd64.pyd").write_bytes(b"MZ")
    assert pro_bridge._module_file_exists(tmp_path, "memory_v2") is True
    assert pro_bridge._module_file_exists(tmp_path, "nonexistent_mod") is False
