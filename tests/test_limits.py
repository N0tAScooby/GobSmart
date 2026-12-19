"""Small machines: what the voice server detects, what the owner can override, and how pre-generation behaves."""

import json
import sys
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from conftest import TOKEN
from gobsmart.languages import LANGUAGES
from gobsmart.main import create_app
from gobsmart.pregen import Pregen
from gobsmart.tts import Speech, SpeechError

ROOT = Path(__file__).resolve().parents[1]
POCKET = next((p for p in (ROOT / "pocket", ROOT / "pocket_files") if (p / "limits.py").is_file()), None)


@pytest.fixture
def limits():
    if POCKET is None:
        pytest.skip("pocket/ is not in this image")
    sys.path.insert(0, str(POCKET))
    import limits as module
    yield module
    sys.path.remove(str(POCKET))


def test_a_two_core_two_gb_machine_gets_one_copy_with_one_language(limits):
    found = limits.detect(cpus=2, limit=None, available=2.0)
    assert (found["workers"], found["models"]) == (1, 1)


def test_a_container_limit_counts_not_the_host(limits):
    found = limits.detect(cpus=16, limit=2.147e9, available=30)
    assert (found["workers"], found["models"]) == (1, 2)   # 16 cores and 30 GB free, but 2 GB allowed


def test_a_big_machine_keeps_every_language_loaded(limits):
    found = limits.detect(cpus=16, limit=None, available=15.8)
    assert (found["workers"], found["models"]) == (4, 3)


def test_never_less_than_one_copy_and_one_language(limits):
    found = limits.detect(cpus=1, limit=0.5e9, available=0.3)
    assert (found["workers"], found["models"]) == (1, 1)


def test_the_owner_overrides_only_what_is_set(limits):
    detected = {"workers": 1, "models": 1}
    assert limits.choose(detected) == detected
    assert limits.choose(detected, workers="3") == {"workers": 3, "models": 1}
    assert limits.choose(detected, "", 2) == {"workers": 1, "models": 2}


def test_cgroup_files_are_read(limits, tmp_path):
    assert limits.memory_limit(str(tmp_path)) is None
    (tmp_path / "memory.max").write_text("max\n")
    assert limits.memory_limit(str(tmp_path)) is None
    (tmp_path / "memory.max").write_text("2147483648\n")
    assert limits.memory_limit(str(tmp_path)) == 2147483648
    (tmp_path / "cpu.max").write_text("150000 100000\n")
    assert limits.cpu_limit(str(tmp_path)) == 1.5


def local_app(settings, seen):
    """The app with its voice and the voice server's status both answered by a fake."""
    def provider(request):
        seen.append((request.method, request.url.path, dict(request.headers)))
        if request.url.path == "/status":
            return httpx.Response(200, json={"detected": {"workers": 1, "models": 1}, "using": {"workers": 1, "models": 1},
                                             "usable_gb": 1.4, "cpus": 2.0, "limit_gb": None})
        return httpx.Response(200, content=b"mp3")

    settings.local = True
    settings.choices["speech_de"] = "pocket:juergen"
    return create_app(settings, Speech(settings, httpx.Client(transport=httpx.MockTransport(provider))))


def test_the_settings_page_override_is_stored_and_sent_with_every_request(settings, collection):
    seen = []
    with TestClient(local_app(settings, seen), headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        info = client.get("/api/speech-limits").json()
        assert info["running"] and info["detected"] == {"workers": 1, "models": 1}
        assert info["override"] == {"workers": 0, "models": 0}
        reply = client.post("/api/speech-limits", json={"workers": 2, "models": 3}).json()
        assert reply["override"] == {"workers": 2, "models": 3}
        status = [h for m, p, h in seen if p == "/status"][-1]
        assert status["x-speech-workers"] == "2" and status["x-speech-models"] == "3"
        client.post("/api/speech-limits", json={"workers": 0, "models": 0})
        assert client.get("/api/speech-limits").json()["override"] == {"workers": 0, "models": 0}
        assert "x-speech-workers" not in [h for m, p, h in seen if p == "/status"][-1]


def test_without_a_voice_server_the_limits_page_says_so(settings, collection):
    app = create_app(settings, Speech(settings, httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500)))))
    with TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        assert client.get("/api/speech-limits").json()["running"] is False


