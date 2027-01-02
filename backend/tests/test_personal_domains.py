"""Test Fase 1 Personal AI OS: isolamento domini/owner_id in memory_v2, profili persona, local_only privacy lock e licensing open-core."""

import pytest
pytest.importorskip("memory_v2", reason="OmniLocal Pro module required")

import pytest

import llm_providers
import licensing
import memory_v2
import personas


@pytest.fixture(autouse=True)
def _isolate_personal_domains_db(tmp_path, monkeypatch):
    import database
    tmp_db = tmp_path / "test_personal_domains.db"
    monkeypatch.setattr(database, "DB_PATH", tmp_db)
    database.init_db()
    yield


def test_persona_profiles_have_domain_and_whitelists():
    salute = personas.get_persona_profile("salute")
    assert salute["domain"] == "health"
    assert salute["local_only"] is True
    assert salute["tier"] == "free"
    assert salute["unlocked"] is True
    assert salute["allowed_tools"] is not None
    assert "run_command" not in salute["allowed_tools"]
    assert "delete_path" not in salute["allowed_tools"]
    assert "computer_control" not in salute["allowed_tools"]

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


def test_persona_edit_reset_improve_and_memories_endpoints(client, auth):
    import memory_manager

    # 1. Aggiorna profilo agente salute + verifica colore, nome proprio, voce, avatar e tag @nome
    r_upd = client.put(
        "/api/personas/salute",
        headers=auth,
        json={
            "label": "Chiara",
            "description": "Esami tiroide e referti familiari",
            "prompt": "Controlla sempre TSH e ferritina nei miei referti.",
            "color": "rose",
            "voice": "qwen3:serena",
            "avatar_url": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAAB",
        },
    )
    assert r_upd.status_code == 200
    upd_p = r_upd.json()["persona"]
    assert upd_p["label"] == "Chiara"
    assert upd_p["description"] == "Esami tiroide e referti familiari"
    assert "TSH e ferritina" in upd_p["prompt"]
    assert upd_p["color"] == "rose"
    assert upd_p["voice"] == "qwen3:serena"
    assert upd_p["avatar_url"].startswith("data:image/png")
    assert upd_p["customized"] is True
    assert personas.detect_explicit_agent_mention("@chiara guarda questi valori") == "salute"

    # 1b. Verifica gestione voci custom (VoiceDesign / Cloning store)
    import voice_engine, io, wave
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(b"\x00\x01" * 1200)
    saved_v = voice_engine.save_custom_voice_wav("Coach Rock", buf.getvalue(), source="voicedesign", ref_text="Ciao")
    assert saved_v["id"].startswith("clone:")
    assert voice_engine.is_known_voice_id(saved_v["id"]) is True
    r_cv = client.get("/api/voice/custom-voices", headers=auth)
    assert r_cv.status_code == 200
    assert any(v["id"] == saved_v["id"] for v in r_cv.json()["voices"])

    r_cv_upd = client.put(
        f"/api/voice/custom-voices/{saved_v['id']}",
        headers=auth,
        json={"name": "Coach Rock v2", "ref_text": "Nuova trascrizione"},
    )
    assert r_cv_upd.status_code == 200
    assert r_cv_upd.json()["voice"]["name"] == "Coach Rock v2"

    r_vm = client.get("/api/voice/manage", headers=auth)
    assert r_vm.status_code == 200
    assert r_vm.json()["qwen3_clone_size"] in ("1.7B", "0.6B")

    r_vis = client.post("/api/voice/visibility", headers=auth, json={"action": "keep_only_italian"})
    assert r_vis.status_code == 200
    r_vis_all = client.post("/api/voice/visibility", headers=auth, json={"action": "show_all"})
    assert r_vis_all.status_code == 200 and r_vis_all.json()["hidden_ids"] == []

    r_cv_del = client.delete(f"/api/voice/custom-voices/{saved_v['id']}", headers=auth)
    assert r_cv_del.status_code == 200 and r_cv_del.json()["deleted"] is True

    # 2. Migliora prompt (via LLM locale attivo o fallback template)
    r_imp = client.post(
        "/api/personas/improve-prompt",
        headers=auth,
        json={
            "persona_id": "salute",
            "name": "Salute",
            "description": "Controllo esami",
            "raw_prompt": "Voglio che confronti i miei esami rispetto al range.",
            "domain": "health",
            "local_only": True,
        },
    )
    assert r_imp.status_code == 200
    imp_data = r_imp.json()
    assert imp_data["source"] in ("llm", "template")
    assert len(imp_data["improved_prompt"].strip()) > 40

    # 3. Auto-classificazione memoria + `@tag` + recupero per singolo agente e handoff
    memory_manager.capture_explicit_memory_fast(
        "Ricordati che negli esami del sangue la mia ferritina e' 19 ng/mL",
        domain="global",
    )
    memory_manager.capture_explicit_memory_fast(
        "@coach Il mio massimale di squat attuale e' 125 kg",
        domain="global",
    )
    # Alias personale @TheRock -> coach (nome proprio dell'agente fitness)
    assert personas.detect_explicit_agent_mention("@TheRock ci sei?") == "coach"
    assert personas.detect_explicit_agent_mentions("@salute @TheRock controllate sonno e scheda") == ["salute", "coach"]
    merged = personas.merge_multi_agent_profiles(["salute", "coach"])
    assert "Chiara" in merged["label"] and "Personal Trainer" in merged["label"]
    assert "health" in merged["read_domains"] and "fitness" in merged["read_domains"]
    assert "health_get_summary" in merged["allowed_tools"] and "app_state_set" in merged["allowed_tools"]
    assert merged["local_only"] is True
    memory_manager.capture_explicit_memory_fast(
        "@TheRock Il mio massimale di panca testtherock e' 99 kg",
        domain="global",
    )
    # Info dichiarative su di sé nel dominio attivo: salvataggio deterministico
    memory_manager.capture_explicit_memory_fast(
        "Mi alleno 4 volte a settimana e peso circa 81 kg testfitness81",
        domain="fitness",
    )

    r_mem = client.get("/api/personas/salute/memories", headers=auth)
    assert r_mem.status_code == 200
    mems = r_mem.json()["memories"]
    assert any("ferritina" in m["content"].lower() for m in mems)

    r_coach_mem = client.get("/api/personas/coach/memories", headers=auth)
    assert r_coach_mem.status_code == 200
    assert any("125 kg" in m["content"] for m in r_coach_mem.json()["memories"])
    assert any("99 kg" in m["content"] for m in r_coach_mem.json()["memories"])
    assert any("81 kg" in m["content"] for m in r_coach_mem.json()["memories"])

    # Handoff automatico da chat generica usando la memoria di dominio!
    from routers import chat as chat_router

    prof, reason = chat_router._resolve_turn_persona(
        "Quanto avevo di ferritina negli esami?",
        "Quanto avevo di ferritina negli esami?",
        "default",
    )
    assert prof["id"] == "salute"
    assert reason

    # Handoff tramite tag esplicito `@casa`
    prof_tag, tag_reason = chat_router._resolve_turn_persona(
        "@casa quali prese smart ho configurato?",
        "@casa quali prese smart ho configurato?",
        "default",
    )
    assert prof_tag["id"] == "casa"
    assert "@casa" in (tag_reason or "")

    # Falso positivo: un messaggio generico non deve avviare il trainer palestra
    prof_generic, generic_reason = chat_router._resolve_turn_persona(
        "Ho finito la revisione del codice e devo fare il commit",
        "Ho finito la revisione del codice e devo fare il commit",
        "default",
    )
    assert prof_generic["id"] == "default"

    # 4. Ripristina profilo predefinito + cleanup memoria
    import database
    database.delete_memories_matching("testtherock")
    database.delete_memories_matching("testfitness81")
    target_id = next(m["id"] for m in mems if "ferritina" in m["content"].lower())
    r_del_m = client.delete(f"/api/personas/salute/memories/{target_id}", headers=auth)
    assert r_del_m.status_code == 200 and r_del_m.json()["deleted"] is True

    r_rst = client.delete("/api/personas/salute", headers=auth)
    assert r_rst.status_code == 200
    assert r_rst.json()["persona"]["customized"] is False


