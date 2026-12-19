"""Sync with AnkiWeb (or any Anki sync server) through Anki's own sync code.

The rules: the password is used once and only the sync key is kept; a backup comes before
every sync; a full sync is never decided here, and this app never does a full upload."""

import json
import logging
import os
import sqlite3
import tempfile
import time
from pathlib import Path

from anki.collection import Collection
from anki.sync_pb2 import SyncAuth

log = logging.getLogger("gobsmart.sync")

# SyncCollectionResponse.ChangesRequired
FULL = {2: "full_sync", 3: "full_download", 4: "full_upload"}


class SyncError(Exception):
    pass


class Syncing:
    """Mixed into AnkiStore, which provides col, path and _lock."""

    endpoint = ""          # empty: AnkiWeb
    sync_media = True

    @property
    def _account(self):
        return self.path.parent.parent / "sync.json"

    def _load(self) -> dict:
        try:
            return json.loads(self._account.read_text())
        except (OSError, ValueError):
            return {}

    def _save(self, account: dict):
        self._account.parent.mkdir(parents=True, exist_ok=True)
        self._account.touch(mode=0o600)
        self._account.write_text(json.dumps(account))

    def _auth(self) -> SyncAuth:
        account = self._load()
        if not account.get("hkey"):
            raise SyncError("not_logged_in")
        return SyncAuth(hkey=account["hkey"], endpoint=account.get("endpoint") or None, io_timeout_secs=60)

    def sync_status(self) -> dict:
        account = self._load()
        media = None
        if account.get("hkey") and self._col is not None:
            try:
                status = self._col.media_sync_status()
                media = "syncing" if status.active else None
            except Exception as error:
                log.warning("Media sync failed: %s", error)
                media = "failed"
        return {"logged_in": bool(account.get("hkey")), "user": account.get("user", ""),
                "last": account.get("last", 0), "state": account.get("state", ""), "media": media,
                "progress": self._media_progress(account.get("media_usn", 0)) if media == "syncing" else None}

    def sync_login(self, user: str, password: str) -> dict:
        with self._lock:
            self._ensure_collection()
            try:
                auth = self.col.sync_login(user, password, self.endpoint or None)
            except Exception as error:
                raise SyncError(str(error)) from error
            self._save({"hkey": auth.hkey, "endpoint": self.endpoint, "user": user, "state": "new"})
            return self.sync_status()

    def sync_logout(self) -> dict:
        with self._lock:
            self._account.unlink(missing_ok=True)
            return self.sync_status()

    def _ensure_collection(self):
        """A first login on a fresh install: start with an empty collection to download into."""
        if self._col is None and not self.exists:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            from anki.collection import Collection
            self._col = Collection(str(self.path))

    def backup(self):
        folder = self.path.parent.parent / "backups"
        folder.mkdir(parents=True, exist_ok=True)
        self.col.create_backup(backup_folder=str(folder), force=True, wait_for_completion=True)

    def _remember_endpoint(self, output):
        """What a sync answer tells us for later: where to go, and where the media ends."""
        found = {"endpoint": output.new_endpoint} if output.new_endpoint else {}
        if output.server_media_usn:
            found["media_usn"] = output.server_media_usn
        if found:
            self._save({**self._load(), **found})

    def _media_progress(self, total: int) -> dict:
        """How far the media sync is, read from Anki's own bookkeeping."""
        folder = self.path.with_suffix(".media")
        files = sum(1 for _ in os.scandir(folder)) if folder.is_dir() else 0
        try:
            db = sqlite3.connect(f"file:{self.path.with_suffix('.media.db2')}?mode=ro", uri=True, timeout=0.2)
            try:
                done = db.execute("select lastUsn from meta").fetchone()[0]
            finally:
                db.close()
        except (sqlite3.Error, TypeError):
            done = 0  # not readable right now: the bar just has no value
        return {"files": files, "done": min(done, total), "total": total}

    def sync(self) -> dict:
        """A normal, two-way sync. Only for a collection that was downloaded from this
        account; anything else waits for the owner to press download."""
        with self._lock:
            auth = self._auth()
            if self._load().get("state") != "ok":
                return self.sync_status()
            try:
                self.backup()
                output = self.col.sync_collection(auth, self.sync_media)
            except Exception as error:
                raise SyncError(str(error)) from error
            self._remember_endpoint(output)
            account = self._load()
            account["state"] = FULL.get(output.required, "ok")
            if account["state"] == "ok":
                account["last"] = int(time.time())
                self._undo_step = None  # syncing ends Anki's undo history
                self._dirty = False
            self._save(account)
            return self.sync_status()

    def _probe(self):
        """Ask the server what it holds, using an empty collection: nothing of ours can
        be merged into the account that way."""
        with tempfile.TemporaryDirectory() as folder:
            empty = Collection(str(Path(folder) / "empty.anki2"))
            try:
                return empty.sync_collection(self._auth(), False)
            finally:
                empty.close()

    def _set_media_aside(self):
        """Before the first download: media from an import must not be uploaded by the
        media sync, so it is moved away and fetched afresh."""
        folder = self.path.with_suffix(".media")
        if not folder.is_dir() or not any(folder.iterdir()):
            return
        aside = self.path.parent.parent / "backups" / f"media-before-sync-{int(time.time())}"
        aside.mkdir(parents=True)
        self.col.close()
        for item in (folder, self.path.with_suffix(".media.db2")):
            if item.exists():
                item.rename(aside / item.name)
        folder.mkdir()
        self.col.reopen()

    def full_download(self) -> dict:
        """Replace the local collection with the server's. Only on the owner's request,
        and nothing is sent to the server's collection."""
        with self._lock:
            self._auth()
            try:
                self.backup()
                output = self._probe()
                if output.required not in (2, 3):  # nothing there: downloading would empty us
                    account = {**self._load(), "state": "full_upload"}
                    self._save(account)
                    return self.sync_status()
                self._remember_endpoint(output)
                auth = self._auth()
                if self.sync_media and self._load().get("state") == "new":
                    self._set_media_aside()
                self.col.close_for_full_sync()
                try:
                    self.col.full_upload_or_download(auth=auth, server_usn=None, upload=False)
                finally:
                    self.col.reopen(after_full_sync=True)
                account = {**self._load(), "state": "ok", "last": int(time.time())}
                self._save(account)
                self._undo_step, self._dirty = None, False
                if self.sync_media:
                    self.col.sync_media(auth)  # continues in the background
            except Exception as error:
                raise SyncError(str(error)) from error
            return self.sync_status()

    def sync_if_idle(self, seconds: int = 180):
        """Reviews that were not synced, and nothing happening for a while."""
        if self._dirty and time.monotonic() - self._touched > seconds:
            try:
                self.sync()
            except SyncError as error:
                log.warning("Sync failed: %s", error)
                self._touched = time.monotonic()  # try again later
