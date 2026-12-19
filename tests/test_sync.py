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