def _make_sine_wav_bytes(seconds: float = 2.0, freq: float = 440.0, rate: int = 24000) -> bytes:
    import io
    import wave
    import numpy as np

    t = np.linspace(0, seconds, int(rate * seconds), endpoint=False)
    pcm = (np.sin(2 * np.pi * freq * t) * 16000).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def test_voice_clone_trim_and_youtube_url_endpoints(client, auth, monkeypatch):
    import io
    import wave
    import voice_engine

    assert voice_engine.parse_timestamp_seconds("01:25") == 85.0
    assert voice_engine.parse_timestamp_seconds("1:02:03.5") == pytest.approx(3723.5)
    assert voice_engine.parse_timestamp_seconds("42.5") == pytest.approx(42.5)
    with pytest.raises(ValueError):
        voice_engine.parse_timestamp_seconds("-5")
    with pytest.raises(ValueError):
        voice_engine.parse_timestamp_seconds("not-a-time")

    raw_wav = _make_sine_wav_bytes(seconds=2.5)
    trimmed = voice_engine.normalize_audio_to_wav24k(
        raw_wav, max_seconds=0.8, start_seconds=0.3, clean_voice=True
    )
    with wave.open(io.BytesIO(trimmed), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getframerate() == 24000
        dur = wf.getnframes() / wf.getframerate()
        assert 0.5 <= dur <= 0.95

    # 1. Upload file con start_time + duration + clean_audio e riproduzione sample
    r_up = client.post(
        "/api/voice/custom-voices?name=TestClip&ref_text=ciao%20mondo&start_time=00:00.2&duration=3&clean_audio=true",
        headers={**auth, "Content-Type": "audio/wav"},
        content=raw_wav,
    )
    assert r_up.status_code == 200
    vid = r_up.json()["voice"]["id"]
    try:
        r_smp = client.get(f"/api/voice/custom-voices/{vid}/sample", headers=auth)
        assert r_smp.status_code == 200
        assert r_smp.content[:4] == b"RIFF"
    finally:
        client.delete(f"/api/voice/custom-voices/{vid}", headers=auth)

    # 2. Validazione URL su /from-url (rifiuta file:// e localhost)
    r_bad = client.post(
        "/api/voice/custom-voices/from-url",
        headers=auth,
        json={"url": "http://127.0.0.1:8000/test.mp4", "name": "BadUrl"},
    )
    assert r_bad.status_code == 400

    # 3. Estrazione URL YouTube mockata -> salvataggio & cleanup
    monkeypatch.setattr(
        voice_engine,
        "extract_youtube_voice_clip",
        lambda url, **kw: (_make_sine_wav_bytes(seconds=1.2), {"title": "Mock Interview", "start_seconds": 85.0}),
    )
    r_yt = client.post(
        "/api/voice/custom-voices/from-url",
        headers=auth,
        json={
            "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "name": "CoachYT",
            "start_time": "01:25",
            "duration": 10,
            "ref_text": "Spingi forte oggi",
            "clean_audio": True,
        },
    )
    assert r_yt.status_code == 200
    yt_data = r_yt.json()
    yt_id = yt_data["voice"]["id"]
    assert yt_data["voice"]["source"] == "youtube"
    assert yt_data["clip_meta"]["title"] == "Mock Interview"
    client.delete(f"/api/voice/custom-voices/{yt_id}", headers=auth)


def test_voice_style_presets_persistence_and_fx(client, auth):
    import personas as personas_mod
    import voice_engine

    # 1. Preset API + normalizzazione + directive prompt + FX FFmpeg su WAV
    r_st = client.get("/api/voice/styles", headers=auth)
    assert r_st.status_code == 200
    preset_ids = {p["id"] for p in r_st.json()["presets"]}
    assert {"naturale", "neutro", "serio", "ironico", "calmo", "energico"}.issubset(preset_ids)

    # Verifica anche retro-compatibilita' alias 'tars' -> 'neutro'
    vs = voice_engine.normalize_voice_style({"preset": "tars", "humor": 80, "speed": 0.96, "audio_fx": "intercom"})
    assert vs["preset"] == "neutro" and vs["humor"] == 80 and vs["timbre_only"] is True
    assert "neutral" in voice_engine.build_qwen3_style_instruct(vs).lower()

    wav = _make_sine_wav_bytes(seconds=1.0)
    fx_wav = voice_engine._apply_voice_style_fx(wav, speed=0.95, audio_fx="intercom")
    assert fx_wav[:4] == b"RIFF" and len(fx_wav) > 1000

    # 2. Persistenza su profilo agente + direttiva prompt + cleanup
    r_upd = client.put(
        "/api/personas/coach",
        headers=auth,
        json={"voice_style": vs},
    )
    assert r_upd.status_code == 200
    saved_vs = r_upd.json()["persona"]["voice_style"]
    assert saved_vs["preset"] == "neutro"
    assert saved_vs["humor"] == 80
    directive = personas_mod.build_voice_style_prompt_directive(r_upd.json()["persona"])
    assert "NEUTRO" in directive and "80%" in directive

    r_rst = client.delete("/api/personas/coach", headers=auth)
    assert r_rst.status_code == 200


def test_voice_pyav_decode_without_ffmpeg_and_minimal_profile_fallback(client, auth, monkeypatch):
    """Verifica il path audio reale via PyAV (eseguito, non saltato) e il fallback
    del profilo minimo (senza ffmpeg ne' PyAV): voce 503 con istruzioni, chat/API attive."""
    import builtins
    import io
    import sys
    import wave
    import voice_engine

    raw_wav = _make_sine_wav_bytes(seconds=1.5)

    # 1) Path audio reale tramite PyAV (forzando _find_ffmpeg -> None).
    monkeypatch.setattr(voice_engine, "_find_ffmpeg", lambda: None)
    pyav_wav = voice_engine.normalize_audio_to_wav24k(
        raw_wav, max_seconds=0.6, start_seconds=0.2, clean_voice=False
    )
    with wave.open(io.BytesIO(pyav_wav), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getframerate() == 24000
        dur = wf.getnframes() / wf.getframerate()
        assert 0.4 <= dur <= 0.75

    # 2) Profilo minimo simulato: mancano sia ffmpeg sia PyAV -> errore 503 con istruzioni,
    #    ma chat/conversazioni e /api/status restano pienamente operativi.
    real_import = builtins.__import__

    def _import_without_av(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "av" or name.startswith("av."):
            raise ModuleNotFoundError("No module named 'av'")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", _import_without_av)
    monkeypatch.delitem(sys.modules, "av", raising=False)

    with pytest.raises(voice_engine.AudioBackendUnavailableError) as exc_info:
        voice_engine.normalize_audio_to_wav24k(raw_wav, max_seconds=0.5)
    assert "requirements-audio.txt" in str(exc_info.value)

    r_unavail = client.post(
        "/api/voice/custom-voices?name=NoAudioEnv&ref_text=test",
        headers={**auth, "Content-Type": "audio/wav"},
        content=raw_wav,
    )
    assert r_unavail.status_code == 503
    assert "requirements-audio.txt" in r_unavail.json()["detail"]

    # La chat e lo stato sistema non devono essere bloccati nel profilo minimo.
    assert client.get("/api/status").status_code == 200
    assert client.get("/api/conversations", headers=auth).status_code == 200
