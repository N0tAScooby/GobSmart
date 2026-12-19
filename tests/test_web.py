"""The front end has no test runner of its own; this catches a button or command without an action."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = next((p for p in (ROOT / "app" / "web", ROOT / "web") if p.is_dir()), ROOT / "web")


@pytest.mark.skipif(not WEB.is_dir(), reason="web files are not in this image")
def test_every_button_and_voice_command_has_an_action():
    script = (WEB / "app.js").read_text()
    body = script[script.index("const actions = {"):script.index("\nfunction listButton")]
    actions = set(re.findall(r"^  (?:async )?(\w+)(?:\(|:|,)", body, re.M))
    buttons = set(re.findall(r'data-action="(\w+)"', (WEB / "index.html").read_text()))
    voice = (WEB / "voice.js").read_text()
    words = voice[voice.index("const LANGUAGES"):voice.index("export function grammar")]
    commands = set(re.findall(r"(\w+): \['", words)) - {"resume"}
    assert buttons - actions == set() and commands - actions == set()


@pytest.mark.skipif(not WEB.is_dir(), reason="web files are not in this image")
def test_the_spoken_notices_are_shipped_in_every_language():
    worker = (WEB / "sw.js").read_text()
    for name, lang in ((n, l) for n in ("noaudio", "again", "hard", "good", "easy") for l in ("de", "en")):
        clip = f"sounds/{name}-{lang}.mp3"
        assert (WEB / clip).stat().st_size > 1000 and clip in worker
