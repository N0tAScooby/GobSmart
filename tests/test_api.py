import io
import json
import time
import wave
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest
from anki.collection import Collection
from conftest import TOKEN, add
from fastapi.testclient import TestClient

from gobsmart.cli import import_package
from gobsmart.config import Settings
from gobsmart.explain import ExplainError, Explainer
from gobsmart.main import create_app, summarize
from gobsmart.rewrite import Rewriter
from gobsmart.state import State
from gobsmart.store import AnkiStore
from gobsmart.tts import Speech, SpeechError


@pytest.fixture
def spoken():
    return []


@pytest.fixture
def client(settings, collection, spoken):
    def fake_provider(request):
        spoken.append(request.read())
        return httpx.Response(200, content=b"mp3-bytes")

    speech = Speech(settings, httpx.Client(transport=httpx.MockTransport(fake_provider)))
    app = create_app(settings, speech)
    with TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"}) as test_client:
        test_client.ids = collection
        yield test_client
    app.state.store.close()


def start(client):
    deck = next(d for d in client.get("/api/decks").json() if d["name"] == "T")
    return client.post("/api/session", json={"deck_id": deck["id"]}).json()


def card_row(client, card_id):
    col = client.app.state.store.col
    return col.db.first("select type, queue, due, reps from cards where id = ?", card_id)


def rate(client, card_id, request_id="request-0001", rating=4, reps=0):
    body = {"request_id": request_id, "card_id": card_id, "reps": reps, "rating": rating}
    return client.post("/api/answer", json=body)


def test_needs_the_key(client):
    assert client.get("/api/decks", headers={"Authorization": "Bearer nope"}).status_code == 401
    codes = [client.get("/api/decks", headers={"Authorization": ""}).status_code for _ in range(12)]
    assert codes[-1] == 429


def test_stats_count_reviews_and_streaks(client):
    empty = client.get("/api/stats").json()
    assert (empty["today"], empty["streak"], empty["total"], empty["average"]) == (0, 0, 0, 0)
    assert rate(client, start(client)["card"]["id"]).status_code == 200
    after = client.get("/api/stats").json()
    assert (after["today"], after["streak"], after["best"], after["total"]) == (1, 1, 1, 1)


def test_streak_survives_until_the_day_is_over():
    stats = summarize({"1": 3, "2": 1, "5": 1, "6": 1, "7": 8})
    assert (stats["today"], stats["streak"], stats["best"], stats["total"]) == (0, 2, 3, 14)
    assert summarize({"2": 1})["streak"] == 0


def test_days_end_at_the_rollover_in_the_users_time_zone(settings, collection):
    store = AnkiStore(settings.collection_path)
    def review(*when):  # as UTC
        at = int(datetime(*when, tzinfo=timezone.utc).timestamp() * 1000)
        store.col.db.execute("insert into revlog values (?, 1, -1, 3, 1, 1, 2500, 1000, 1)", at)
    review(2025, 1, 10, 3, 30)  # 04:30 in Berlin: already the 10th there, still the 9th in UTC
    review(2025, 1, 9, 12, 0)
    review(2025, 7, 9, 2, 30)   # summer time, 04:30 in Berlin
    review(2025, 7, 8, 12, 0)

    def dates(tz):
        history = store.history(tz)
        today = date.fromisoformat(history["date"])
        return sorted(str(today - timedelta(days=int(ago))) for ago in history["days"])

    assert dates("Europe/Berlin") == ["2025-01-09", "2025-01-10", "2025-07-08", "2025-07-09"]
    assert dates("UTC") == ["2025-01-09", "2025-07-08"]
    assert dates("no/such-zone") == dates("UTC")
    store.close()


def test_random_within_one_deck(client):
    deck = next(d for d in client.get("/api/decks").json() if d["name"] == "T")
    state = client.post("/api/session", json={"deck_id": deck["id"], "random": True}).json()
    assert state["card"]["deck"] == "T"
    assert rate(client, state["card"]["id"]).status_code == 200


