"""Test Fase 1.4 — ticket HMAC per file multimediali + verifica digest SHA-256 bootstrap."""
import time

import pytest

import media_tickets
from llama_bootstrap import compute_file_sha256, verify_asset_digest
from media_tickets import create_media_ticket, verify_media_ticket


# --- Ticket HMAC ---------------------------------------------------------------

def test_ticket_roundtrip():
    t = create_media_ticket("foto.png")
    assert verify_media_ticket(t["ticket"], "foto.png")
    assert t["expires_at"] > int(time.time())
    assert t["filename"] == "foto.png"


def test_ticket_wrong_filename_rejected():
    t = create_media_ticket("foto.png")
    assert not verify_media_ticket(t["ticket"], "altra.png")


def test_ticket_tampered_signature_rejected():
    t = create_media_ticket("foto.png")
    payload, sig = t["ticket"].split(".", 1)
    bad_sig = ("A" if sig[0] != "A" else "B") + sig[1:]
    assert not verify_media_ticket(f"{payload}.{bad_sig}", "foto.png")


def test_ticket_expired_rejected(monkeypatch):
    t = create_media_ticket("foto.png", ttl_sec=5)
    monkeypatch.setattr(media_tickets.time, "time", lambda: t["expires_at"] + 1)
    assert not verify_media_ticket(t["ticket"], "foto.png")


def test_ticket_ttl_clamped():
    t = create_media_ticket("foto.png", ttl_sec=99999)
    assert t["expires_at"] <= int(time.time()) + media_tickets.TICKET_MAX_TTL_SEC + 1


def test_ticket_invalid_filenames_raise():
    for bad in ("", "../x.png", "a/b.png", "a\\b.png"):
        with pytest.raises(ValueError):
            create_media_ticket(bad)


def test_ticket_malformed_rejected():
    assert not verify_media_ticket("", "foto.png")
    assert not verify_media_ticket("senza-punto", "foto.png")
    assert not verify_media_ticket("abc.def", "foto.png")


# --- Digest SHA-256 bootstrap ---------------------------------------------------

def test_verify_asset_digest_no_declared_digest_passes():
    assert verify_asset_digest("a" * 64, "") is True
    assert verify_asset_digest("a" * 64, None) is True  # type: ignore[arg-type]


def test_verify_asset_digest_match_and_mismatch():
    assert verify_asset_digest("a" * 64, "sha256:" + "a" * 64) is True
    assert verify_asset_digest("a" * 64, "A" * 64) is True  # case-insensitive
    assert verify_asset_digest("a" * 64, "b" * 64) is False
    assert verify_asset_digest("", "a" * 64) is False


def test_compute_file_sha256_known_vector(tmp_path):
    p = tmp_path / "x.bin"
    p.write_bytes(b"abc")
    assert compute_file_sha256(p) == (
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )


# --- API: ticket endpoint + middleware ------------------------------------------

def test_media_ticket_endpoint_requires_auth(client):
    r = client.post("/api/media/ticket", json={"filename": "x.png"})
    assert r.status_code == 401


def test_media_ticket_endpoint_issued(client, auth):
    import pytest
    pytest.importorskip("routers.media", reason="OmniLocal Pro module required")
    r = client.post("/api/media/ticket", json={"filename": "x.png"}, headers=auth)
    assert r.status_code == 200
    ticket = r.json()["ticket"]
    assert verify_media_ticket(ticket, "x.png")


def test_media_ticket_endpoint_rejects_bad_filename(client, auth):
    import pytest
    pytest.importorskip("routers.media", reason="OmniLocal Pro module required")
    r = client.post("/api/media/ticket", json={"filename": "../x.png"}, headers=auth)
    assert r.status_code == 400


def test_media_file_accessible_with_valid_ticket(client, auth):
    import pytest
    pytest.importorskip("routers.media", reason="OmniLocal Pro module required")
    t = client.post(
        "/api/media/ticket", json={"filename": "inesistente.png"}, headers=auth
    ).json()
    # 404 = autenticazione superata, file semplicemente assente
    r = client.get("/api/media/file/inesistente.png", params={"ticket": t["ticket"]})
    assert r.status_code == 404


def test_media_file_rejects_invalid_ticket(client):
    r = client.get("/api/media/file/inesistente.png", params={"ticket": "falsa.firma"})
    assert r.status_code == 401


def test_media_file_rejects_ticket_for_other_file(client, auth):
    import pytest
    pytest.importorskip("routers.media", reason="OmniLocal Pro module required")
    t = client.post(
        "/api/media/ticket", json={"filename": "a.png"}, headers=auth
    ).json()
    r = client.get("/api/media/file/b.png", params={"ticket": t["ticket"]})
    assert r.status_code == 401