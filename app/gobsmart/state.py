"""GobSmart's own data. Nothing here goes into the Anki collection."""

import json
import sqlite3
import threading
import time
from pathlib import Path


class State:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        # The project's earlier name: carry its choices, rewrites and explanations over once.
        for suffix in ("", "-wal", "-shm"):
            old, new = path.with_name("handsoff.db" + suffix), path.with_name(path.name + suffix)
            if old.exists() and not path.exists() and not new.exists():
                old.rename(new)
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._lock = threading.Lock()
        self._db.execute("create table if not exists skipped (card_id integer primary key, label text, until integer not null default 0)")
        if "until" not in [column[1] for column in self._db.execute("pragma table_info(skipped)")]:
            # Marks from when skipping was for good: they count as over.
            self._db.execute("alter table skipped add column until integer not null default 0")
        self._db.execute("create table if not exists flagged (card_id integer primary key, label text)")
        self._db.execute("create table if not exists rewrites (key text primary key, result text)")
        self._db.execute("create table if not exists explanations (key text, n integer, text text, primary key (key, n))")
        self._db.execute("create table if not exists choices (role text primary key, backend text)")
        self._db.execute("create table if not exists session (id integer primary key, value text)")
        self._db.execute("create table if not exists answers (request_id text primary key, card_id integer)")

    def get_rewrite(self, key: str):
        rows = self._run("select result from rewrites where key = ?", key)
        return rows[0][0] if rows else None

    def put_rewrite(self, key: str, result: str):
        self._run("insert or replace into rewrites values (?, ?)", key, result)

    def explanations(self, key: str) -> list:
        return [r[0] for r in self._run("select text from explanations where key = ? order by n", key)]

    def add_explanation(self, key: str, n: int, text: str):
        self._run("insert or ignore into explanations values (?, ?, ?)", key, n, text)

    def choices(self) -> dict:
        return dict(self._run("select role, backend from choices"))

    def clear_choice(self, role: str):
        self._run("delete from choices where role = ?", role)

    def set_choice(self, role: str, backend: str):
        self._run("insert or replace into choices values (?, ?)", role, backend)

    def session(self) -> dict:
        rows = self._run("select value from session")
        return json.loads(rows[0][0]) if rows else {}

    def save_session(self, value: dict):
        self._run("insert or replace into session values (0, ?)", json.dumps(value))

    def _run(self, sql, *args):
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def skip(self, card_id: int, label: str, until: int):
        """Not asked again before `until` (the end of the day). GobSmart's own: Anki is not touched."""
        self._run("insert or replace into skipped (card_id, label, until) values (?, ?, ?)", card_id, label, until)

    def unskip(self, card_id: int):
        self._run("delete from skipped where card_id = ?", card_id)

    def skipped(self) -> dict:
        return dict(self._run("select card_id, label from skipped where until > ?", int(time.time())))

    def toggle_flag(self, card_id: int, label: str) -> bool:
        """GobSmart's own note that something is wrong with a card; Anki is not touched."""
        if card_id in self.flagged():
            self.unflag(card_id)
            return False
        self._run("insert into flagged values (?, ?)", card_id, label)
        return True

    def unflag(self, card_id: int):
        self._run("delete from flagged where card_id = ?", card_id)

    def flagged(self) -> dict:
        return dict(self._run("select card_id, label from flagged"))

    def answered(self, request_id: str) -> bool:
        return bool(self._run("select 1 from answers where request_id = ?", request_id))

    def record(self, request_id: str, card_id: int):
        self._run("insert into answers values (?, ?)", request_id, card_id)
