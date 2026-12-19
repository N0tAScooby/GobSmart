"""Generate speech ahead of time, so reviews start at once and slow models do not matter."""

import datetime
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from .tts import SpeechError

log = logging.getLogger("gobsmart.pregen")
SAMPLE = 400   # cards a dry run looks at: a question before a run needs a quick estimate, not every card

class Pregen:
    def __init__(self, settings, store, state, speech, prepare, extras=lambda: [], sync=lambda: None, before_making=lambda: None):
        """prepare(card_id) -> list of audio items for a speakable card, else None."""
        self.settings, self.store, self.state, self.speech, self.prepare = settings, store, state, speech, prepare
        self.extras = extras  # phrases and deck titles, so the voice does not change mid-session
        self.before_making = before_making  # what must be known before those are worded
        self.sync = sync
        self.status = {"running": False}
        self.cancelled = False
        self._lock = threading.Lock()

    def run(self, days: int, max_chars: int, dry_run: bool = False) -> dict:
        """days: reviews due within this many days, plus today's queue. -1 means every card."""
        if not self._lock.acquire(blocking=False):
            return self.status
        try:
            status = {"running": True, "dry_run": dry_run, "cards": 0, "new_chars": 0, "local_chars": 0, "files": 0,
                      "rewrite_cards": 0, "rewrite_tokens_in": 0, "rewrite_tokens_out": 0, "rewrite_paid": False, "rewrite_model": "",
                      "paid_chars": {}, "errors": 0,
                      "done": 0, "total": 0, "stopped": ""}
            self.status = status
            self.cancelled = False   # before the sync: a cancel pressed while it runs must count
            if not dry_run:
                self.sync()
            seen = set()
            card_ids = self.store.upcoming(days)
            scale = 1.0
            if dry_run and len(card_ids) > SAMPLE:   # evenly spread over the collection, then scaled up
                scale = len(card_ids) / SAMPLE
                card_ids = [card_ids[int(i * scale)] for i in range(SAMPLE)]
                status["sampled"] = SAMPLE
            status["total"] = len(card_ids)
            log.info("Audio job%s: %d cards to check", " (dry run)" if dry_run else "", len(card_ids))

            guard = threading.Lock()
            voice = self.speech.generator   # what is generated with; reviews have their own order

            def free(lang):
                return self.speech.free(lang, voice(lang))
            todo = []   # (text, language) still to be spoken, in the order cards come

            def collect(items):
                with guard:
                    for text, lang in items:
                        if (text, lang) not in seen and not self.speech.cached(text, lang, voice(lang)):
                            seen.add((text, lang))
                            todo.append((text, lang))

            def card(card_id):
                if self.cancelled:
                    return
                missing = []   # a dry run also counts the cards the language model would be asked about
                extra = {"missing": missing} if dry_run else {}
                items = self.prepare(card_id, rewrite=not dry_run, **extra)
                for estimate in missing:
                    with guard:
                        status["rewrite_cards"] += 1
                        status["rewrite_tokens_in"] += estimate["tokens_in"]
                        status["rewrite_tokens_out"] += estimate["tokens_out"]
                        status["rewrite_paid"], status["rewrite_model"] = estimate["paid"], estimate["model"]
                if items is not None:
                    with guard:
                        status["cards"] += 1
                    collect(items)
                with guard:
                    status["done"] += 1

            def speak(item):
                text, lang = item
                with guard:
                    if self.cancelled or status["stopped"]:
                        return
                    # An endpoint without a key is our own and costs nothing: no limit.
                    if free(lang):
                        status["local_chars"] += len(text)
                    elif status["new_chars"] + len(text) > max_chars:
                        status["stopped"] = "character limit reached"
                        return
                    else:
                        status["new_chars"] += len(text)
                        status["paid_chars"][lang] = status["paid_chars"].get(lang, 0) + len(text)
                if not dry_run:
                    # With a single copy of the voice, a review in progress comes first.
                    while free(lang) and self.speech.live() and self.speech.workers() <= 1 and not self.cancelled:
                        time.sleep(2)
                    try:
                        self.speech.audio(text, lang, voice(lang))
                        with guard:
                            status["files"] += 1
                    except SpeechError as error:
                        with guard:
                            status["errors"] += 1
                            if status["errors"] >= 5:  # no money or provider down: stop asking
                                status["stopped"] = str(error)
                with guard:
                    status["done"] += 1

            if not dry_run:   # the price question must come fast, and before anything is paid for
                self.before_making()
            collect(self.extras())
            # Phrases and deck titles are all counted, so they are not scaled with the cards.
            fixed = {key: sum(len(t) for t, l in todo if self.speech.free(l, voice(l)) == own)
                     for key, own in (("local_chars", True), ("new_chars", False))}
            # First all the text work (the language model), then all the speech (the voice model),
            # one language after the other: a small machine holds only one model at a time.
            with ThreadPoolExecutor(1 if dry_run else max(1, self.speech.workers() - 1)) as pool:
                list(pool.map(card, card_ids))
            status.update(phase="speech", done=0, total=len(todo))
            # Paid speech keeps the order of the cards, so a character limit is spent on what is due first.
            # Our own voice goes one language after the other (stable: cards stay in order within one).
            todo = [i for i in todo if not free(i[1])] + sorted(
                (i for i in todo if free(i[1])), key=lambda item: item[1])
            # Several at once, one copy of the local voice left free for live reviews.
            workers = 1 if dry_run else max(1, self.speech.workers() - 1)
            with ThreadPoolExecutor(workers) as pool:
                list(pool.map(speak, todo))
            if scale > 1:
                for key in ("cards", "rewrite_cards", "rewrite_tokens_in", "rewrite_tokens_out", "new_chars", "local_chars"):
                    status[key] = fixed.get(key, 0) + round((status[key] - fixed.get(key, 0)) * scale)
                status["paid_chars"] = {lang: round(chars * scale) for lang, chars in status["paid_chars"].items()}
            if self.cancelled:
                status["stopped"] = "cancelled"
            log.info("Audio job done: %d files made, %d errors%s", status["files"], status["errors"],
                     f", stopped: {status['stopped']}" if status["stopped"] else "")
            return status
        finally:
            self.status["running"] = False
            self._lock.release()

    def start_schedule(self):
        """Run once a day at PREGEN_AT (HH:MM, container time, UTC by default)."""
        if not self.settings.pregen_at:
            return
        hour, minute = map(int, self.settings.pregen_at.split(":"))

        def loop():
            while True:
                now = datetime.datetime.now()
                due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                if due <= now:
                    due += datetime.timedelta(days=1)
                time.sleep((due - now).total_seconds())
                try:
                    log.info("Pregeneration: %s", self.run(self.settings.pregen_days, self.settings.pregen_max_chars))
                except Exception:
                    log.exception("Pregeneration failed")

        threading.Thread(target=loop, daemon=True).start()
