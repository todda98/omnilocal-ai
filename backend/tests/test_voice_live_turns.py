"""Test di regressione OL-09: isolamento turni voce live WebSocket.

Copre:
- Worker fittizio bloccato su A, annullamento, inizio/fine B, rilascio tardivo A
  (solo B riprodotto e salvato; A non viene riabilitato dal nuovo start).
- Terzo turno normale C dopo la sequenza A(annullato)->B(completato).
- Politica coda max 1 turno: terzo turno concorrente rifiutato con `busy`.
- Segnalazione esplicita audio oltre limite (niente troncamento silenzioso).
- Disconnessione client mentre il worker e' bloccato (niente sintesi ne' persistenza DB).
"""
import base64
import threading
import pytest

from routers import voice as voice_router
from conftest import TEST_TOKEN


def _install_fake_voice_env(monkeypatch, *, chat_fn, synth_fn=None):
    """Configura un ambiente vocale sintetico senza GPU ne' DB reale."""
    saved_messages = []
    touched_convs = []

    monkeypatch.setattr(
        voice_router,
        "get_settings",
        lambda: {
            "voice_language": "it",
            "omni_speaker": "edge:it-IT-IsabellaNeural",
            "omni_model": "Qwen/Qwen2.5-Omni-3B",
            "web_search": "off",
        },
    )
    monkeypatch.setattr(
        voice_router.qwen_omni_manager,
        "get_status",
        lambda: {"loaded": True, "state": "ready", "active_model": "Qwen/Qwen2.5-Omni-3B"},
    )
    monkeypatch.setattr(voice_router.qwen_omni_manager, "chat_audio_turn", chat_fn)
    monkeypatch.setattr(
        voice_router,
        "get_conversation",
        lambda cid: {"id": cid, "title": "Test"} if cid else None,
    )
    monkeypatch.setattr(voice_router, "get_messages", lambda cid: [])
    monkeypatch.setattr(
        voice_router,
        "add_message",
        lambda cid, role, content, **kw: saved_messages.append(
            {"cid": cid, "role": role, "content": content, **kw}
        ),
    )
    monkeypatch.setattr(
        voice_router,
        "touch_conversation",
        lambda cid: touched_convs.append(cid),
    )
    monkeypatch.setattr(
        voice_router.voice_engine,
        "synthesize_speech",
        synth_fn or (lambda text, rate, spk, lang: f"WAV:{text}".encode("utf-8")),
    )
    return saved_messages, touched_convs


def _ws_handshake(ws):
    ws.send_json({"type": "auth", "token": TEST_TOKEN})
    ready = ws.receive_json()
    assert ready["type"] == "ready"


def _collect_turn_until_done(ws):
    """Legge messaggi JSON e binari finche' non arriva `turn_done`."""
    events = []
    binaries = []
    while True:
        raw = ws.receive()
        if raw.get("bytes") is not None:
            binaries.append(raw["bytes"])
            continue
        if raw.get("text") is not None:
            import json
            msg = json.loads(raw["text"])
            events.append(msg)
            if msg.get("type") == "turn_done":
                break
    return events, binaries