def test_skips_cards_at_the_head_answers_and_undoes(client):
    first = start(client)
    card_id = first["card"]["id"]
    assert card_id == client.ids["plain"]  # five unspeakable cards sit in front of it
    assert sum(first["skipped"].values()) == 5
    before = card_row(client, card_id)

    after = rate(client, card_id)
    assert after.status_code == 200
    assert after.json()["card"]["id"] != card_id
    rated = card_row(client, card_id)
    assert rated != before and rated[3] == 1

    assert rate(client, card_id).status_code == 200  # retry of the same request
    assert card_row(client, card_id) == rated

    undone = client.post("/api/undo").json()
    assert undone["undone"] and undone["card"]["id"] == card_id
    assert card_row(client, card_id) == before
    assert client.post("/api/undo").json()["undone"] is False


@pytest.mark.parametrize("rating", [1, 4])  # "again" keeps the card in the queue
def test_a_card_cannot_be_rated_twice_from_a_stale_view(client, rating):
    card_id = start(client)["card"]["id"]
    assert rate(client, card_id, "request-laptop", rating).status_code == 200
    row = card_row(client, card_id)
    assert rate(client, card_id, "request-phone", 3).status_code == 409
    assert card_row(client, card_id) == row


def test_a_card_that_is_not_due_cannot_be_rated(client):
    start(client)
    col = client.app.state.store.col
    card_id = client.ids["plain2"]
    col.sched.suspend_cards([card_id])
    row = card_row(client, card_id)
    assert rate(client, card_id).status_code == 409
    assert card_row(client, card_id) == row


def test_a_skip_ends_with_the_day(client, settings):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    store = client.app.state.store
    ends = store.day_ends("Europe/Berlin")
    assert 0 < ends - time.time() <= 25 * 3600 and datetime.fromtimestamp(ends, ZoneInfo("Europe/Berlin")).hour == 4
    card_id = start(client)["card"]["id"]
    client.post("/api/skip", json={"card_id": card_id, "tz": "Europe/Berlin"})
    state = State(settings.data_dir / "gobsmart.db")
    assert card_id in state.skipped()
    state.skip(card_id, "yesterday", int(time.time()) - 1)
    assert state.skipped() == {} and client.get("/api/skipped").json() == []
    assert card_row(client, card_id)[2] is not None and store.col.get_card(card_id).queue != -1   # not suspended


def test_marks_from_when_skipping_was_for_good_are_over(tmp_path):
    import sqlite3
    old = sqlite3.connect(tmp_path / "gobsmart.db")
    old.execute("create table skipped (card_id integer primary key, label text)")
    old.execute("insert into skipped values (1, 'old')")
    old.commit()
    old.close()
    state = State(tmp_path / "gobsmart.db")
    assert state.skipped() == {}
    state.skip(1, "today", int(time.time()) + 60)
    assert state.skipped() == {1: "today"}


def test_the_next_two_cards_audio_is_offered_only_when_it_exists(client, spoken):
    def ids(card):
        return {i for side in (card["question"], card["answer"]) for part in side for i in part["audio"]}

    assert client.get("/api/session/ahead").json() == {"audio": []}   # no session yet
    first = start(client)["card"]
    # a paid voice and nothing prepared: only cards' own recordings are offered, and nothing is made
    for audio_id in client.get("/api/session/ahead").json()["audio"]:
        assert client.get(f"/api/audio/{audio_id}").status_code == 200
    assert spoken == []

    client.post("/api/pregen", json={"days": -1, "max_chars": 100000})
    for _ in range(100):
        if client.get("/api/pregen").json().get("running") is False:
            break
        time.sleep(0.05)
    made = len(spoken)
    ahead = client.get("/api/session/ahead").json()["audio"]
    assert ahead
    for audio_id in ahead:
        assert client.get(f"/api/audio/{audio_id}").status_code == 200
    assert len(spoken) == made   # nor does fetching what it listed
    following = client.post("/api/skip", json={"card_id": first["id"]}).json()["card"]
    assert ids(following) <= set(ahead)


