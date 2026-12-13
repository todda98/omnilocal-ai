"""Alias noti nella query di ricerca: nomi citati dall'utente con numero sbagliato."""
from search import clean_search_query


def test_teorema_tre_carabinieri_normalizzato():
    q = clean_search_query("cerca il teorema dei 3 carabinieri")
    assert "due carabinieri" in q
    assert "confronto" in q
    assert "3 carabinieri" not in q


def test_teorema_carabinieri_senza_numero():
    q = clean_search_query("teorema dei carabinieri sui limiti")
    assert q.startswith("teorema del confronto dei due carabinieri")


def test_altre_query_invariate():
    assert clean_search_query("cerca notizie su Marte oggi") == "Marte oggi"
