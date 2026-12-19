"""Cards that have to be looked at, and the pictures of those that are read aloud. Invented content."""

import pytest
from test_api import client, rate, rewriting_app, spoken, start  # noqa: F401  (fixtures)

from gobsmart import pictures
from gobsmart.cards import clean
from gobsmart.store import CardData


def card(fields, question, answer, ord_=0):
    return CardData(card_id=1, ord=ord_, notetype="n", is_cloze=False, deck="D", fields=fields,
                    question_fields=question, answer_fields=answer)


def test_pictures_videos_and_links_of_a_side():
    value = ('<img src="a.png"><img alt="x" src=\'b%20&amp;.JPG\'><img src="https://example.org/c.png">'
             '<iframe width="1" src="//example.org/v"></iframe><img src="data:image/png;base64,AA">'
             '<script>"<img src=no.png>"</script>[sound:clip.mp4][sound:say.mp3]')
    blocks = pictures.side(card({"F": value}, ["F"], []), ["F"], False)
    assert [(b["kind"], b.get("file") or b.get("url")) for b in blocks] == [
        ("image", "a.png"), ("image", "b%20&.JPG"), ("link", "https://example.org/c.png"),
        ("link", "https://example.org/v"), ("video", "clip.mp4")]


def test_builtin_occlusion_masks_one_side_at_a_time():
    shapes = ("{{c1::image-occlusion:rect:left=.1:top=.2:width=.3:height=.4:oi=1}}"
              "{{c2::image-occlusion:ellipse:left=.5:top=.5:rx=.1:ry=.2:oi=1}}"
              "{{c3::image-occlusion:polygon:points=.1,.1 .2,.2 .3,.1}}")
    note = card({"Occlusion": shapes, "Image": '<img src="p.png">'}, ["Occlusion", "Image"], [])
    question = pictures.side(note, note.question_fields, False)
    assert [(m["shape"], m["state"]) for m in question[0]["masks"]] == [("rect", "ask"), ("ellipse", "hide")]
    answer = pictures.side(note, note.answer_fields, True)
    assert answer[0]["file"] == "p.png" and [m["state"] for m in answer[0]["masks"]] == ["found", "hide"]


def test_mask_pictures_lie_over_the_picture():
    fields = {"Image": '<img src="p.png">', "Question Mask": '<img src="q.svg">', "Answer Mask": '<img src="a.svg">'}
    note = card(fields, ["Question Mask", "Image"], ["Answer Mask"])
    assert pictures.side(note, note.question_fields, False) == [{"kind": "image", "file": "p.png", "over": "q.svg"}]
    assert pictures.side(note, note.answer_fields, True) == [{"kind": "image", "file": "p.png", "over": "a.svg"}]


def test_masks_shrink_with_their_picture():
    assert b'viewBox="0 0 40 30"' in pictures.scalable(b'<?xml?><svg width="40" height="30"><rect/></svg>')
    kept = b'<svg viewBox="0 0 1 1" width="40" height="30"/>'
    assert pictures.scalable(kept) == kept


def test_overlapping_cloze_wrappers_are_not_read():
    assert clean("[[r::Water boils at [...]]]<br>[[oc1::Ice melts]]") == "Water boils at [...]\nIce melts"
    assert clean("see [[note]] and a[b[1]]") == "see [[note]] and a[b[1]]"


def walk(client, state):
    """Every card of a session, each rated "easy"."""
    seen = {}
    for n in range(30):
        if not state["card"]:
            return seen
        seen[state["card"]["id"]] = state["card"]
        state = rate(client, state["card"]["id"], f"request-{n:04}", reps=state["card"]["reps"]).json()
    raise AssertionError("the session does not end")


def look(client):
    deck = next(d for d in client.get("/api/decks").json() if d["name"] == "T")
    return client.post("/api/session", json={"deck_id": deck["id"], "random": True, "look": True}).json()


def test_the_two_modes_share_no_card_and_miss_none(client):
    media = client.app.state.store.path.with_suffix(".media")
    (media / "s.png").write_bytes(b"png-bytes")
    count = client.get("/api/look").json()["cards"]
    looked = walk(client, look(client))
    assert len(looked) == count > 0
    for name in ("image", "context_image", "occlusion", "picture_answer"):
        assert client.ids[name] in looked
    answer = looked[client.ids["picture_answer"]]
    assert answer["question"][0] == {"text": "Skizze?", "lang": answer["question"][0]["lang"], "audio": []}
    picture = answer["media"]["answer"][0]
    served = client.get("/api/audio/" + picture["id"])
    assert served.content == b"png-bytes" and served.headers["content-type"] == "image/png"
    assert client.get("/api/session/ahead").json()["audio"] == []

    heard = walk(client, start(client))
    assert heard and not set(heard) & set(looked)
    assert set(heard) | set(looked) == set(client.ids.values())


@pytest.mark.parametrize("stored", [False, True])
def test_a_formula_card_is_in_exactly_one_mode_without_live_audio(settings, collection, spoken, stored):
    """Without making audio in reviews, a formula is heard only with a stored rewrite."""
    settings.choices = {**settings.choices, "card_lang": "en"}
    wanted = collection["formula"]
    if stored:   # a review with live audio stores the rewrite
        with rewriting_app(settings, spoken, []) as live:
            assert wanted in walk_skipping(live, start(live))
            live.app.state.store.close()
    settings.choices = {**settings.choices, "live": "off"}
    with rewriting_app(settings, spoken, []) as off:
        heard, looked = walk_skipping(off, start(off)), walk_skipping(off, look(off))
        off.app.state.store.close()
    assert (wanted in heard, wanted in looked) == (stored, not stored)


def walk_skipping(client, state):
    """The ids a session asks, skipping each and taking it back afterwards: nothing is rated."""
    seen = []
    while state["card"] and len(seen) < 30:
        seen.append(state["card"]["id"])
        state = client.post("/api/skip", json={"card_id": seen[-1]}).json()
    for card_id in seen:
        client.post("/api/unskip", json={"card_id": card_id})
    return seen