class FakeSpeech:
    def __init__(self, workers=1, live=False):
        self.made, self.count, self.is_live = [], workers, live

    def generator(self, lang): return ""
    def cached(self, text, lang, backend=""): return False
    def free(self, lang, backend=""): return True
    def workers(self): return self.count
    def live(self): return self.is_live

    def audio(self, text, lang, backend=""):
        self.made.append((text, lang))


class FakeStore:
    def upcoming(self, days): return [1, 2, 3]


class FakeState:
    def skipped(self): return {}


def test_pregeneration_does_one_language_after_the_other(settings):
    cards = {1: [("hola", "es"), ("hallo", "de")], 2: [("adiós", "es"), ("tschüss", "de")], 3: [("hola", "es"), ("hi", "en")]}
    speech = FakeSpeech(workers=2)
    job = Pregen(settings, FakeStore(), FakeState(), speech, lambda card_id, rewrite=True: cards[card_id], lambda: [("Stapel", "de")])
    status = job.run(2, 1000)
    languages = [lang for _, lang in speech.made]
    assert languages == sorted(languages)                         # no switching back and forth
    assert len(speech.made) == len(set(speech.made)) == 6          # each file once
    assert status["phase"] == "speech" and status["files"] == 6


def test_a_single_copy_waits_for_a_running_review(settings, monkeypatch):
    speech = FakeSpeech(workers=1, live=True)
    job = Pregen(settings, FakeStore(), FakeState(), speech, lambda card_id, rewrite=True: [(f"card {card_id}", "de")])
    sleeps = []

    def sleep(seconds):   # the review ends after two waits
        sleeps.append(seconds)
        speech.is_live = len(sleeps) < 3

    monkeypatch.setattr("gobsmart.pregen.time.sleep", sleep)
    job.run(2, 1000)
    assert len(sleeps) >= 3 and len(speech.made) == 3


# --- moving generated speech between installations ---

def installation(tmp_path, name):
    from conftest import CONFIG
    from gobsmart.config import Settings
    from gobsmart.state import State
    folder = tmp_path / name
    folder.mkdir()
    settings = Settings(data_dir=folder, app_token=TOKEN, cards_config=CONFIG, tts_base_url="http://tts.invalid/v1",
                        tts_api_key="k", tts_model="m", tts_voices={"de": "vd"}, ui_lang="de")
    return settings, State(folder / "gobsmart.db")


def test_exported_speech_is_found_again_on_the_other_machine(tmp_path):
    import io
    from gobsmart.transfer import export_archive, import_archive
    strong, strong_state = installation(tmp_path, "strong")
    small, small_state = installation(tmp_path, "small")
    made = Speech(strong, httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, content=b"mp3-bytes"))))
    made.audio("Guten Tag", "de")
    strong_state.put_rewrite("a" * 64, '["Guten Tag"]')
    strong_state.set_choice("speech_de", "hosted")
    assert not Speech(small).cached("Guten Tag", "de")

    archive = io.BytesIO()
    summary = export_archive(strong, strong_state, archive)
    assert summary["files"] == 1 and summary["rewrites"] == 1
    archive.seek(0)
    result = import_archive(small, small_state, archive)
    assert result["files"] == 1 and result["rewrites"] == 1 and result["choices"] == 0   # settings only on request
    assert Speech(small).cached("Guten Tag", "de")
    assert small_state.get_rewrite("a" * 64) == '["Guten Tag"]'
    archive.seek(0)
    again = import_archive(small, small_state, archive)   # the same upload once more adds nothing
    assert again["files"] == 0 and again["skipped"] == 1 and again["rewrites"] == 0

    archive.seek(0)
    again = import_archive(small, small_state, archive, use_settings=True)
    assert again["files"] == 0 and again["skipped"] == 1 and small_state.choices()["speech_de"] == "hosted"