def test_ol09_cancel_blocked_turn_a_then_run_b_and_third_turn_c(client, monkeypatch):
    """Worker bloccato su A -> cancel A -> start/end B -> rilascio tardivo A -> solo B riprodotto e salvato; poi turno C normale."""
    started_a = threading.Event()
    release_a = threading.Event()
    synth_calls = []

    def fake_chat_audio_turn(audio, mime, prompt, history, speaker, sys_prompt, max_tok, lang, on_event=None):
        if audio == b"AUDIO_A":
            if on_event:
                on_event({"text": "Token iniziale A. "})
            started_a.set()
            assert release_a.wait(timeout=5.0), "Timeout attesa rilascio A"
            if on_event:
                on_event({"text": "Token tardivo A."})
            return {
                "text": "Risposta tardiva A",
                "wav_b64": base64.b64encode(b"RAW_WAV_A").decode("ascii"),
                "duration_ms": 111,
                "model_id": "fake-omni",
            }
        if audio == b"AUDIO_B":
            if on_event:
                on_event({"text": "Risposta B"})
            return {
                "text": "Risposta B",
                "wav_b64": base64.b64encode(b"RAW_WAV_B").decode("ascii"),
                "duration_ms": 222,
                "model_id": "fake-omni",
            }
        if audio == b"AUDIO_C":
            if on_event:
                on_event({"text": "Risposta C"})
            return {
                "text": "Risposta C",
                "wav_b64": base64.b64encode(b"RAW_WAV_C").decode("ascii"),
                "duration_ms": 333,
                "model_id": "fake-omni",
            }
        raise AssertionError(f"Audio inatteso: {audio!r}")

    def fake_synth(text, rate, spk, lang):
        synth_calls.append(text)
        return f"WAV:{text}".encode("utf-8")

    saved_messages, _ = _install_fake_voice_env(monkeypatch, chat_fn=fake_chat_audio_turn, synth_fn=fake_synth)

    with client.websocket_connect("/api/voice/ws") as ws:
        _ws_handshake(ws)

        # 1) Avvia turno A e attendi che entri nel worker bloccato.
        ws.send_json({"type": "start", "mime": "audio/webm", "turn_id": "turn-A"})
        ws.send_bytes(b"AUDIO_A")
        ws.send_json({"type": "end", "conversation_id": "conv-1", "turn_id": "turn-A"})
        assert started_a.wait(timeout=3.0), "Il worker non ha avviato A"

        # 2) Annulla A mentre e' ancora bloccato nel worker.
        ws.send_json({"type": "cancel", "turn_id": "turn-A"})

        # Consuma eventuale token iniziale di A fino alla conferma `cancelled` di A.
        cancel_msg = None
        for _ in range(10):
            m = ws.receive_json()
            if m.get("type") == "cancelled":
                cancel_msg = m
                break
        assert cancel_msg is not None
        assert cancel_msg.get("turn_id") == "turn-A"

        # 3) Avvia e chiudi B mentre A e' ANCORA bloccato nel worker.
        ws.send_json({"type": "start", "mime": "audio/webm", "turn_id": "turn-B"})
        ws.send_bytes(b"AUDIO_B")
        ws.send_json({"type": "end", "conversation_id": "conv-1", "turn_id": "turn-B"})

        # 4) Rilascia tardivamente A.
        release_a.set()

        # 5) Ricevi gli eventi fino a turn_done: deve essere SOLO B, mai A!
        events_b, bins_b = _collect_turn_until_done(ws)
        results_b = [e for e in events_b if e.get("type") == "result"]
        assert len(results_b) == 1
        assert results_b[0].get("turn_id") == "turn-B"
        assert results_b[0]["assistant_text"] == "Risposta B"
        assert b"".join(bins_b) == b"WAV:Risposta B"
        assert all(e.get("turn_id") == "turn-B" for e in events_b if "turn_id" in e)
        assert not any("A" in str(e.get("text") or e.get("assistant_text") or "") for e in events_b)

        # A non deve essere stato sintetizzato ne' salvato in DB.
        assert synth_calls == ["Risposta B"]
        assistant_saved = [m["content"] for m in saved_messages if m["role"] == "assistant"]
        assert assistant_saved == ["Risposta B"]

        # 6) Terzo turno normale C: deve funzionare regolarmente.
        ws.send_json({"type": "start", "mime": "audio/webm", "turn_id": "turn-C"})
        ws.send_bytes(b"AUDIO_C")
        ws.send_json({"type": "end", "conversation_id": "conv-1", "turn_id": "turn-C"})
        events_c, bins_c = _collect_turn_until_done(ws)
        results_c = [e for e in events_c if e.get("type") == "result"]
        assert len(results_c) == 1
        assert results_c[0].get("turn_id") == "turn-C"
        assert results_c[0]["assistant_text"] == "Risposta C"
        assert b"".join(bins_c) == b"WAV:Risposta C"

    assistant_saved = [m["content"] for m in saved_messages if m["role"] == "assistant"]
    assert assistant_saved == ["Risposta B", "Risposta C"]


def test_ol09_busy_when_single_pending_slot_already_occupied(client, monkeypatch):
    """Politica coda max 1 turno: con A in corso e B accodato, un terzo `end` C riceve `busy` senza falsa acquisizione."""
    started_a = threading.Event()
    release_a = threading.Event()
    executed = []

    def fake_chat_audio_turn(audio, mime, prompt, history, speaker, sys_prompt, max_tok, lang, on_event=None):
        executed.append(audio)
        if audio == b"AUDIO_A":
            started_a.set()
            assert release_a.wait(timeout=5.0)
            return {"text": "Ok A", "wav_b64": "", "duration_ms": 10, "model_id": "fake-omni"}
        if audio == b"AUDIO_B":
            return {"text": "Ok B", "wav_b64": "", "duration_ms": 10, "model_id": "fake-omni"}
        raise AssertionError(f"C non doveva essere eseguito: {audio!r}")

    _install_fake_voice_env(monkeypatch, chat_fn=fake_chat_audio_turn)

    with client.websocket_connect("/api/voice/ws") as ws:
        _ws_handshake(ws)

        # Turno A in esecuzione
        ws.send_json({"type": "start", "mime": "audio/webm", "turn_id": "tA"})
        ws.send_bytes(b"AUDIO_A")
        ws.send_json({"type": "end", "conversation_id": "conv-1", "turn_id": "tA"})
        assert started_a.wait(timeout=3.0)

        # Turno B accodato (slot 1/1)
        ws.send_json({"type": "start", "mime": "audio/webm", "turn_id": "tB"})
        ws.send_bytes(b"AUDIO_B")
        ws.send_json({"type": "end", "conversation_id": "conv-1", "turn_id": "tB"})

        # Turno C rifiutato con `busy` (coda piena)
        ws.send_json({"type": "start", "mime": "audio/webm", "turn_id": "tC"})
        ws.send_bytes(b"AUDIO_C")
        ws.send_json({"type": "end", "conversation_id": "conv-1", "turn_id": "tC"})

        busy_msg = ws.receive_json()
        assert busy_msg["type"] == "busy"
        assert busy_msg.get("turn_id") == "tC"

        # Rilascia A -> completano A e poi B, mai C.
        release_a.set()
        ev_a, _ = _collect_turn_until_done(ws)
        ev_b, _ = _collect_turn_until_done(ws)
        assert any(e.get("type") == "result" and e.get("turn_id") == "tA" for e in ev_a)
        assert any(e.get("type") == "result" and e.get("turn_id") == "tB" for e in ev_b)

    assert executed == [b"AUDIO_A", b"AUDIO_B"]


