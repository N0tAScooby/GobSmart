"""All access to the Anki collection. One lock, one open collection."""

import logging
import threading
import time
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from anki.collection import Collection
from anki.errors import InvalidInput

from .sync import Syncing

log = logging.getLogger("gobsmart.anki")


@dataclass
class CardData:
    card_id: int
    ord: int
    notetype: str
    is_cloze: bool
    deck: str
    fields: dict
    question_fields: list  # field names the question template renders
    reps: int = 0  # reviews so far, to detect a rating for an outdated view
    answer_fields: list = field(default_factory=list)  # fields the back template adds to the front


def template_fields(template: str, names: list, front: bool) -> list:
    """Fields a card template prints, in order. Section tags such as {{#Hint}} print nothing."""
    used = []
    for tag in re.findall(r"\{\{([^{}]+)\}\}", template):
        *filters, name = [part.strip() for part in tag.split(":")]
        if tag.lstrip()[:1] in "#^/!" or (front and "type" in filters):  # front: just a box to type in
            continue
        if name in names and name not in used:
            used.append(name)
    return used


class NotFound(Exception):
    pass


class Stale(Exception):
    """The card was already rated, or is not due in this deck."""


class AnkiStore(Syncing):
    def __init__(self, path: Path):
        self.path = path
        self._col = None
        self._lock = threading.RLock()
        self._undo_step = None
        self._dirty, self._touched = False, 0.0  # reviews not yet synced

    @property
    def exists(self) -> bool:
        return self.path.exists()

    @property
    def col(self) -> Collection:
        if self._col is None:
            if not self.exists:
                raise NotFound("No collection. Import one or create the demo (see README).")
            self._col = Collection(str(self.path))
        return self._col

    def close(self):
        with self._lock:
            if self._col is not None:
                self._col.close()
                self._col = None

    def decks(self) -> list:
        with self._lock:
            result = []

            def walk(node, parents):
                for child in node.children:
                    path = parents + [child.name]
                    result.append({
                        "id": child.deck_id, "name": "::".join(path), "depth": len(parents),
                        "new": child.new_count, "learn": child.learn_count, "review": child.review_count,
                        "collapsed": bool(child.collapsed),
                    })
                    walk(child, path)

            walk(self.col.sched.deck_due_tree(), [])
            return result

    def queue(self, deck_id: int, limit: int = 10000):
        """Card ids in scheduling order, plus Anki's counts (new, learning, review)."""
        with self._lock:
            if self.col.decks.get(deck_id, default=False) is None:
                raise NotFound("Unknown deck")
            if self.col.decks.get_current_id() != deck_id:
                self.col.decks.set_current(deck_id)
            queued = self.col.sched.get_queued_cards(fetch_limit=limit)
            counts = {"new": queued.new_count, "learn": queued.learning_count, "review": queued.review_count}
            return [entry.card.id for entry in queued.cards], counts

    def upcoming(self, days: int) -> list:
        """Today's queue of every deck, then reviews due within `days`. -1: every card."""
        with self._lock:
            ids = []
            for deck in self.decks():
                if deck["depth"] == 0:
                    ids += self.queue(deck["id"])[0]
            query = "-is:suspended" if days < 0 else f"-is:suspended prop:due<={int(days)}"
            ids += self.col.find_cards(query)
            return list(dict.fromkeys(ids))

    def waiting(self, card_ids) -> set:
        """Learning cards whose next step is not due yet."""
        with self._lock:
            ids = ",".join(str(int(c)) for c in card_ids) or "0"
            return set(self.col.db.list(
                f"select id from cards where id in ({ids}) and queue = 1 and due > ?", int(time.time())))

    def sample(self, deck: str, notetype: str, limit: int) -> list:
        """Fields of some notes of one type in one deck, spread across it."""
        with self._lock:
            did, mid = self.col.decks.id_for_name(deck), self.col.models.id_for_name(notetype)
            if not did or not mid:
                return []
            rows = self.col.db.list(
                "select n.flds from notes n where n.mid = ? and n.id in (select nid from cards where did = ?) "
                "order by n.id % 997, n.id limit ?", mid, did, int(limit))
            names = [f["name"] for f in self.col.models.get(mid)["flds"]]
            return [dict(zip(names, row.split("\x1f"))) for row in rows]

    def day_ends(self, tz: str = "UTC") -> int:
        """When the current day is over: the next of Anki's rollover hour in the user's time zone."""
        try:
            zone = ZoneInfo(tz)
        except (KeyError, ValueError, OSError):
            log.warning("Unknown time zone %r: counting days in UTC", tz[:60])
            zone = ZoneInfo("UTC")
        with self._lock:
            hour = self.col.get_config("rollover", 4)
        today = (datetime.now(zone).replace(tzinfo=None) - timedelta(hours=hour)).date()
        end = datetime.combine(today + timedelta(days=1), datetime.min.time().replace(hour=hour), zone)
        return int(end.timestamp())

    def history(self, tz: str = "UTC") -> dict:
        """Reviews per day, keyed by days ago (0: today), and today's date.

        A day ends at Anki's rollover hour in the user's time zone, not in the container's."""
        try:
            zone = ZoneInfo(tz)
        except (KeyError, ValueError, OSError):
            log.warning("Unknown time zone %r: counting days in UTC", tz[:60])
            zone = ZoneInfo("UTC")
        with self._lock:
            rollover = timedelta(hours=self.col.get_config("rollover", 4))
            # Quarter hours, so that every time zone's offset falls on a boundary.
            # ease 0 marks manual rescheduling, which is not a review.
            rows = self.col.db.all("select id / 900000, count() from revlog where ease > 0 group by 1")

        def day(seconds):  # wall clock time, so summer time is followed
            return (datetime.fromtimestamp(seconds, zone).replace(tzinfo=None) - rollover).date()

        today, days = day(time.time()), Counter()
        for quarter, n in rows:
            days[str((today - day(quarter * 900)).days)] += n
        return {"date": today.isoformat(), "days": dict(days)}

    def card(self, card_id: int) -> CardData:
        with self._lock:
            card = self._get(card_id)
            note = card.note()
            notetype = note.note_type()
            is_cloze = notetype["type"] == 1
            template = notetype["tmpls"][0 if is_cloze else card.ord]
            names = list(note.keys())
            front = template_fields(template["qfmt"], names, front=True)
            back = template_fields(template["afmt"], names, front=False)
            return CardData(
                card_id=card.id, ord=card.ord, notetype=notetype["name"], is_cloze=is_cloze,
                deck=self.col.decks.name(card.odid or card.did), fields=dict(note.items()),
                question_fields=front, reps=card.reps,
                answer_fields=[name for name in back if name not in front],
            )

    def _get(self, card_id: int):
        try:
            return self.col.get_card(card_id)
        except Exception as error:
            raise NotFound("Unknown card") from error

    def answer(self, deck_id: int, card_id: int, reps: int, rating: int, think_ms: int = 0):
        """rating: 1 again, 2 hard, 3 good, 4 easy."""
        if rating not in (1, 2, 3, 4):
            raise ValueError("rating must be 1-4")
        with self._lock:
            # Anki would accept a rating for any card once its queue is dropped.
            if card_id not in self.queue(deck_id)[0] or self._get(card_id).reps != reps:
                raise Stale("This card was already rated or is no longer due.")
            try:
                self._answer(card_id, rating, think_ms)
            except InvalidInput as error:
                if "top of queue" not in str(error):
                    raise
                # Anki only answers the head of its queue, and skipped cards can sit in
                # front. Reopening drops the queue without writing to the collection.
                self.col.close()
                self.col.reopen()
                self._answer(card_id, rating, think_ms)
            self._undo_step = self.col.undo_status().last_step
            self._dirty, self._touched = True, time.monotonic()

    def _answer(self, card_id: int, rating: int, think_ms: int):
        card = self._get(card_id)
        card.start_timer()
        card.timer_started = time.time() - min(max(think_ms, 0), card.time_limit()) / 1000
        states = self.col._backend.get_scheduling_states(card_id)
        answer = self.col.sched.build_answer(card=card, states=states, rating=rating - 1)
        self.col.sched.answer_card(answer)

    def intervals(self, card_id: int) -> list:
        """What Anki shows above the four rating buttons, e.g. "10m", "4d"."""
        with self._lock:
            states = self.col._backend.get_scheduling_states(card_id)
            # Anki wraps numbers in invisible direction marks; drop them.
            return [t.replace("\u2068", "").replace("\u2069", "") for t in self.col.sched.describe_next_states(states)]

    def undo(self) -> bool:
        """Undo the last rating made through this store, and nothing else."""
        with self._lock:
            if self._undo_step is None or self.col.undo_status().last_step != self._undo_step:
                return False
            self.col.undo()
            self._undo_step = None
            # The in-memory queue may not know the restored card. Rebuild it.
            self.col.close()
            self.col.reopen()
            return True
