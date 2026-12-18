"""Anti-loop Live: il testo repetitivo viene tagliato alla 2a occorrenza."""
from voice_engine import truncate_repeated_sentences


def test_loop_tagliato_alla_seconda_repetizione():
    sent = "Eh, non so se ti piace le storie veloci. Ma c'era una volta, c'era un ragazzo che andava a scuola."
    text = " ".join([sent] * 6)
    out = truncate_repeated_sentences(text)
    assert out.count("storie veloci") == 2


def test_testo_normale_invariato():
    text = "Hello Alex. Today the market is sideways. Would you like me to analyze the portfolios?"
    assert truncate_repeated_sentences(text) == text


def test_ripetizione_sotto_soglia_invariata():
    text = "Il gatto dorme. Il gatto dorme sul tetto caldo."
    assert truncate_repeated_sentences(text) == text