def test_the_card_rules_travel_with_the_audio(tmp_path):
    """They decide what is read, so without them the other side looks for other clips."""
    import io
    import tarfile
    from gobsmart.transfer import add_bytes, export_archive, import_archive
    rules = b'[[notetype]]\nmatch = "Mine"\ncards = [{ question = ["A"], answer = ["B"] }]\n'
    here, here_state = installation(tmp_path, "strong")
    (here.data_dir / "cards.toml").write_bytes(rules)
    archive = io.BytesIO()
    export_archive(here, here_state, archive)

    def bring(settings, state, data, use_settings=False):
        return import_archive(settings, state, io.BytesIO(data), use_settings)

    there, state = installation(tmp_path, "small")
    own = there.data_dir / "cards.toml"
    assert bring(there, state, archive.getvalue())["rules"] == "taken" and own.read_bytes() == rules
    assert bring(there, state, archive.getvalue())["rules"] == ""
    own.write_bytes(b"exclude_decks = []\n")   # its own rules: replaced only when asked
    assert bring(there, state, archive.getvalue())["rules"] == "kept" and own.read_bytes() == b"exclude_decks = []\n"
    assert bring(there, state, archive.getvalue(), use_settings=True)["rules"] == "taken" and own.read_bytes() == rules

    for broken in (b"not toml [", b'[[notetype]]\nname = "no match"\n', b"notetype = 3\n"):
        bad = io.BytesIO()
        with tarfile.open(fileobj=bad, mode="w") as tar:
            add_bytes(tar, "meta.json", b"{}")
            add_bytes(tar, "cards.toml", broken)
        result = bring(there, state, bad.getvalue(), use_settings=True)
        assert result["rejected"] == 1 and own.read_bytes() == rules


@pytest.mark.parametrize("allowed", [True, False])
def test_reviews_ask_the_language_model_only_when_making_is_allowed(settings, collection, allowed):
    from gobsmart.rewrite import Rewriter
    from gobsmart.state import State
    asked = []

    def llm(request):
        items = json.loads(json.loads(request.read())["messages"][1]["content"])["items"]
        asked.append(items)
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(
            {"items": [i["text"] for i in items]})}}]})

    settings.rewrite, settings.llm_base_url = True, "http://llm.invalid/v1"
    settings.llm_api_key, settings.llm_model = "k", "m"
    state = State(settings.data_dir / "gobsmart.db")
    state.set_choice("live", "on" if allowed else "off")
    app = create_app(settings, Speech(settings, httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, content=b"mp3")))), Rewriter(settings, state, httpx.Client(transport=httpx.MockTransport(llm))))
    with TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        deck = next(d for d in client.get("/api/decks").json() if d["name"] == "T")
        shown = client.post("/api/session", json={"deck_id": deck["id"]}).json()
    if allowed:
        assert asked and shown["card"]["id"] == collection["formula"]
    else:   # nothing is asked; a formula without a stored rewrite is left out, not read raw
        assert not asked and shown["card"]["id"] != collection["formula"] and shown["skipped"]["formula"] == 1


def test_an_archive_cannot_write_anywhere_else(tmp_path):
    import io
    import tarfile
    from gobsmart.transfer import import_archive
    settings, state = installation(tmp_path, "target")
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w") as tar:
        for name in ("../escape.mp3", "audio/../../escape.mp3", "audio/notahash.mp3", "audio/" + "f" * 64 + ".exe", "etc/passwd"):
            info = tarfile.TarInfo(name)
            info.size = 3
            tar.addfile(info, io.BytesIO(b"bad"))
        link = tarfile.TarInfo("audio/" + "e" * 64 + ".mp3")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        tar.addfile(link)
    archive.seek(0)
    with pytest.raises(ValueError):   # no meta.json: it is not ours at all
        import_archive(settings, state, archive)
    assert list(tmp_path.rglob("escape.mp3")) == [] and list((settings.data_dir / "audio").iterdir()) == []


