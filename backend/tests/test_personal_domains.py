"""Test Fase 1 Personal AI OS: isolamento domini/owner_id in memory_v2, profili persona, local_only privacy lock e licensing open-core."""
import pytest

import llm_providers
import licensing
import memory_v2
import personas


def test_persona_profiles_have_domain_and_whitelists():
    salute = personas.get_persona_profile("salute")
    assert salute["domain"] == "health"
    assert salute["local_only"] is True
    assert salute["tier"] == "free"
    assert salute["unlocked"] is True
    assert salute["allowed_tools"] is not None
    assert "run_command" not in salute["allowed_tools"]
    assert "write_file" not in salute["allowed_tools"]

    coach = personas.get_persona_profile("coach")
    assert coach["domain"] == "fitness"
    assert "health" in coach["read_domains"]
    assert coach["local_only"] is True


def test_licensing_dev_unlock_vs_strict_fail_closed(monkeypatch):
    monkeypatch.delenv("OMNILOCAL_LICENSE_MODE", raising=False)
    monkeypatch.delenv("OMNILOCAL_LICENSE_KEY", raising=False)
    assert licensing.is_dev_unlock_active() is True
    assert personas.get_persona_profile("casa")["unlocked"] is True
    assert personas.get_persona_profile("mail")["unlocked"] is True

    monkeypatch.setenv("OMNILOCAL_LICENSE_MODE", "strict")
    assert licensing.is_dev_unlock_active() is False
    assert personas.get_persona_profile("salute")["unlocked"] is True  # free
    assert personas.get_persona_profile("casa")["unlocked"] is False  # paid senza chiave
    assert licensing.verify_offline_license_key("OMNI1.invalid.token")["valid"] is False


def test_memory_v2_domain_and_owner_isolation():
    import sqlite3
    conn = sqlite3.connect(":memory:")
    memory_v2.ensure_memory_v2_schema(conn)
    emb = memory_v2.HashingEmbedder()

    memory_v2.create_memory_v2(
        conn, "Ferritina bassa a 18 ng/mL negli esami del sangue",
        owner_id="default", domain="health", sensitivity="sensitive", embedder=emb,
    )
    memory_v2.create_memory_v2(
        conn, "La luce salotto si chiama Hue Salotto",
        owner_id="default", domain="home", sensitivity="personal", embedder=emb,
    )
    memory_v2.create_memory_v2(
        conn, "Esami utente Alice colesterolo 190",
        owner_id="alice", domain="health", sensitivity="sensitive", embedder=emb,
    )

    # Chat generica (domains=None) non deve far trapelare ricordi sanitari 'health'
    generic_hits = memory_v2.search_memory_v2(conn, "ferritina esami sangue", owner_id="default", domains=None, embedder=emb)
    assert all(m["domain"] != "health" for m in generic_hits)

    # Dominio health vede solo i dati health di default, mai quelli di alice
    health_hits = memory_v2.search_memory_v2(
        conn, "ferritina esami colesterolo", owner_id="default", domains=["global", "profile", "health"], embedder=emb
    )
    assert len(health_hits) == 1
    assert "Ferritina bassa" in health_hits[0]["content"]
    assert all(m["owner_id"] == "default" for m in health_hits)

    # Utente alice vede solo i propri dati
    alice_hits = memory_v2.search_memory_v2(
        conn, "ferritina esami colesterolo", owner_id="alice", domains=["global", "profile", "health"], embedder=emb
    )
    assert len(alice_hits) == 1
    assert "Alice" in alice_hits[0]["content"]


def test_enforce_local_only_blocks_external_cloud(monkeypatch):
    class _FakeLlamaDown:
        def check_health(self):
            return False

    monkeypatch.setattr(llm_providers, "detect_strata_instances", lambda: [])
    ext_target = {
        "provider": "api",
        "is_local_llama": False,
        "v1_url": "https://openrouter.ai/api/v1",
        "headers": {},
        "model_id": "qwen/qwen3-32b",
        "label": "OpenRouter",
    }
    res = llm_providers.enforce_local_only_target(ext_target, {}, _FakeLlamaDown(), require_local_only=True)
    assert res["blocked"] is True

    # Loopback Ollama/LMStudio locale resta consentito
    local_api = dict(ext_target, v1_url="http://127.0.0.1:11434/v1")
    res_local = llm_providers.enforce_local_only_target(local_api, {}, _FakeLlamaDown(), require_local_only=True)
    assert res_local["blocked"] is False


def test_personas_and_licensing_endpoints(client, auth):
    rp = client.get("/api/personas", headers=auth)
    assert rp.status_code == 200
    ids = {p["id"] for p in rp.json()["personas"]}
    assert {"default", "salute", "coach", "casa", "mail"}.issubset(ids)

    rl = client.get("/api/licensing/status", headers=auth)
    assert rl.status_code == 200
    assert rl.json()["dev_unlock"] is True
