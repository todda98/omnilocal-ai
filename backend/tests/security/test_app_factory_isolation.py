"""Security tests for App Factory opaque-origin sandbox isolation."""
from __future__ import annotations

import shutil
import uuid

import pytest

pytest.importorskip("features.apps", reason="OmniLocal Pro module required")

from features.apps import factory

pytestmark = pytest.mark.security


def test_factory_generated_app_gets_opaque_sandbox_csp_and_tokenless_bridge(client, auth):
    owner = f"test-iso-{uuid.uuid4().hex[:8]}"
    slug = f"iso-{uuid.uuid4().hex[:8]}"
    app_path = factory.app_dir(slug)
    try:
        r = client.post(
            f"/api/apps/factory/create?owner_id={owner}",
            headers=auth,
            json={"name": "Isolated Note", "description": "sandbox check", "slug": slug},
        )
        assert r.status_code == 200, r.text
        assert factory.is_factory_generated(slug) is True

        # HTML page enforces opaque sandbox + connect-src 'none' even if opened directly
        html_resp = client.get(f"/apps/{slug}/")
        assert html_resp.status_code == 200
        csp = html_resp.headers.get("content-security-policy", "")
        assert "sandbox allow-scripts allow-forms allow-downloads" in csp
        assert "allow-same-origin" not in csp
        assert "connect-src 'none'" in csp
        assert "frame-ancestors 'self'" in csp
        assert html_resp.headers.get("x-omniko-app-isolation") == "opaque-sandbox-bridge"

        # omnilocal.js bridge uses postMessage and NEVER touches omnilocal_api_token or /api/local-token
        js_resp = client.get(f"/apps/{slug}/omnilocal.js")
        assert js_resp.status_code == 200
        assert "omniko-app-bridge" in js_resp.text
        assert "omnilocal_api_token" not in js_resp.text
        assert "/api/local-token" not in js_resp.text
        assert "connect-src 'none'" in js_resp.headers.get("content-security-policy", "")
    finally:
        shutil.rmtree(app_path, ignore_errors=True)
        import database
        with database.get_connection() as conn:
            conn.execute("DELETE FROM programs WHERE owner_id = ?", (owner,))
            conn.commit()


def test_builtin_bundled_app_is_not_classified_as_factory_generated(client):
    assert factory.is_factory_generated("expense-tracker") is False
    resp = client.get("/apps/expense-tracker/")
    assert resp.status_code == 200
    csp = resp.headers.get("content-security-policy", "")
    assert "connect-src 'self'" in csp
    assert "sandbox " not in csp
