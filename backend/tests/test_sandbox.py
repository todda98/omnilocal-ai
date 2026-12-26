"""Test della sandbox workspace: traversal, file sensibili, file mancanti."""
import sys

import pytest
from fastapi import HTTPException

from server_core import _resolve_workspace_safe


# --- unit level (helper di sandbox) -------------------------------------------

def test_relative_traversal_is_blocked():
    with pytest.raises(HTTPException) as exc:
        _resolve_workspace_safe("../../../Windows/win.ini")
    assert exc.value.status_code == 403


def test_absolute_path_outside_workspace_is_blocked():
    # Su Windows un percorso con drive (C:\...) è assoluto e fuori workspace;
    # su Linux/Mac lo stesso stringa NON è assoluta, quindi si usa un percorso
    # POSIX realmente esterno (altrimenti verrebbe risolto come relativo).
    outside = r"C:\Windows\win.ini" if sys.platform == "win32" else "/etc/passwd"
    with pytest.raises(HTTPException) as exc:
        _resolve_workspace_safe(outside)
    assert exc.value.status_code == 403


def test_blocked_directory_git_is_denied():
    with pytest.raises(HTTPException) as exc:
        _resolve_workspace_safe(".git/config")
    assert exc.value.status_code == 403


def test_database_files_are_denied():
    with pytest.raises(HTTPException) as exc:
        _resolve_workspace_safe("backend/app_data.db")
    assert exc.value.status_code == 403


def test_missing_file_returns_404():
    with pytest.raises(HTTPException) as exc:
        _resolve_workspace_safe("scratch/pytest-file-che-non-esiste-12345.txt")
    assert exc.value.status_code == 404


def test_legitimate_file_resolves_inside_workspace():
    target, rel = _resolve_workspace_safe("backend/requirements.txt")
    assert rel == "backend/requirements.txt"
    assert target.is_file()


# --- HTTP level (endpoint workspace) -------------------------------------------

def test_http_workspace_file_traversal_returns_403(client, auth):
    import pytest
    pytest.importorskip("routers.projects", reason="OmniLocal Pro module required")
    r = client.get("/api/workspace/file", params={"path": "../../../Windows/win.ini"}, headers=auth)
    assert r.status_code == 403


def test_http_workspace_file_blocked_db_returns_403(client, auth):
    import pytest
    pytest.importorskip("routers.projects", reason="OmniLocal Pro module required")
    r = client.get("/api/workspace/file", params={"path": "backend/app_data.db"}, headers=auth)
    assert r.status_code == 403


def test_http_workspace_file_missing_returns_404(client, auth):
    r = client.get("/api/workspace/file", params={"path": "scratch/pytest-missing-12345.txt"}, headers=auth)
    assert r.status_code == 404


def test_http_workspace_file_legit_ok(client, auth):
    import pytest
    pytest.importorskip("routers.projects", reason="OmniLocal Pro module required")
    r = client.get("/api/workspace/file", params={"path": "backend/requirements.txt"}, headers=auth)
    assert r.status_code == 200
    assert r.json()["rel_path"] == "backend/requirements.txt"


def test_http_raw_encoded_traversal_blocked(client, auth):
    # %2e%2e%2f = "../" codificato: deve comunque scontrarsi con la sandbox
    r = client.get("/api/workspace/raw/%2e%2e%2f%2e%2e%2fWindows%2fwin.ini", headers=auth)
    assert r.status_code in (403, 404)