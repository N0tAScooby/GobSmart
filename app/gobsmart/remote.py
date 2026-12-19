"""The app's view of the headless Anki container: the same methods as AnkiStore."""

import threading
from pathlib import Path

import httpx

from .store import CardData, NotFound, Stale
from .sync import SyncError


class RemoteStore:
    def __init__(self, url: str, token: str, path: Path, client: httpx.Client | None = None):
        self.path = path  # shared volume: media files are read directly
        self._lock = threading.RLock()
        self.client = client or httpx.Client(base_url=url, timeout=900,
                                             headers={"Authorization": f"Bearer {token}"})

    @property
    def exists(self) -> bool:
        return self.path.exists()

    def _call(self, method: str, *args):
        try:
            response = self.client.post(f"/rpc/{method}", json=list(args))
        except httpx.HTTPError as error:
            raise SyncError(f"Anki container unreachable ({type(error).__name__})") from error
        if response.status_code == 404:
            raise NotFound(response.text)
        if response.status_code == 409:
            raise Stale(response.text)
        if response.status_code != 200:
            raise SyncError(response.text)
        return response.json()

    def decks(self):
        return self._call("decks")

    def queue(self, deck_id, limit=10000):
        return tuple(self._call("queue", deck_id, limit))

    def upcoming(self, days):
        return self._call("upcoming", days)

    def card_decks(self, card_ids):   # JSON turns the ids into strings
        return {int(card): deck for card, deck in self._call("card_decks", list(card_ids)).items()}

    def waiting(self, card_ids):
        return set(self._call("waiting", list(card_ids)))

    def sample(self, deck, notetype, limit):
        return self._call("sample", deck, notetype, limit)

    def day_ends(self, tz="UTC"):
        return self._call("day_ends", tz)

    def history(self, tz="UTC"):
        return self._call("history", tz)

    def card(self, card_id):
        return CardData(**self._call("card", card_id))

    def rendered(self, card_id):
        return tuple(self._call("rendered", card_id))

    def answer(self, deck_id, card_id, reps, rating, think_ms=0):
        self._call("answer", deck_id, card_id, reps, rating, think_ms)

    def intervals(self, card_id):
        return self._call("intervals", card_id)

    def undo(self):
        return self._call("undo")

    def sync_status(self):
        return self._call("sync_status")

    def sync_login(self, user, password):
        return self._call("sync_login", user, password)

    def sync_logout(self):
        return self._call("sync_logout")

    def sync(self):
        return self._call("sync")

    def full_download(self):
        return self._call("full_download")

    def close(self):
        self.client.close()
