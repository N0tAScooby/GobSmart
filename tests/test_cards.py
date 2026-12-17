import pytest
from conftest import CONFIG

from gobsmart.config import Settings
from gobsmart.cards import Rules, Skip, Spoken, clean
from gobsmart.store import AnkiStore, CardData
from gobsmart.tts import chunks


@pytest.fixture
def speak(settings, collection):
    store, rules = AnkiStore(settings.collection_path), Rules(CONFIG)
    yield lambda name: rules.speak(store.card(collection[name]))
    store.close()


@pytest.mark.parametrize("name, reason", [
    ("image", "image in question"), ("context_image", "image in question"),
    ("occlusion", "image occlusion"), ("formula", "formula"), ("picture_answer", "answer has no text"),
])
def test_skips(speak, name, reason):
    assert speak(name) == Skip(reason)


def test_fields_become_speech(speak):
    spoken = speak("plain")
    assert isinstance(spoken, Spoken)
    assert [p.text for p in spoken.question] == ["Frage eins"]
    assert [p.text for p in spoken.answer] == ["A\nB"]


def test_direction_language_and_recording(speak):
    forward, backward = speak("to_es"), speak("to_de")
    assert (forward.question[0].lang, forward.answer[0].lang) == ("de", "es")
    assert forward.answer[0].media == "perro.mp3"
    assert (backward.question[0].lang, backward.answer[0].text) == ("es", "der Hund")
    assert backward.example[0].text == "El perro corre."


def test_cloze():
    card = CardData(1, 1, "Cloze", True, "D", {"Text": "{{c1::Eins}} und {{c2::zwei::Zahl}}"}, ["Text"])
    spoken = Rules(CONFIG).speak(card)
    assert spoken.question[0].text == "Eins und Zahl"
    assert spoken.answer[0].text == "Eins und zwei"


def test_clean_and_chunks():
    assert clean("<style>a{}</style>x &amp; y [sound:a.mp3] www.example.org") == "x & y"
    parts = chunks("Ein Satz. " * 500, size=100)
    assert all(len(p) <= 100 for p in parts) and " ".join(parts).count("Satz") == 500
    assert all(len(p) <= 10 for p in chunks("x" * 95, size=10))


def test_one_env_line_makes_everything_local(monkeypatch):
    for name, value in {"COMPOSE_PROFILES": "local", "TTS_BASE_URL": "https://hosted/v1", "TTS_API_KEY": "secret",
                        "TTS_MODEL": "m", "TTS_VOICE_DE": "v", "LLM_BASE_URL": "https://hosted/v1",
                        "LLM_MODEL": "l"}.items():
        monkeypatch.setenv(name, value)
    settings = Settings.from_env()
    for lang in ("de", "es", "en"):
        assert settings.endpoint(lang)["api_key"] == "local"
    assert settings.llm("rewrite")["local"] and settings.endpoint("explain")["api_key"] == "secret"
    monkeypatch.setenv("EXPLAIN_LOCAL", "true")
    settings = Settings.from_env()
    assert settings.llm("explain")["local"] and settings.endpoint("explain")["api_key"] == "local"