def test_a_week_of_audio_can_be_listed_for_saving(client, spoken):
    for audio_id in client.get("/api/offline-audio").json()["audio"]:
        assert client.get(f"/api/audio/{audio_id}").status_code == 200
    assert spoken == []   # nothing prepared: only cards' own recordings, and nothing is made
    client.post("/api/pregen", json={"days": -1, "max_chars": 100000})
    for _ in range(100):
        if client.get("/api/pregen").json().get("running") is False:
            break
        time.sleep(0.05)
    made = len(spoken)
    listed = client.get("/api/offline-audio").json()
    assert listed["cards"] and len(listed["audio"]) == len(set(listed["audio"]))
    card = start(client)["card"]
    assert {i for part in card["question"] + card["answer"] for i in part["audio"]} <= set(listed["audio"])
    for audio_id in listed["audio"]:
        assert client.get(f"/api/audio/{audio_id}").status_code == 200
    assert len(spoken) == made


def test_a_flag_is_gobsmarts_own_and_toggles(client):
    card = start(client)["card"]
    assert card["flagged"] is False
    col = client.app.state.store.col
    before = col.db.first("select flags, mod from cards where id = ?", card["id"])
    assert client.post("/api/flag", json={"card_id": card["id"]}).json() == {"flagged": True}
    assert client.get("/api/session/next").json()["card"]["flagged"] is True   # still asked
    assert client.get("/api/flagged").json()[0]["card_id"] == card["id"]
    assert col.db.first("select flags, mod from cards where id = ?", card["id"]) == before   # Anki untouched
    assert client.post("/api/flag", json={"card_id": card["id"]}).json() == {"flagged": False}
    client.post("/api/flag", json={"card_id": card["id"]})
    assert client.post("/api/unflag", json={"card_id": card["id"]}).json() == []


def test_skip_and_restore(client):
    card_id = start(client)["card"]["id"]
    assert client.post("/api/skip", json={"card_id": card_id}).json()["card"]["id"] != card_id
    assert client.get("/api/skipped").json()[0]["card_id"] == card_id
    assert client.post("/api/unskip", json={"card_id": card_id}).json() == []
    assert client.get("/api/session/next").json()["card"]["id"] == card_id


def test_audio_is_cached(client, spoken):
    audio_id = start(client)["card"]["question"][0]["audio"][0]
    for _ in range(2):
        response = client.get(f"/api/audio/{audio_id}")
        assert response.content == b"mp3-bytes" and response.headers["content-type"] == "audio/mpeg"
    assert len(spoken) == 1
    assert client.get("/api/audio/unknown").status_code == 404


def test_without_speech_key_text_still_works(settings, collection):
    settings.tts_api_key = ""
    app = create_app(settings)
    with TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        card = start(client)["card"]
        assert card["question"][0]["text"] and card["question"][0]["audio"] == []
    app.state.store.close()


def test_import_package(settings, collection, tmp_path):
    source = Collection(str(settings.collection_path))
    package = tmp_path / "x.colpkg"
    source.export_collection_package(str(package), include_media=True, legacy=False)
    source.close()
    other = Settings(data_dir=tmp_path / "other")
    assert import_package(package, other) == len(collection)
    assert (other.collection_path.with_suffix(".media") / "perro.mp3").exists()
    with pytest.raises(SystemExit):
        import_package(package, other)


def test_card_recording_is_served_from_the_collection(client):
    card_id = start(client)["card"]["id"]
    while card_id != client.ids["to_es"]:
        card = client.post("/api/skip", json={"card_id": card_id}).json()["card"]
        card_id = card["id"]
    card = client.get("/api/session/next").json()["card"]
    response = client.get(f"/api/audio/{card['answer'][0]['audio'][0]}")
    assert response.content == b"ID3-recording" and response.headers["content-type"] == "audio/mpeg"


def test_parent_deck_includes_subdecks_and_random_covers_all(client):
    col = client.app.state.store.col
    for deck, front in (("T::Sub", "in a subdeck"), ("Other", "somewhere else")):
        note = col.new_note(col.models.by_name("Basic_"))
        note["Front"], note["Back"] = front, "x"
        col.add_note(note, col.decks.id(deck))
    decks = {d["name"]: d for d in client.get("/api/decks").json()}
    assert decks["T::Sub"]["depth"] == 1 and "collapsed" in decks["T"]

    def walk(body):
        seen, state = [], client.post("/api/session", json=body).json()
        while state["card"]:
            seen.append(state["card"]["question"][0]["text"])
            state = client.post("/api/skip", json={"card_id": state["card"]["id"]}).json()
        for entry in client.get("/api/skipped").json():
            client.post("/api/unskip", json={"card_id": entry["card_id"]})
        return seen

    parent = walk({"deck_id": decks["T"]["id"]})
    assert "in a subdeck" in parent and "somewhere else" not in parent
    everything = walk({"random": True})
    assert {"in a subdeck", "somewhere else"} <= set(everything)