def test_ol09_audio_buffer_overflow_signaled_explicitly(client, monkeypatch):
    """Audio oltre il limite massimo segnala errore esplicito e non avvia il worker su `end`."""
    called = []

    def fake_chat_audio_turn(audio, mime, prompt, history, speaker, sys_prompt, max_tok, lang, on_event=None):
        called.append(audio)
        return {"text": "Ok piccolo", "wav_b64": "", "duration_ms": 10, "model_id": "fake-omni"}

    _install_fake_voice_env(monkeypatch, chat_fn=fake_chat_audio_turn)
    monkeypatch.setattr(voice_router, "MAX_WS_AUDIO_BUF", 64)

    with client.websocket_connect("/api/voice/ws") as ws:
        _ws_handshake(ws)

        ws.send_json({"type": "start", "mime": "audio/webm", "turn_id": "t-big"})
        ws.send_bytes(b"x" * 40)
        ws.send_bytes(b"y" * 40)  # 80 > 64 -> overflow!
        err = ws.receive_json()
        assert err["type"] == "error"
        assert err.get("code") == "audio_too_large"
        assert err.get("turn_id") == "t-big"

        # `end` sul buffer in overflow non deve avviare il worker.
        ws.send_json({"type": "end", "conversation_id": "conv-1", "turn_id": "t-big"})

        # Un turno successivo entro il limite deve funzionare normalmente.
        ws.send_json({"type": "start", "mime": "audio/webm", "turn_id": "t-ok"})
        ws.send_bytes(b"SMALL_OK")
        ws.send_json({"type": "end", "conversation_id": "conv-1", "turn_id": "t-ok"})
        ev, _ = _collect_turn_until_done(ws)
        assert any(e.get("type") == "result" and e.get("turn_id") == "t-ok" for e in ev)

    assert called == [b"SMALL_OK"]


def test_ol09_disconnect_while_worker_blocked_skips_synthesis_and_db(client, monkeypatch):
    """Se il client si disconnette mentre il worker e' bloccato, al rilascio non sintetizza e non salva in DB."""
    started_a = threading.Event()
    release_a = threading.Event()
    finished_a = threading.Event()
    synth_calls = []

    def fake_chat_audio_turn(audio, mime, prompt, history, speaker, sys_prompt, max_tok, lang, on_event=None):
        started_a.set()
        try:
            assert release_a.wait(timeout=5.0)
            return {"text": "Risposta orfana", "wav_b64": "", "duration_ms": 50, "model_id": "fake-omni"}
        finally:
            finished_a.set()

    def fake_synth(text, rate, spk, lang):
        synth_calls.append(text)
        return b"WAV"

    saved_messages, _ = _install_fake_voice_env(monkeypatch, chat_fn=fake_chat_audio_turn, synth_fn=fake_synth)

    with client.websocket_connect("/api/voice/ws") as ws:
        _ws_handshake(ws)
        ws.send_json({"type": "start", "mime": "audio/webm", "turn_id": "t-disc"})
        ws.send_bytes(b"AUDIO_DISC")
        ws.send_json({"type": "end", "conversation_id": "conv-1", "turn_id": "t-disc"})
        assert started_a.wait(timeout=3.0)
        # Chiusura improvvisa del WebSocket mentre il worker e' bloccato.

    # Sblocca il worker dopo la disconnessione.
    release_a.set()
    assert finished_a.wait(timeout=3.0)
    # Nessuna sintesi ne' persistenza DB per il turno disconnesso.
    assert synth_calls == []
    assert saved_messages == []
