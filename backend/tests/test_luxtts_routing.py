"""Unit test per LuxTTS optional engine & language-aware TTS routing."""
import sys
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import lux_tts_engine
import voice_engine


def test_luxtts_voices_in_catalog():
    voices = voice_engine.list_available_voices(include_hidden=True)
    ids = {v["id"] for v in voices}
    assert "luxtts:auto" in ids
    assert "luxtts:en-studio" in ids
    assert lux_tts_engine.luxtts_manager.get_status()["license"] == "Apache-2.0"


def test_luxtts_auto_routes_italian_to_multilingual_edge_and_english_to_luxtts():
    with (
        patch.object(lux_tts_engine.luxtts_manager, "is_installed", return_value=True),
        patch.object(lux_tts_engine.luxtts_manager, "synthesize", return_value=b"LUXWAV") as mock_lux,
        patch.object(voice_engine, "_synthesize_edge_tts_wav", return_value=b"EDGEWAV") as mock_edge,
        patch.object(voice_engine, "_apply_voice_style_fx", side_effect=lambda wav, **kw: wav),
    ):
        # Italiano con luxtts:auto -> NON chiama LuxTTS (che e' EN), usa Edge Neural IT
        out_it = voice_engine.synthesize_speech("Ciao Matteo!", voice="luxtts:auto", language="it")
        assert out_it == b"EDGEWAV"
        mock_lux.assert_not_called()
        mock_edge.assert_called_once()

        mock_edge.reset_mock()
        # Inglese con luxtts:auto -> chiama LuxTTS
        out_en = voice_engine.synthesize_speech("Hello Matteo!", voice="luxtts:auto", language="en")
        assert out_en == b"LUXWAV"
        mock_lux.assert_called_once()
        mock_edge.assert_not_called()


def test_luxtts_fail_open_fallback_when_not_installed():
    with (
        patch.object(lux_tts_engine.luxtts_manager, "is_installed", return_value=False),
        patch.object(voice_engine, "_synthesize_edge_tts_wav", return_value=b"EDGEWAV_EN") as mock_edge,
        patch.object(voice_engine, "_apply_voice_style_fx", side_effect=lambda wav, **kw: wav),
    ):
        out = voice_engine.synthesize_speech("Hello world", voice="luxtts:en-studio", language="en")
        assert out == b"EDGEWAV_EN"
        mock_edge.assert_called_once()
