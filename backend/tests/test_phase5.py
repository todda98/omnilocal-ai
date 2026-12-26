"""Test Fase 5: smart router, RAG allegati, personas, inpainting (validazione API)."""
import pytest


# --- 5.1 Smart Router -------------------------------------------------------

def test_classify_query_casual():
    import smart_router

    assert smart_router.classify_query("ciao come stai?", has_images=False) == "casual"


def test_classify_query_code():
    import smart_router

    assert smart_router.classify_query(
        "scrivimi una funzione python che ordina una lista", has_images=False
    ) == "code"


def test_classify_query_vision_by_images():
    import smart_router

    assert smart_router.classify_query("cosa c'è in questa foto?", has_images=True) == "vision"


def test_classify_query_long_context():
    import smart_router

    assert smart_router.classify_query("x" * 8000, has_images=False) == "long_context"


def test_route_query_prefers_active_model_on_tie():
    import smart_router

    models = [
        {"id": "/m/b.gguf", "name": "b", "active": True, "vram_mb": 8000, "context_tokens": 32000},
        {"id": "/m/a.gguf", "name": "a", "active": False, "vram_mb": 8000, "context_tokens": 32000},
    ]
    res = smart_router.route_query("ciao!", models=models, has_images=False, current_model_id="/m/b.gguf")
    assert res["tier"] == "casual"
    assert res["suggested_model_id"] == "/m/b.gguf"


def test_route_query_empty_models_returns_default():
    import smart_router

    res = smart_router.route_query("qualsiasi cosa", models=[], has_images=False)
    assert res["suggested_model_id"] == ""
    assert res["tier"] in ("casual", "code", "vision", "long_context", "default")


def test_smart_route_endpoint(client, auth):
    r = client.post("/api/smart-route", json={"message": "ciao"}, headers=auth)
    assert r.status_code == 200
    data = r.json()
    assert "tier" in data and "available_models" in data


def test_smart_route_endpoint_requires_token(client):
    r = client.post("/api/smart-route", json={"message": "ciao"})
    assert r.status_code == 401


def test_smart_route_endpoint_empty_message_400(client, auth):
    r = client.post("/api/smart-route", json={"message": "   "}, headers=auth)
    assert r.status_code == 400


# --- 5.4 RAG ----------------------------------------------------------------

def test_chunk_text_short_returns_single():
    import pytest
    rag = pytest.importorskip("rag", reason="OmniLocal Pro module required")

    assert rag.chunk_text("testo breve") == ["testo breve"]


def test_chunk_text_long_has_overlap_and_coverage():
    import pytest
    rag = pytest.importorskip("rag", reason="OmniLocal Pro module required")

    text = ". ".join(f"frase numero {i} con alcune parole di riempimento" for i in range(200))
    chunks = rag.chunk_text(text, chunk_size=500, overlap=50)
    assert len(chunks) > 1
    for c in chunks:
        assert len(c) <= 500 * 1.5 + 10
    # ogni frase deve comparire almeno in un chunk
    joined = " ".join(chunks)
    assert "frase numero 0" in joined
    assert "frase numero 199" in joined


def test_build_rag_context_empty():
    import pytest
    rag = pytest.importorskip("rag", reason="OmniLocal Pro module required")

    assert rag.build_rag_context_sync("", [("a.txt", "x")]) == ""
    assert rag.build_rag_context_sync("domanda", []) == ""


def test_build_rag_context_small_includes_all():
    import pytest
    rag = pytest.importorskip("rag", reason="OmniLocal Pro module required")

    ctx = rag.build_rag_context_sync(
        "parla di gatti", [("notes.txt", "I gatti dormono molto. I gatti sono carnivori.")]
    )
    assert "gatti" in ctx
    assert "notes.txt" in ctx


def test_build_rag_context_large_selects_relevant(tmp_path=None):
    import pytest
    rag = pytest.importorskip("rag", reason="OmniLocal Pro module required")

    attachments = [
        ("doc.txt", "I gatti dormono 16 ore al giorno e sono animali domestici. " + " ".join(
            f"riga di riempimento numero {i} senza relazione alcuna." for i in range(400))
        ),
        ("calc.txt", "La formula pitagorica e' aquadro bquadro cquadro. " + " ".join(
            f"voce numerica {i} con valori interi casuali." for i in range(400))
        ),
    ]
    ctx = rag.build_rag_context_sync("quanto dormono i gatti?", attachments, max_chunks=2)
    assert "gatti" in ctx.lower()


# --- 5.5 Personas ----------------------------------------------------------

def test_list_personas_contains_default():
    import personas

    ids = [p["id"] for p in personas.list_personas()]
    assert "default" in ids and "programmatore" in ids


def test_get_persona_prompt_default_empty():
    import personas

    assert personas.get_persona_prompt("default") == ""
    assert personas.get_persona_prompt("") == ""
    assert personas.get_persona_prompt("sconosciuta") == ""


def test_get_persona_prompt_known():
    import personas

    p = personas.get_persona_prompt("traduttore")
    assert p and "traduttore" in p.lower()


# --- 5.3 Inpainting (validazione endpoint) ---------------------------------

def test_generate_mask_without_input_rejected(client, auth):
    import pytest
    pytest.importorskip("routers.media", reason="OmniLocal Pro module required")
    r = client.post(
        "/api/media/generate",
        json={"prompt": "prova", "mask_image": "data:image/png;base64,AAA"},
        headers=auth,
    )
    assert r.status_code == 400


def test_generate_empty_prompt_rejected(client, auth):
    import pytest
    pytest.importorskip("routers.media", reason="OmniLocal Pro module required")
    r = client.post("/api/media/generate", json={"prompt": "  "}, headers=auth)
    assert r.status_code == 400