def test_random_mode_rates_and_undoes(client):
    first = client.post("/api/session", json={"random": True}).json()["card"]
    assert len(first["intervals"]) == 4
    assert rate(client, first["id"]).status_code == 200
    assert client.post("/api/undo").json()["card"]["id"] == first["id"]


@pytest.mark.parametrize("random", [False, True])
def test_undo_steps_back_through_the_whole_session(client, random):
    col = client.app.state.store.col
    for i in range(3):  # several decks: a random round switches between them all the time
        add(col, col.models.by_name("Basic_"), f"Other {i}", Front=f"Frage {i}", Back="Antwort")
    body = {"random": True} if random else {"deck_id": col.decks.id_for_name("T")}
    card = client.post("/api/session", json=body).json()["card"]
    history = []
    for i in range(2 if not random else 5):
        history.append((card["id"], card_row(client, card["id"])))
        card = rate(client, card["id"], f"request-{i:04}", reps=card["reps"]).json()["card"]

    for card_id, before in reversed(history):
        undone = client.post("/api/undo").json()
        assert undone["undone"] and undone["rated"] and undone["card"]["id"] == card_id
        assert card_row(client, card_id) == before
    assert client.post("/api/undo").json()["undone"] is False
    # The card brought back can be rated again.
    assert rate(client, history[0][0], "request-again", reps=undone["card"]["reps"]).status_code == 200


def test_undo_takes_back_a_skip_before_the_rating_under_it(client):
    first = start(client)["card"]
    second = rate(client, first["id"]).json()["card"]
    client.post("/api/skip", json={"card_id": second["id"]})

    undone = client.post("/api/undo").json()
    assert undone["undone"] and not undone["rated"] and undone["card"]["id"] == second["id"]
    assert client.get("/api/skipped").json() == []
    assert client.post("/api/undo").json()["card"]["id"] == first["id"]


def test_random_deck_by_deck_finishes_a_deck_before_the_next(client):
    col = client.app.state.store.col
    for deck in ("Alpha", "Beta", "Gamma"):
        for i in range(3):
            add(col, col.models.by_name("Basic_"), deck, Front=f"{deck} {i}", Back="Antwort")
    card = client.post("/api/session", json={"random": True, "grouped": True}).json()["card"]
    seen = []
    while card:
        seen.append(card["deck"])
        card = rate(client, card["id"], f"request-{len(seen):04}", rating=4, reps=card["reps"]).json()["card"]
    changes = [deck for i, deck in enumerate(seen) if i == 0 or seen[i - 1] != deck]
    assert len(changes) == len(set(seen)) == 4   # each deck once, T included


def test_audio_that_cannot_be_made_is_not_answered_as_a_restarting_server(client, monkeypatch):
    def fail(*args):
        raise SpeechError("Speech service unreachable")

    monkeypatch.setattr(Speech, "audio", fail)
    audio_id = start(client)["card"]["question"][0]["audio"][0]
    assert client.get(f"/api/audio/{audio_id}").status_code == 424   # the browser retries 502 to 504


def test_undo_still_reaches_a_rating_after_a_new_session(client):
    card = start(client)["card"]
    before = card_row(client, card["id"])
    rate(client, card["id"])
    start(client)
    assert client.post("/api/undo").json()["card"]["id"] == card["id"]
    assert card_row(client, card["id"]) == before


def test_random_mode_does_not_repeat_a_card_just_rated_again(client):
    state = client.post("/api/session", json={"random": True}).json()
    seen = []
    for i in range(2):
        card = state["card"]
        seen.append(card["id"])
        state = rate(client, card["id"], f"request-{i:04}", rating=1, reps=card["reps"]).json()
        assert state["card"]["id"] not in seen


