import io
import math
import wave
from array import array

import pytest

from gobsmart.languages import LANGUAGES, Language
from gobsmart.rewrite import keeps_numbers, prompt
from gobsmart.speakable import deck_title, speakable
from gobsmart.tts import LOUDNESS, RATE, level, segments, to_mp3


@pytest.mark.parametrize("lang,text,said", [
    ("de", "300 mg/dl", "dreihundert mg dl"),
    ("de", "Die Determinante = 0 ist", "Die Determinante gleich null ist"),
    ("de", "0,12s bei 50mm/s!!!", "null Komma eins zwei s bei fünfzig mm s!"),
    ("de", "a_k <= b_k", "Ah Kah kleiner gleich Beh Kah"),
    ("de", "Summe über b Index k, a Index 0, von k gleich 0 bis n", "Summe über Beh Kah, Ah null, von Kah gleich null bis Enn"),
    ("de", "z.B. die x-Achse, 5 m hoch", "z.B. die x-Achse, fünf m hoch"),
    ("de", "1.000 Fälle, 5-10 Tage", "eintausend Fälle, fünf bis zehn Tage"),
    ("en", "Water boils at 100 °C.", "Water boils at one hundred degrees C."),
    ("es", "el 50%", "el cincuenta por ciento"),
    ("de", "Ganz normaler Satz.", "Ganz normaler Satz."),
])
def test_digits_and_signs_become_words(lang, text, said):
    assert speakable(text, lang) == said


def test_latex_left_by_a_failed_rewrite_has_no_signs():
    said = speakable(r"\[\sum_{k=1}^{\infty} \frac{1}{k}\]", "de")
    assert not set(said) & set("\\[]{}_^=0123456789") and "unendlich" in said and "eins durch Kah" in said and "Index" not in said


def test_deck_names_are_a_sentence():
    assert deck_title("Mathe I", "de") == "Stapel: Mathe eins."
    assert deck_title("Mathe 1", "en") == "Deck: Mathe one."


def test_the_number_check_accepts_the_number_as_a_word():
    assert keeps_numbers("Determinante = 0", "Determinante gleich null")
    assert not keeps_numbers("0,12 s", "null Komma eins Sekunden")


def test_foreign_words_go_to_their_own_voice():
    assert segments("Die <en>Reporting</en>phase, dann <es>por supuesto</es>.", "de") == [
        ("Die", "de"), ("Reporting", "en"), ("phase, dann", "de"), ("por supuesto", "es")]
    assert segments("<en>supposed</en>; <es>por supuesto</es>: <en>of course</en>", "de") == [
        ("supposed", "en"), ("por supuesto", "es"), ("of course", "en")]
    assert segments("Ein <en>Server</en>.", "de", lambda lang: lang == "de") == [("Ein Server", "de")]
    assert segments("Ganz normal. Wirklich.", "de") == [("Ganz normal. Wirklich.", "de")]


def test_a_language_added_to_the_registry_is_picked_up(monkeypatch):
    monkeypatch.setitem(LANGUAGES, "fr", Language("French", "Bonjour.", {",": "virgule", "deck": "Paquet", "%": "pour cent"}))
    assert segments("Das <fr>Bonjour</fr>", "de") == [("Das", "de"), ("Bonjour", "fr")]
    assert "<fr></fr> (French)" in prompt()
    assert speakable("50%", "fr") == "cinquante pour cent"


def test_signs_and_formula_layout_commands():
    assert speakable("§ 13 gilt", "de") == "Paragraph dreizehn gilt"
    said = speakable(r"\(\begin{align}\int f \,d\textcolor{cyan}x\end{align}\)", "en")
    assert "align" not in said and "cyan" not in said and "x" in said


def clip(amplitude, rate, silence=0.4):
    out = io.BytesIO()
    with wave.open(out, "wb") as target:
        target.setnchannels(1), target.setsampwidth(2), target.setframerate(rate)
        quiet = [0] * int(rate * silence)
        tone = [int(amplitude * math.sin(i / 5)) for i in range(rate)]
        target.writeframes(array("h", quiet + tone + quiet).tobytes())
    return out.getvalue()


@pytest.mark.parametrize("amplitude, rate", [(900, 22050), (25000, 24000), (6000, 16000)])
def test_clips_of_different_voices_end_up_equally_loud_and_without_silent_ends(amplitude, rate):
    with wave.open(io.BytesIO(clip(amplitude, rate))) as source:
        samples = level(array("h", source.readframes(source.getnframes())), rate)
    seconds = len(samples) / RATE
    loud = [v for v in samples if abs(v) > 100]
    assert 1.0 <= seconds < 1.15   # one second of sound, 0.8 s of silence gone
    assert abs((sum(v * v for v in loud) / len(loud)) ** .5 - LOUDNESS) < LOUDNESS * .1
    assert to_mp3(clip(amplitude, rate))


def test_a_chain_of_arrows_is_told_step_by_step():
    assert speakable("Vene → Vorhof →\nKammer -> Lunge", "de") == "Vene, dann Vorhof, dann Kammer, dann Lunge"
    assert speakable("a → b → c", "en") == "a, then b, then c"
    assert speakable("Rolle -> Client", "de") == "Rolle, Client"  # a single arrow is just a pause
