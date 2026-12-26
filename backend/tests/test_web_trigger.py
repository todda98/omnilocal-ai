"""Trigger ricerca web: attualita' colloquiale e richieste esplicite."""
from pc_agent_intent import classify_intent, wants_computer_control
from search import (
    build_contextual_search_query,
    clean_search_query,
    is_meta_followup_or_web_challenge,
    should_search_web,
)


def test_cosa_sta_succedendo_triggera_ricerca():
    q = "cosa sta succedendo a kimi antonelli? perchè tutti gli danno del fascista?"
    assert should_search_web(q) is True
    assert classify_intent(q, True, True) == "web_live"


def test_richiesta_esplicita_forza_web_live_anche_con_web_off():
    q = "cerca su internet il teorema dei 3 carabinieri"
    assert classify_intent(q, True, False) == "web_live"


def test_ricerca_volo_in_linguaggio_naturale_va_sul_web_non_agente_pc():
    q = "ciao ho bisogno ch emi cerchi un volo su skyscanner da treviso a madrid per domani"
    assert classify_intent(q, True, True) == "web_live"
    assert wants_computer_control(q) is False
    assert classify_intent("cercami un volo da treviso a madrid per domani", True, True) == "web_live"


def test_controllo_pc_solo_se_richiesto_esplicitamente():
    assert wants_computer_control("apri paint e disegna un quadrato") is True
    assert wants_computer_control("disegnami una casa su paint") is True
    assert wants_computer_control("disegnamiuna casa su paint") is True
    assert wants_computer_control("controlla il computer e clicca su X") is True
    assert wants_computer_control("cercami un volo da treviso a madrid per domani") is False
    assert wants_computer_control("disegna un logo in svg") is False
    assert wants_computer_control("che tempo fa a Treviso") is False


def test_azioni_sistema_riconosciute_come_pc_agent():
    assert classify_intent("ora alza la luminosità al massimo", True, True) == "pc_agent"
    assert classify_intent("metti il tema scuro", True, True) == "pc_agent"
    assert classify_intent("calcola il volume di un cilindro", True, True) == "chat_direct"


def test_controllo_pc_non_dirottato_a_persona_ristretta():
    from routers import chat as chat_router

    q = "Usa il controllo del PC: apri Blocco note, scrivi 5 righe numerate di impegni di lavoro, salva sul Desktop come prova_pc.txt"
    prof, reason = chat_router._resolve_turn_persona(q, q, "default")
    assert prof["id"] == "default"
    assert prof.get("allowed_tools") is None
    assert reason is None


def test_stopwords_non_fanno_scattare_handoff_fitness():
    import pytest
    memory_manager = pytest.importorskip("memory_manager", reason="OmniLocal Pro module required")

    q = "Usa il controllo del PC: apri Blocco note, scrivi 5 righe numerate di impegni di lavoro"
    memory = "L'utente ha la psoriasi e segue un'alimentazione che tenga conto del controllo dell'infiammazione"
    assert len(memory_manager._tokenize_query(q) & memory_manager._tokenize_query(memory)) < 2


def test_niente_ricerca_per_chiaccchere_e_locale():
    assert should_search_web("ciao come stai?") is False
    assert should_search_web("come mi chiamo?") is False
    assert should_search_web("spiegami il teorema del confronto") is False
    assert should_search_web("cosa sta succedendo nel mio progetto?") is False


def test_alias_carabinieri_nella_query_pulita():
    assert "due carabinieri" in clean_search_query("cerca il teorema dei 3 carabinieri")


def test_meta_followup_and_web_challenge_resolve_prior_topic():
    assert is_meta_followup_or_web_challenge("quindi?") is True
    assert is_meta_followup_or_web_challenge("si che hai accesso ad internet") is True
    assert is_meta_followup_or_web_challenge("come vedi il web è attivo") is True

    history = [
        {"role": "user", "content": "riassunto della giornata di oggi sui mercati finanziari"},
        {"role": "assistant", "content": ""},
        {"role": "user", "content": "quindi?"},
    ]
    resolved = build_contextual_search_query("si che hai accesso ad internet", history)
    assert "mercati finanziari" in resolved.lower()
    assert "accesso" not in resolved.lower()