def fake_llm(calls, reply=None):
    def handle(request):
        calls.append(request)
        items = json.loads(json.loads(request.read())["messages"][1]["content"])["items"]
        content = reply or json.dumps({"items": ["gesprochen: " + i["text"] for i in items]})
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})
    return httpx.Client(transport=httpx.MockTransport(handle))


def rewriting_app(settings, spoken, calls, reply=None):
    def provider(request):
        spoken.append(json.loads(request.read())["input"])
        return httpx.Response(200, content=b"mp3")

    settings.rewrite, settings.llm_base_url = True, "http://llm.invalid/v1"
    settings.llm_api_key, settings.llm_model = "k", "m"
    state = State(settings.data_dir / "gobsmart.db")
    app = create_app(settings, Speech(settings, httpx.Client(transport=httpx.MockTransport(provider))),
                     Rewriter(settings, state, fake_llm(calls, reply)))
    return TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})


def test_rewritten_text_is_spoken_but_the_card_is_shown(settings, collection, spoken):
    calls = []
    with rewriting_app(settings, spoken, calls) as client:
        card = start(client)["card"]
        assert card["id"] == collection["formula"]  # formula cards become speakable
        assert card["question"][0]["text"] == "Summe?"
        client.get(f"/api/audio/{card['question'][0]['audio'][0]}")
        assert spoken == ["gesprochen: Summe?"]
        client.get("/api/session/next")
        # cached: nothing is asked twice. The look-ahead may still be rewriting the next cards.
        asked = [request.content for request in calls]
        assert asked and len(asked) == len(set(asked))


@pytest.mark.parametrize("reply", ["no json", '{"items": []}', '{"items": ["x"]}'])
def test_a_bad_rewrite_falls_back_to_the_card_and_never_reads_formulas(settings, collection, spoken, reply):
    with rewriting_app(settings, spoken, [], reply) as client:
        state = start(client)
        assert state["card"]["id"] == collection["plain"] and state["skipped"]["formula"] == 1


def test_pregeneration_fills_the_cache_within_its_limit(settings, collection, spoken):
    with rewriting_app(settings, spoken, []) as client:
        dry = client.post("/api/pregen", json={"dry_run": True, "days": -1}).json()
        assert dry["new_chars"] > 0 and dry["files"] == 0 and spoken == []
        client.post("/api/pregen", json={"days": -1, "max_chars": 100000})
        for _ in range(100):
            status = client.get("/api/pregen").json()
            if status.get("running") is False and not status.get("dry_run"):
                break
            time.sleep(0.05)
        assert status["files"] == len(spoken) > 0
        asked = len(spoken)
        card = start(client)["card"]
        client.get(f"/api/audio/{card['answer'][0]['audio'][0]}")
        assert len(spoken) == asked  # already there
        assert client.post("/api/pregen", json={"dry_run": True, "days": -1}).json()["new_chars"] == 0


def test_a_language_can_use_its_own_endpoint(settings, collection):
    asked = []

    def provider(request):
        asked.append((request.url.host, request.headers.get("authorization"), json.loads(request.read())))
        return httpx.Response(200, content=b"audio")

    settings.tts_overrides = {"es": {"base_url": "http://piper/v1", "api_key": "", "model": "piper",
                                     "voice": "es-voice", "format": "wav"}}
    speech = Speech(settings, httpx.Client(transport=httpx.MockTransport(provider)))
    assert speech.audio("hola", "es")[1] == "audio/wav" and speech.audio("hallo", "de")[1] == "audio/mpeg"
    assert [(h, a) for h, a, _ in asked] == [("piper", None), ("tts.invalid", "Bearer k")]
    assert asked[0][2]["voice"] == "es-voice"


def test_card_carries_its_spoken_deck_title(client, spoken):
    card = start(client)["card"]
    assert client.get(f"/api/audio/{card['title'][0]}").status_code == 200
    assert json.loads(spoken[-1])["input"] == "Stapel: T."