@pytest.mark.parametrize("rewriting", ["local", "hosted"])
def test_a_machine_with_no_local_services_plays_what_the_strong_one_made(settings, collection, tmp_path, rewriting):
    """The real use: local voice and local rewriting on the laptop, nothing local running on the small server."""
    import io
    import shutil
    from gobsmart.rewrite import Rewriter
    from gobsmart.state import State
    from gobsmart.transfer import export_archive, import_archive

    def llm(request):
        items = json.loads(json.loads(request.read())["messages"][1]["content"])["items"]
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(
            {"items": ["gesprochen: " + i["text"] for i in items]})}}]})

    # The laptop: Pocket and Ollama are up; every speech request is answered with a clip.
    settings.local, settings.ollama = True, rewriting == "local"
    if rewriting == "hosted":   # a provider rewrites on the laptop; the server has its model name, no key
        settings.rewrite, settings.llm_base_url = True, "http://llm.invalid/v1"
        settings.llm_api_key, settings.llm_model = "k", "hosted-model"
    # ... and nothing was ever picked on the settings page: these are its defaults
    laptop_state = State(settings.data_dir / "gobsmart.db")
    laptop = create_app(settings, Speech(settings, httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, content=b"mp3" + r.read())))), Rewriter(settings, laptop_state, httpx.Client(transport=httpx.MockTransport(llm))))
    with TestClient(laptop, headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        client.post("/api/pregen", json={"days": -1, "max_chars": 100000})
        for _ in range(200):
            if not client.get("/api/pregen").json()["running"]:
                break
            time.sleep(0.05)
        assert client.get("/api/pregen").json()["files"] > 0
    archive = io.BytesIO()
    export_archive(settings, laptop_state, archive)
    laptop.state.store.close()

    # The small server: the same collection and .env, no local profiles, and any call out is an error.
    from conftest import CONFIG
    from gobsmart.config import Settings
    folder = tmp_path / "small"
    folder.mkdir()
    shutil.copytree(settings.data_dir, folder, dirs_exist_ok=True, ignore=shutil.ignore_patterns("audio", "gobsmart.db*"))
    small = Settings(data_dir=folder, app_token=TOKEN, cards_config=CONFIG, ui_lang="de", rewrite=False,
                     llm_model=settings.llm_model)
    assert not small.local and not small.ollama
    small_state = State(folder / "gobsmart.db")
    archive.seek(0)
    assert import_archive(small, small_state, archive, use_settings=True)["files"] > 0
    assert "explain" not in small_state.choices()   # the server has no Ollama to point it at
    small.choices.update(small_state.choices())

    def nothing_else_is_called(request):
        raise AssertionError(f"a request went out: {request.url}")

    plain = httpx.Client(transport=httpx.MockTransport(nothing_else_is_called))
    app = create_app(small, Speech(small, plain), Rewriter(small, small_state, plain))
    with TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        deck = next(d for d in client.get("/api/decks").json() if d["name"] == "T")
        card = client.post("/api/session", json={"deck_id": deck["id"]}).json()["card"]
        reply = client.get(f"/api/audio/{card['question'][0]['audio'][0]}")
        assert reply.status_code == 200 and reply.content.startswith(b"mp3")
        assert b"gesprochen: " in reply.content   # the rewritten text, played from the imported file
    app.state.store.close()


def test_a_character_limit_is_spent_in_card_order_not_language_order(settings):
    class Paid(FakeSpeech):
        def free(self, lang, backend=""): return False

    cards = {1: [("hola", "es")], 2: [("hallo", "de")], 3: [("hi", "en")]}
    speech = Paid(workers=1)
    Pregen(settings, FakeStore(), FakeState(), speech, lambda card_id, rewrite=True: cards[card_id]).run(2, 10)
    assert speech.made == [("hola", "es"), ("hallo", "de")]   # 10 characters: the first cards, whatever their language


# --- the same, through the web interface ---

def web_installation(tmp_path, name, settings_template):
    import dataclasses
    folder = tmp_path / name
    folder.mkdir()
    settings = dataclasses.replace(settings_template, data_dir=folder, choices={})
    speech = Speech(settings, httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, content=b"clip"))))
    return settings, speech, create_app(settings, speech)


