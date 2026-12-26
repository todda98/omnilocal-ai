"""Test dello schema OpenAPI: titolo, versione allineata, tag e security schemes."""

from version import PRODUCT_VERSION


def _schema(client):
    r = client.get("/openapi.json")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/json")
    return r.json()


def test_openapi_schema_valido_e_versione_allineata(client):
    schema = _schema(client)
    assert schema["openapi"].startswith("3.")
    assert schema["info"]["title"] == "OmniLocal AI Server"
    assert schema["info"]["version"] == PRODUCT_VERSION
    assert "docs/API.md" in schema["info"]["description"]
    tag_names = {t["name"] for t in schema["tags"]}
    assert {"Sistema", "Chat", "OpenAI Gateway"}.issubset(tag_names)
    for path_item in schema["paths"].values():
        for op in path_item.values():
            if isinstance(op, dict):
                assert op.get("tags"), f"operationId senza tag: {op.get('operationId')}"


def test_openapi_security_schemes(client):
    schema = _schema(client)
    schemes = schema["components"]["securitySchemes"]
    assert schemes["BearerAuth"]["type"] == "http"
    assert schemes["BearerAuth"]["scheme"] == "bearer"
    assert schemes["OmniLocalToken"]["type"] == "apiKey"
    assert schemes["OmniLocalToken"]["in"] == "header"
    assert schemes["OmniLocalToken"]["name"] == "X-OmniLocal-Token"
    assert schemes["MediaTicket"]["in"] == "query"
    assert schemes["MediaTicket"]["name"] == "ticket"


def test_openapi_dichiara_security_solo_sulle_rotte_protette(client):
    schema = _schema(client)
    expected = [{"BearerAuth": []}, {"OmniLocalToken": []}]
    assert schema["paths"]["/api/settings"]["get"]["security"] == expected
    assert schema["paths"]["/v1/chat/completions"]["post"]["security"] == expected
    if "/api/media/file/{filename}" in schema["paths"]:
        assert schema["paths"]["/api/media/file/{filename}"]["get"]["security"] == [
            {"BearerAuth": []},
            {"OmniLocalToken": []},
            {"MediaTicket": []},
        ]
    for public_path in (
        "/api/status",
        "/api/local-token",
        "/api/version",
        "/api/download-apk",
        "/api/mesh/status",
        "/api/integrations/google/callback",
        "/omnilocal-ai.apk",
    ):
        if public_path not in schema["paths"]:
            continue
        for op in schema["paths"][public_path].values():
            assert "security" not in op, f"{public_path} non deve dichiarare security"
    assert "/{full_path:path}" not in schema["paths"]
