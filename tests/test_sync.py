"""Against Anki's own sync server, started locally. No account, no network."""

import os
import socket
import subprocess
import sys
import time

import httpx
import pytest
from anki.collection import Collection

from gobsmart.anki_service import create_app as create_anki
from gobsmart.remote import RemoteStore
from gobsmart.store import AnkiStore
from gobsmart.sync import SyncError
from fastapi.testclient import TestClient


@pytest.fixture
def server(tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {**os.environ, "SYNC_USER1": "owner:secret", "SYNC_BASE": str(tmp_path / "server"),
           "SYNC_HOST": "127.0.0.1", "SYNC_PORT": str(port)}
    process = subprocess.Popen([sys.executable, "-m", "anki.syncserver"], env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}/"
    for _ in range(100):
        try:
            httpx.get(url)
            break
        except httpx.HTTPError:
            time.sleep(0.1)
    yield url
    process.terminate()
    process.wait()


def wait_for_media(col):
    for _ in range(200):
        time.sleep(0.1)
        if not col.media_sync_status().active:
            return
    raise AssertionError("media sync did not finish")


def desktop(tmp_path, url):
    """Stands in for the owner's desktop Anki: puts one card on the server."""
    col = Collection(str(tmp_path / "desktop.anki2"))
    note = col.new_note(col.models.by_name("Basic"))
    note["Front"], note["Back"] = "Frage", "Antwort"
    col.add_note(note, col.decks.id("Deck"))
    auth = col.sync_login("owner", "secret", url)
    out = col.sync_collection(auth, False)
    col.close_for_full_sync()
    col.full_upload_or_download(auth=auth, server_usn=None, upload=True)
    col.reopen(after_full_sync=True)
    return col, auth


def test_download_review_and_sync_back(tmp_path, server):
    col, auth = desktop(tmp_path, server)
    store = AnkiStore(tmp_path / "app" / "collection" / "collection.anki2")
    store.endpoint, store.sync_media = server, False
    with pytest.raises(SyncError):
        store.sync()  # not logged in
    with pytest.raises(SyncError):
        store.sync_login("owner", "wrong")
    store.sync_login("owner", "secret")
    assert "secret" not in store._account.read_text()
    assert store.sync()["state"] == "new"  # nothing happens before the download
    assert not store.decks() or all(d["name"] == "Default" for d in store.decks())
    assert store.full_download()["state"] == "ok"

    deck = next(d for d in store.decks() if d["name"] == "Deck")
    card_id = store.queue(deck["id"])[0][0]
    store.answer(deck["id"], card_id, 0, 3)
    assert store.sync()["state"] == "ok"
    col.sync_collection(auth, False)
    assert col.get_card(card_id).reps == 1  # the review reached the desktop
    assert list((tmp_path / "app" / "backups").iterdir())
    col.close()
    store.close()


def test_a_wrong_rating_can_be_taken_back_after_it_was_synced(tmp_path, server):
    col, auth = desktop(tmp_path, server)
    store = AnkiStore(tmp_path / "app" / "collection" / "collection.anki2")
    store.endpoint, store.sync_media = server, False
    store.sync_login("owner", "secret")
    store.full_download()
    deck = next(d for d in store.decks() if d["name"] == "Deck")
    card_id = store.queue(deck["id"])[0][0]
    store.answer(deck["id"], card_id, 0, 4)
    assert store.sync()["state"] == "ok"

    assert store.undo() == card_id
    assert store.queue(deck["id"])[1]["new"] == 1   # due again, and the daily limit has it back
    assert store.sync()["state"] == "ok"            # an ordinary sync, never a full one
    col.sync_collection(auth, False)
    card = col.get_card(card_id)
    assert (card.reps, card.queue) == (0, 0)        # the account has the correction
    store.answer(deck["id"], card_id, 0, 1)         # and it can be rated again
    assert store.sync()["state"] == "ok"
    col.sync_collection(auth, False)
    assert col.get_card(card_id).reps == 1
    col.close()
    store.close()


def test_a_rating_reviewed_elsewhere_since_is_not_taken_back(tmp_path, server):
    col, auth = desktop(tmp_path, server)
    store = AnkiStore(tmp_path / "app" / "collection" / "collection.anki2")
    store.endpoint, store.sync_media = server, False
    store.sync_login("owner", "secret")
    store.full_download()
    deck = next(d for d in store.decks() if d["name"] == "Deck")
    card_id = store.queue(deck["id"])[0][0]
    store.answer(deck["id"], card_id, 0, 3)
    store.sync()
    time.sleep(1.1)   # Anki tells newer from older by the second
    col.sync_collection(auth, False)
    col.sched.set_due_date([card_id], "5")
    col.sync_collection(auth, False)
    store.sync()

    assert store.undo() is None
    assert store.col.get_card(card_id).ivl == col.get_card(card_id).ivl
    col.close()
    store.close()


@pytest.mark.parametrize("parent", [False, True])
def test_an_undone_new_card_is_back_within_the_daily_limit(tmp_path, parent):
    store = AnkiStore(tmp_path / "app" / "collection" / "collection.anki2")
    store.path.parent.mkdir(parents=True)
    col = Collection(str(store.path))
    for i in range(3):
        note = col.new_note(col.models.by_name("Basic"))
        note["Front"], note["Back"] = f"Frage {i}", "Antwort"
        col.add_note(note, col.decks.id("Top::Sub"))
    config = col.decks.config_dict_for_deck_id(col.decks.id("Top::Sub"))
    config["new"]["perDay"] = 1
    col.decks.update_config(config)
    deck = col.decks.id("Top" if parent else "Top::Sub")
    col.close()

    card_id = store.queue(deck)[0][0]
    store.answer(deck, card_id, 0, 4)
    assert store.queue(deck)[1]["new"] == 0
    assert store.undo() == card_id
    assert store.queue(deck)[0] == [card_id] and store.queue(deck)[1]["new"] == 1
    store.close()


def test_the_app_reaches_anki_through_the_container(settings, collection):
    service = create_anki(settings)
    client = TestClient(service, headers={"Authorization": f"Bearer {settings.app_token}"})
    store = RemoteStore("", "", settings.collection_path, client)
    deck = next(d for d in store.decks() if d["name"] == "T")
    card_ids, counts = store.queue(deck["id"])
    assert store.card(card_ids[0]).reps == 0 and store.intervals(card_ids[0])
    assert store.sync_status()["logged_in"] is False
    assert TestClient(service).post("/rpc/decks", json=[]).status_code == 401
    assert client.post("/rpc/close", json=[]).status_code == 400
    service.state.store.close()


def test_nothing_of_an_imported_copy_reaches_the_account(tmp_path, server):
    col, auth = desktop(tmp_path, server)
    (tmp_path / "desktop.media" / "theirs.txt").write_text("on the server")
    col.sync_media(auth)
    wait_for_media(col)

    path = tmp_path / "app" / "collection" / "collection.anki2"
    path.parent.mkdir(parents=True)
    copy = Collection(str(path))
    note = copy.new_note(copy.models.by_name("Basic"))
    note["Front"], note["Back"] = "only in the imported copy", "x"
    copy.add_note(note, copy.decks.id("Imported"))
    copy.close()
    path.with_suffix(".media").mkdir(exist_ok=True)
    (path.with_suffix(".media") / "stale.txt").write_text("only here")

    store = AnkiStore(path)
    store.endpoint = server
    store.sync_login("owner", "secret")
    store.sync()
    store.sync_if_idle(0)
    col.sync_collection(auth, False)
    assert col.card_count() == 1  # nothing was merged up

    assert store.full_download()["state"] == "ok"
    wait_for_media(store.col)
    progress = store._media_progress(store._load()["media_usn"])
    assert progress["files"] == 1 and progress["done"] == progress["total"] > 0
    assert [store.col.get_note(n)["Front"] for n in store.col.find_notes("")] == ["Frage"]
    assert store.sync()["state"] == "ok"
    wait_for_media(store.col)
    col.sync_collection(auth, False)
    col.sync_media(auth)
    wait_for_media(col)
    assert col.card_count() == 1
    assert not (tmp_path / "desktop.media" / "stale.txt").exists()
    assert (path.with_suffix(".media") / "theirs.txt").exists()
    assert list((tmp_path / "app" / "backups").glob("media-before-sync-*/collection.media/stale.txt"))
    col.close()
    store.close()


def test_an_empty_server_never_empties_the_collection(tmp_path, server):
    path = tmp_path / "app" / "collection" / "collection.anki2"
    path.parent.mkdir(parents=True)
    copy = Collection(str(path))
    note = copy.new_note(copy.models.by_name("Basic"))
    note["Front"], note["Back"] = "keep me", "x"
    copy.add_note(note, copy.decks.id("Imported"))
    copy.close()
    store = AnkiStore(path)
    store.endpoint, store.sync_media = server, False
    store.sync_login("owner", "secret")
    assert store.full_download()["state"] == "full_upload"
    assert store.col.card_count() == 1
    store.close()