def test_audio_moves_through_the_web_interface(settings, tmp_path):
    headers = {"Authorization": f"Bearer {TOKEN}"}
    one, speech_one, app_one = web_installation(tmp_path, "one", settings)
    two, speech_two, app_two = web_installation(tmp_path, "two", settings)
    speech_one.audio("Guten Morgen", "de")
    with TestClient(app_one) as source, TestClient(app_two) as target:
        assert source.get("/api/transfer/export").status_code == 401   # not without the key
        archive = source.get("/api/transfer/export", headers=headers)
        assert archive.status_code == 200 and archive.headers["content-type"] == "application/x-tar"
        assert "attachment" in archive.headers["content-disposition"]
        assert not speech_two.cached("Guten Morgen", "de")

        assert target.post("/api/transfer/import", content=archive.content).status_code == 401
        result = target.post("/api/transfer/import", content=archive.content, headers=headers).json()
        assert result["files"] == 1 and result["skipped"] == 0
        assert speech_two.cached("Guten Morgen", "de")
        assert target.post("/api/transfer/import", content=archive.content, headers=headers).json()["skipped"] == 1

        bad = target.post("/api/transfer/import", content=b"this is not a tar file" * 100, headers=headers)
        assert bad.status_code == 400 and "audio archive" in bad.json()["detail"]
        assert not (two.data_dir / "import.tar.part").exists()   # nothing is left behind


def test_the_since_filter_leaves_out_old_audio(settings, tmp_path):
    import os
    headers = {"Authorization": f"Bearer {TOKEN}"}
    one, speech_one, app_one = web_installation(tmp_path, "one", settings)
    speech_one.audio("alt", "de")
    speech_one.audio("neu", "de")
    old = speech_one._request("alt", "de")[2].with_suffix(".mp3")
    os.utime(old, (time.time() - 40 * 86400,) * 2)
    with TestClient(app_one) as client:
        import io
        import tarfile
        names = tarfile.open(fileobj=io.BytesIO(client.get("/api/transfer/export?since=7", headers=headers).content)).getnames()
        assert len([n for n in names if n.startswith("audio/")]) == 1


def test_an_empty_or_zero_filled_upload_is_refused(settings, tmp_path):
    headers = {"Authorization": f"Bearer {TOKEN}"}
    _, _, app = web_installation(tmp_path, "one", settings)
    with TestClient(app) as client:
        for content in (b"", bytes(3_000_000)):
            assert client.post("/api/transfer/import", content=content, headers=headers).status_code == 400


def test_a_large_collection_is_estimated_from_a_sample(settings):
    class Large(FakeStore):
        def upcoming(self, days): return list(range(8000))

    looked = []

    def prepare(card_id, rewrite=True, missing=None):
        looked.append(card_id)
        return [(f"card {card_id:05}", "de")]   # ten characters each

    status = Pregen(settings, Large(), FakeState(), FakeSpeech(), prepare, lambda: [("Stapel", "de")]).run(-1, 0, dry_run=True)
    assert len(looked) == 400 and looked[0] == 0 and looked[-1] == 7980   # spread over all of them
    assert status["sampled"] == 400 and status["cards"] == 8000
    assert status["local_chars"] == 8000 * 10 + len("Stapel")   # the cards scaled up, the fixed phrases not


