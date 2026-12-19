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

UNDO_DEPTH = 100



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
        self._rated = []  # what each rating changed, newest last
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

    def card_decks(self, card_ids) -> dict:
        """{card id: name of the deck it belongs to}."""
        with self._lock:
            ids = ",".join(str(int(c)) for c in card_ids) or "0"
            rows = self.col.db.all(f"select id, case when odid > 0 then odid else did end from cards where id in ({ids})")
            names = {did: self.col.decks.name(did) for did in {row[1] for row in rows}}
            return {card_id: names[did] for card_id, did in rows}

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

    def rendered(self, card_id: int) -> tuple:
        """Question and answer as Anki's templates render them; the answer without the repeated question."""
        with self._lock:
            output = self._get(card_id).render_output()
        return output.question_text, re.split(r"(?i)<hr[^>]*\bid=[\"']?answer\b[^>]*>", output.answer_text)[-1]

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
            queued = self.queue(deck_id)[0]
            if card_id not in queued or self._get(card_id).reps != reps:
                raise Stale("This card was already rated or is no longer due.")
            before, tags = self._snapshot(card_id)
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
            after = self._snapshot(card_id)[0]
            self._rated.append({
                "card": card_id, "tags": tags, "day": self.col.sched.today,
                "log": self.col.db.scalar("select max(id) from revlog where cid = ?", card_id),
                # the card and any sibling the answer touched (buried), as they were and became
                "cards": {c: (before[c], after[c]) for c in before if before[c] != after[c]},
            })
            del self._rated[:-UNDO_DEPTH]
            self._dirty, self._touched = True, time.monotonic()

    def _snapshot(self, card_id: int):
        """Every card of this card's note as stored, and the note's tags."""
        note = self._get(card_id).note()
        return {c: self.col._backend.get_card(c) for c in note.card_ids()}, list(note.tags)

    def _unchanged(self, card_id: int, expected) -> bool:
        """Still as our rating left it: not reviewed or edited elsewhere since. A sync alone only
        changes the update number."""
        try:
            now = self.col._backend.get_card(card_id)
        except Exception:  # deleted meanwhile
            return False
        then = type(now)()
        then.CopyFrom(expected)
        now.usn = then.usn = 0
        return now == then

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

    def undo(self) -> int | None:
        """Take back the newest rating made through this store, and nothing else. Its card id.

        Anki's own undo ends with a sync, so the cards are put back as they were. That is an ordinary
        change, which the next sync carries to the account."""
        with self._lock:
            while self._rated:
                rating = self._rated.pop()
                card_id, cards = rating["card"], rating["cards"]
                if card_id not in cards or not self._unchanged(card_id, cards[card_id][1]):
                    log.warning("Card %d was changed elsewhere since it was rated: left as it is", card_id)
                    continue
                restore = [before for c, (before, after) in cards.items() if self._unchanged(c, after)]
                self.col._backend.update_cards(cards=restore, skip_undo_entry=True)
                note = self._get(card_id).note()
                if note.tags != rating["tags"]:  # "leech"
                    note.tags = rating["tags"]
                    self.col.update_note(note, skip_undo_entry=True)
                # A review that was never sent leaves the log. One that was stays: removing it here
                # would only make the two collections disagree.
                self.col.db.execute("delete from revlog where id = ? and usn = -1", rating["log"])
                if rating["day"] == self.col.sched.today:  # give the daily limit its card back
                    before = cards[card_id][0]
                    self.col._backend.update_stats(
                        deck_id=before.deck_id, new_delta=-int(before.queue == 0),
                        review_delta=-int(before.queue == 2), millisecond_delta=0)
                self.col.close()  # the built queue does not know the restored card
                self.col.reopen()
                self._dirty, self._touched = True, time.monotonic()
                return card_id
            return None