def test_every_request_writes_a_new_explanation_and_all_are_kept(settings, collection, spoken):
    seen = []

    def llm(request):
        seen.append(json.loads(json.loads(request.read())["messages"][1]["content"]))
        return httpx.Response(200, json={"choices": [{"message": {"content": f"Erklärung {len(seen)}"}}]})

    settings.explain_base_url, settings.explain_api_key, settings.explain_model = "http://llm/v1", "k", "m"
    state = State(settings.data_dir / "gobsmart.db")
    explainer = Explainer(settings, state, httpx.Client(transport=httpx.MockTransport(llm)))
    app = create_app(settings, explainer=explainer)
    with TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        card_id = start(client)["card"]["id"]
        ask = lambda: client.post("/api/explain", json={"card_id": card_id}).json()["text"]
        assert [ask(), ask()] == ["Erklärung 1", "Erklärung 2"]
        assert seen[1]["earlier_explanations"] == ["Erklärung 1"]
        assert client.get("/api/session/next").json()["card"]["explanations"] == ["Erklärung 1", "Erklärung 2"]
        assert ask() == "Erklärung 3"
    app.state.store.close()


def test_each_choice_keeps_its_own_version(settings, collection):
    asked = []

    def provider(request):
        asked.append(request.url.host)
        return httpx.Response(200, content=request.url.host.encode())

    speech = Speech(settings, httpx.Client(transport=httpx.MockTransport(provider)))
    assert speech.audio("hallo", "de")[0] == b"tts.invalid"
    settings.choices["speech_de"], settings.local = "pocket:juergen", True   # where it runs, it gets made
    assert not speech.cached("hallo", "de") and speech.audio("hallo", "de")[0] == b"pocket"
    settings.choices["speech_de"] = "hosted"
    assert speech.audio("hallo", "de")[0] == b"tts.invalid" and asked == ["tts.invalid", "pocket"]


def test_settings_are_saved_and_never_show_keys(client, settings, monkeypatch):
    def down(*args, **kwargs):
        raise httpx.ConnectError("no local services")

    monkeypatch.setattr(httpx, "get", down)
    shown = client.get("/api/settings")
    assert shown.json()["speech_de"]["choice"] == "hosted" and '"k"' not in shown.text
    assert client.post("/api/settings", json={"role": "rewrite", "backend": "off"}).status_code == 200
    assert client.post("/api/settings", json={"role": "rewrite", "backend": "nonsense"}).status_code == 400
    assert client.post("/api/settings", json={"role": "speech_de", "backend": "pocket:juergen"}).status_code == 409
    assert State(settings.data_dir / "gobsmart.db").choices() == {"rewrite": "off"}


def test_the_language_switches_phrases_and_is_remembered(client, settings, spoken):
    assert client.post("/api/language", json={"lang": "en"}).json()["lang"] == "en"
    client.get(f"/api/audio/{client.get('/api/phrases').json()['done'][0]}")
    assert json.loads(spoken[-1])["input"] == "No more cards due."
    assert client.post("/api/language", json={"lang": "fr"}).status_code == 400
    assert State(settings.data_dir / "gobsmart.db").choices()["ui_lang"] == "en"


def test_pregeneration_reports_progress(settings, collection, spoken):
    with rewriting_app(settings, spoken, []) as client:
        assert client.post("/api/pregen", json={"days": -1}).json()["running"] is True
        for _ in range(100):
            status = client.get("/api/pregen").json()
            if not status["running"]:
                break
            time.sleep(0.05)
        assert status["done"] == status["total"] > 0
        assert client.post("/api/pregen/cancel", json={}).status_code == 200


def test_local_wav_is_stored_as_much_smaller_mp3(settings):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(22050)
        out.writeframes(bytes(range(256)) * 700)
    provider = httpx.MockTransport(lambda request: httpx.Response(200, content=buffer.getvalue()))
    speech = Speech(settings, httpx.Client(transport=provider))
    settings.choices["speech_de"] = "piper:de_DE-thorsten-medium"
    data, media_type = speech.audio("hallo", "de")
    assert media_type == "audio/mpeg" and len(data) < len(buffer.getvalue()) / 4
    assert speech.cached("hallo", "de") and speech.audio("hallo", "de") == (data, media_type)
    assert [p.suffix for p in speech.cache.iterdir()] == [".mp3"]


