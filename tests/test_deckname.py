"""Deck names are read in their own language."""

import json

import httpx
import pytest

from gobsmart.deckname import DeckNames, guess
from gobsmart.state import State


@pytest.mark.parametrize("name, lang", [
    ("Grundlagen der Botanik", "de"), ("Französisch B2", "de"), ("Bäume und Sträucher", "de"),
    ("Intro to Gardening", "en"), ("Bird Watching", "en"), ("Vocabulario", "es"),
])
def test_clear_signs_decide_without_a_model(name, lang):
    assert guess(name, "en" if lang != "en" else "de") == lang


@pytest.mark.parametrize("name", ["XY7", "Kanban", "B 2"])
def test_a_name_without_signs_keeps_the_interface_language(name):
    assert guess(name, "de") == "de" and guess(name, "en") == "en"


def test_the_model_is_asked_once_and_its_answer_wins(settings, tmp_path):
    asked = []

    def reply(request):
        names = json.loads(json.loads(request.read())["messages"][1]["content"])["names"]
        asked.append(names)
        content = json.dumps({"languages": dict.fromkeys(names, "en")})
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    settings.choices["rewrite"] = "local"
    names = DeckNames(settings, State(tmp_path / "s.db"), httpx.Client(transport=httpx.MockTransport(reply)))
    assert names.language("Botanik") == "de"   # nothing known yet
    names.learn(["Botanik", "Pilze"])
    names.learn(["Botanik", "Pilze"])
    assert asked == [["Botanik", "Pilze"]] and names.language("Botanik") == "en"
