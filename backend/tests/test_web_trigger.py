"""Trigger ricerca web: attualita' colloquiale e richieste esplicite."""
from pc_agent_intent import classify_intent
from search import clean_search_query, should_search_web


def test_cosa_sta_succedendo_triggera_ricerca():
    q = "cosa sta succedendo a kimi antonelli? perchè tutti gli danno del fascista?"
    assert should_search_web(q) is True
    assert classify_intent(q, True, True) == "web_live"


def test_richiesta_esplicita_forza_web_live_anche_con_web_off():
    q = "cerca su internet il teorema dei 3 carabinieri"
    assert classify_intent(q, True, False) == "web_live"


def test_niente_ricerca_per_chiaccchere_e_locale():
    assert should_search_web("ciao come stai?") is False
    assert should_search_web("come mi chiamo?") is False
    assert should_search_web("spiegami il teorema del confronto") is False
    assert should_search_web("cosa sta succedendo nel mio progetto?") is False


def test_alias_carabinieri_nella_query_pulita():
    assert "due carabinieri" in clean_search_query("cerca il teorema dei 3 carabinieri")
