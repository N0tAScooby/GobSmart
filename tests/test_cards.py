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
    for name, value in {"LOCAL_SERVICES": "pocket,piper,ollama", "TTS_BASE_URL": "https://hosted/v1", "TTS_API_KEY": "secret",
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


def test_local_voices_without_the_language_model(monkeypatch):
    for name, value in {"LOCAL_SERVICES": "pocket,piper", "TTS_BASE_URL": "https://hosted/v1", "TTS_API_KEY": "secret",
                        "TTS_MODEL": "m", "TTS_VOICE_DE": "v", "LLM_BASE_URL": "https://hosted/v1",
                        "LLM_API_KEY": "k", "LLM_MODEL": "l", "REWRITE": "true"}.items():
        monkeypatch.setenv(name, value)
    settings = Settings.from_env()
    assert settings.endpoint("de")["api_key"] == "local"   # the voices are local
    assert settings.choice("rewrite") == "hosted" and settings.choice("explain") == "hosted"   # no ollama running


def test_only_the_voices_a_deployment_runs_are_offered_by_default(monkeypatch):
    base = {"TTS_BASE_URL": "https://hosted/v1", "TTS_API_KEY": "secret", "TTS_MODEL": "m", "TTS_VOICE_DE": "v"}
    monkeypatch.setenv("TTS_ES_BASE_URL", "http://piper:8000/v1")   # as .env.example has it
    monkeypatch.setenv("TTS_ES_MODEL", "piper")
    monkeypatch.setenv("TTS_ES_VOICE", "es_ES-davefx-medium")
    for services, de, es in (("", "hosted", "hosted"), ("piper", "hosted", "piper:es_ES-davefx-medium"),
                             ("pocket", "pocket:juergen", "pocket:lola"), ("pocket,piper", "pocket:juergen", "piper:es_ES-davefx-medium")):
        for name, value in {**base, "LOCAL_SERVICES": services}.items():
            monkeypatch.setenv(name, value)
        settings = Settings.from_env()
        assert (settings.choice("speech_de"), settings.choice("speech_es")) == (de, es), services
        if not services:   # no Piper here: the Spanish override falls back to the provider
            assert settings.endpoint("es")["base_url"] == "https://hosted/v1"
