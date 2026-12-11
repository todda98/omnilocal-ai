"""Test di sicurezza mesh (spec Fase 1.3): allowlist modelli worker,
rifioto org/repo fuori allowlist, identità nodo Ed25519."""

import json
import os
from pathlib import Path

import pytest

import worker_security


def test_worker_job_rejects_model_not_in_allowlist():
    ok, msg, _ = worker_security.validate_worker_job(
        "image_generate",
        {"prompt": "un gatto", "model_id": "malizioso/model-lorem"},
    )
    assert ok is False
    assert "allowlist" in msg


def test_worker_job_rejects_arbitrary_org_repo_even_if_wellformed():
    # Il bypass "/" non deve più esistere: qualsiasi org/repo fuori allowlist è rifiutato.
    ok, _, _ = worker_security.validate_worker_job(
        "image_generate",
        {"prompt": "x", "model_id": "black-forest-labs/flux-qualunque"},
    )
    assert ok is False


def test_worker_job_allows_allowlisted_model():
    ok, msg, clean = worker_security.validate_worker_job(
        "image_generate",
        {"prompt": "un gatto", "model_id": "sdxl-turbo"},
    )
    assert ok is True
    assert clean["model_id"] == "sdxl-turbo"


def test_worker_job_rejects_absolute_path():
    ok, msg, _ = worker_security.validate_worker_job(
        "image_generate",
        {"prompt": "x", "model_id": "C:\\Users\\victim\\model.safetensors"},
    )
    assert ok is False
    assert "Percorso locale" in msg


def test_worker_job_rejects_traversal():
    ok, _, _ = worker_security.validate_worker_job(
        "image_generate",
        {"prompt": "x", "model_id": "../../etc/passwd"},
    )
    assert ok is False


def test_worker_env_allowlist_extension(monkeypatch):
    monkeypatch.setenv("OMNILOCAL_WORKER_ALLOWED_MODELS", "mio-modello,altro-modello")
    allowed = worker_security.get_worker_allowed_models()
    assert allowed == ["mio-modello", "altro-modello"]
    ok, _, _ = worker_security.validate_worker_job("image_generate", {"prompt": "x", "model_id": "mio-modello"})
    assert ok is True


def test_identity_key_creation_and_persistence(tmp_path):
    key_path = tmp_path / "node_ed25519.key"
    ident1 = worker_security.load_or_create_node_identity(key_path)
    assert ident1["node_id"].startswith("omni-")
    assert ident1["pub_b64"]
    assert key_path.exists()
    # Seconda lettura: stessa identità (stabile tra i riavvii)
    ident2 = worker_security.load_or_create_node_identity(key_path)
    assert ident2["node_id"] == ident1["node_id"]
    assert ident2["pub_b64"] == ident1["pub_b64"]


def test_identity_sign_verify_roundtrip(tmp_path):
    ident = worker_security.load_or_create_node_identity(tmp_path / "k.key")
    msg = worker_security.identity_register_message(ident["node_id"])
    sig = worker_security.sign_identity_message(ident["private_key"], msg)
    assert worker_security.verify_identity_signature(ident["pub_b64"], msg, sig) is True


def test_identity_signature_rejects_tampered_message(tmp_path):
    ident = worker_security.load_or_create_node_identity(tmp_path / "k.key")
    msg = worker_security.identity_register_message(ident["node_id"])
    sig = worker_security.sign_identity_message(ident["private_key"], msg)
    forged = worker_security.identity_register_message("omni-fake-node")
    assert worker_security.verify_identity_signature(ident["pub_b64"], forged, sig) is False


def test_identity_signature_rejects_wrong_key(tmp_path):
    ident = worker_security.load_or_create_node_identity(tmp_path / "k.key")
    other = worker_security.load_or_create_node_identity(tmp_path / "k2.key")
    msg = worker_security.identity_register_message(ident["node_id"])
    sig = worker_security.sign_identity_message(other["private_key"], msg)
    assert worker_security.verify_identity_signature(ident["pub_b64"], msg, sig) is False


def test_register_message_is_canonical():
    m1 = worker_security.identity_register_message("omni-abc")
    m2 = json.dumps({"node_id": "omni-abc", "type": "register"}, sort_keys=True, separators=(",", ":")).encode()
    assert m1 == m2