def test_parallel_pregeneration_makes_each_file_once(settings, collection, spoken):
    settings.speech_workers = 4   # the voice server is not there to ask
    with rewriting_app(settings, spoken, []) as client:
        client.post("/api/pregen", json={"days": -1, "max_chars": 100000})
        for _ in range(100):
            status = client.get("/api/pregen").json()
            if not status["running"]:
                break
            time.sleep(0.05)
        assert status["files"] == len(spoken) == len(set(spoken)) > 0
        assert status["done"] == status["total"]


def test_a_restart_does_not_end_the_session(settings, collection):
    headers = {"Authorization": f"Bearer {TOKEN}"}
    before = create_app(settings)
    with TestClient(before, headers=headers) as client:
        card = start(client)["card"]
    before.state.store.close()
    after = create_app(settings)
    with TestClient(after, headers=headers) as client:
        response = client.post("/api/answer", json={"request_id": "after-restart", "card_id": card["id"],
                                                    "reps": card["reps"], "rating": 3})
        assert response.status_code == 200 and response.json()["card"]["id"] != card["id"]
    after.state.store.close()


def test_an_empty_explanation_is_logged_with_its_reason(settings, caplog):
    def handle(request):
        body = json.loads(request.read())
        assert body["reasoning_effort"] == "medium" and body["max_tokens"] == 4000
        return httpx.Response(200, json={"choices": [{"finish_reason": "length", "message": {"content": ""}}]})

    settings.explain_base_url, settings.explain_api_key, settings.explain_model = "http://llm.invalid/v1", "k", "m"
    explainer = Explainer(settings, State(settings.data_dir / "gobsmart.db"), httpx.Client(transport=httpx.MockTransport(handle)))
    with pytest.raises(ExplainError):
        explainer.explain("Deck", "secret question", "secret answer")
    assert "finish_reason=length" in caplog.text and "secret" not in caplog.text


def test_the_interface_is_english_unless_german_is_chosen():
    assert Settings().ui_lang == "en"


def test_state_carries_over_from_the_earlier_database_name(tmp_path):
    State(tmp_path / "handsoff.db").set_choice("rewrite", "off")
    assert State(tmp_path / "gobsmart.db").choices() == {"rewrite": "off"}
    assert not (tmp_path / "handsoff.db").exists()


def test_the_question_before_a_run_counts_rewriting_and_speech_apart(settings, collection, spoken):
    calls = []
    with rewriting_app(settings, spoken, calls) as client:
        plan = client.post("/api/pregen", json={"dry_run": True, "days": -1}).json()
        assert plan["rewrite_cards"] > 0 and plan["rewrite_paid"] and plan["rewrite_model"] == "m"
        assert plan["rewrite_tokens_in"] > plan["rewrite_tokens_out"] > 0 and plan["new_chars"] > 0
        assert not calls and not spoken   # counting asks and pays nobody
        client.post("/api/pregen", json={"days": -1, "max_chars": 100000})
        for _ in range(100):
            if not client.get("/api/pregen").json()["running"]:
                break
            time.sleep(0.05)
        assert client.post("/api/pregen", json={"dry_run": True, "days": -1}).json()["rewrite_cards"] == 0


def test_the_question_before_a_run_shows_the_providers_price(settings, collection):
    def provider(request):
        assert request.url.path.endswith("/models")   # nothing is spoken for a count
        return httpx.Response(200, json={"data": [{"id": "m", "pricing": {"prompt": "0.000001", "completion": "0.000002"}}]})

    settings.rewrite, settings.llm_base_url = True, "http://llm.invalid/v1"
    settings.llm_api_key, settings.llm_model = "k", "m"
    app = create_app(settings, Speech(settings, httpx.Client(transport=httpx.MockTransport(provider))))
    with TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        plan = client.post("/api/pregen", json={"dry_run": True, "days": -1}).json()
    assert plan["cost"]["rewrite"] == pytest.approx(plan["rewrite_tokens_in"] * 1e-6 + plan["rewrite_tokens_out"] * 2e-6)
    assert plan["cost"]["speech"] == pytest.approx(plan["new_chars"] * 1e-6) and plan["cost"]["speech"] > 0