def test_a_server_that_only_plays_audio_says_when_the_next_cards_have_none(settings, collection):
    settings.choices.update({f"speech_{lang}": "piper" for lang in LANGUAGES})   # chosen, but not run here
    speech = Speech(settings, httpx.Client(transport=httpx.MockTransport(lambda request: pytest.fail("asked"))))
    with TestClient(create_app(settings, speech), headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        missing = client.get("/api/missing-audio").json()
        assert 0 < missing["cards"] <= missing["checked"]


def test_nothing_is_counted_where_audio_can_be_made(settings, collection):
    speech = Speech(settings, httpx.Client(transport=httpx.MockTransport(lambda request: pytest.fail("asked"))))
    with TestClient(create_app(settings, speech), headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        assert all(settings.making(lang) for lang in LANGUAGES)
        assert client.get("/api/missing-audio").json() == {"cards": 0, "checked": 0}


def _voices(settings, request_log, **choices):
    settings.piper = settings.local = False
    settings.choices.update(choices)

    def reply(request):
        request_log.append(json.loads(request.content)["model"])
        return httpx.Response(500)

    return Speech(settings, httpx.Client(transport=httpx.MockTransport(reply)))


def _upload(speech, text, lang, voice):
    path = speech._request(text, lang, voice)[2].with_suffix(".mp3")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(voice.encode())


def test_uploaded_audio_of_a_voice_further_down_the_order_is_played(settings):
    asked = []
    speech = _voices(settings, asked, speech_de="piper:de_DE-thorsten-medium")   # not run here either
    _upload(speech, "Hallo", "de", "pocket:juergen")
    assert speech.cached("Hallo", "de") and speech.audio("Hallo", "de")[0] == b"pocket:juergen"
    assert not asked


def test_the_order_decides_between_uploaded_voices_and_making_it_here(settings):
    asked = []
    speech = _voices(settings, asked, speech_de="pocket:juergen", order_de="pocket:juergen,piper:de_DE-thorsten-medium")
    settings.piper = True
    _upload(speech, "Hallo", "de", "pocket:juergen")
    assert speech.pick("Hallo", "de") == "pocket:juergen"
    assert speech.pick("Neu", "de") == "piper:de_DE-thorsten-medium"   # the gap is filled here
    assert speech.free("de") and not speech.cached("Neu", "de")
    # A copy in a lower voice does not stop the first preferred one from being made where it runs.
    settings.local = True
    _upload(speech, "Neu", "de", "piper:de_DE-thorsten-medium")
    assert speech.pick("Neu", "de") == "pocket:juergen"


def test_the_paid_voice_is_only_made_when_ranked(settings):
    speech = _voices(settings, [], speech_de="pocket:juergen")
    settings.tts_base_url, settings.tts_api_key, settings.tts_model = "http://paid.invalid/v1", "k", "m"
    settings.tts_voices = {"de": "v"}
    assert settings.making("de") == ""
    settings.choices["order_de"] = "pocket:juergen,hosted"
    assert settings.making("de") == "hosted" and speech.pick("Neu", "de") == "hosted"


def test_the_review_order_is_its_own_setting_and_travels(settings, collection):
    from gobsmart.transfer import wanted

    settings.piper = settings.local = False
    with TestClient(create_app(settings), headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        def pick(backend, rank):
            return client.post("/api/settings", json={"role": "speech_de", "backend": backend, "rank": rank})

        assert pick("pocket:juergen", 0).status_code == 409   # cannot generate with what does not run
        saved = pick("pocket:juergen", 1).json()["speech_de"]   # but may prefer to hear it
        assert saved["order"] == ["pocket:juergen", "", ""] and saved["choice"] == "hosted"
        assert pick("", 1).json()["speech_de"]["order"] == ["", "", ""]
        assert pick("pocket:nobody", 1).status_code == 400 and pick("pocket:juergen", 4).status_code == 400
    assert wanted("order_de", "pocket:juergen,hosted") and not wanted("order_de", "pocket:alba")


def test_generation_uses_the_chosen_voice_whatever_reviews_prefer(settings):
    speech = _voices(settings, [], speech_de="piper:de_DE-thorsten-medium", order_de="pocket:juergen")
    settings.piper = settings.local = True
    assert speech.generator("de") == "piper:de_DE-thorsten-medium" and speech.pick("Neu", "de") == "pocket:juergen"


def test_with_generating_off_a_review_only_plays_what_is_there(settings):
    asked = []
    speech = _voices(settings, asked, speech_de="pocket:juergen", live="off")
    settings.piper = settings.local = True   # it could make audio, but may not
    _upload(speech, "Hallo", "de", "piper:de_DE-thorsten-medium")
    assert speech.audio("Hallo", "de")[0] == b"piper:de_DE-thorsten-medium"
    assert not speech.cached("Neu", "de") and not settings.making("de")
    with pytest.raises(SpeechError):
        speech.audio("Neu", "de")
    assert not asked
    with pytest.raises(SpeechError):
        speech.audio("Neu", "de", speech.generator("de"))   # preparing is deliberate: it does ask
    assert asked
