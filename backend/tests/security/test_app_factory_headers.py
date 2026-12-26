"""Le app same-origin hanno una CSP che limita exfiltration e framing."""

import pytest
pytest.importorskip("features.apps", reason="OmniLocal Pro module required")

import pytest

import main

pytestmark = pytest.mark.security


def _assert_csp(resp):
    csp = resp.headers.get("content-security-policy", "")
    assert "default-src 'self'" in csp
    assert "connect-src 'self'" in csp
    assert "frame-src 'none'" in csp
    assert "form-action 'none'" in csp
    assert "object-src 'none'" in csp


def test_internal_app_index_has_csp(client):
    resp = client.get("/apps/expense-tracker/")
    assert resp.status_code == 200
    _assert_csp(resp)


def test_internal_app_assets_have_csp(client):
    resp = client.get("/apps/expense-tracker/favicon.svg")
    assert resp.status_code == 200
    _assert_csp(resp)


def test_internal_app_path_traversal_still_404(client):
    resp = client.get("/apps/expense-tracker/%2e%2e/%2e%2e/README.md")
    assert resp.status_code == 404


def test_unknown_internal_app_is_404(client):
    resp = client.get("/apps/does-not-exist/")
    assert resp.status_code == 404
