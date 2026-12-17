"""Generate speech ahead of time, so reviews start at once and slow models do not matter."""

import datetime
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from .tts import SpeechError

log = logging.getLogger("gobsmart.pregen")


class Pregen:
    def __init__(self, settings, store, state, speech, prepare, extras=lambda: [], sync=lambda: None):
        """prepare(card_id) -> list of audio items for a speakable card, else None."""
        self.settings, self.store, self.state, self.speech, self.prepare = settings, store, state, speech, prepare
        self.extras = extras  # phrases and deck titles, so the voice does not change mid-session
        self.sync = sync
        self.status = {"running": False}
        self.cancelled = False
        self._lock = threading.Lock()

    def run(self, days: int, max_chars: int, dry_run: bool = False) -> dict:
        """days: reviews due within this many days, plus today's queue. -1 means every card."""
        if not self._lock.acquire(blocking=False):
            return self.status
        try:
            status = {"running": True, "dry_run": dry_run, "cards": 0, "new_chars": 0, "local_chars": 0, "files": 0, "errors": 0,
                      "done": 0, "total": 0, "stopped": ""}
            self.status = status
            if not dry_run:
                self.sync()
            skipped = self.state.skipped()
            seen = set()
            self.cancelled = False
            card_ids = self.store.upcoming(days)
            status["total"] = len(card_ids)
            log.info("Audio job%s: %d cards to check", " (dry run)" if dry_run else "", len(card_ids))

            guard = threading.Lock()

            def speak(items):
                for text, lang in items:
                    with guard:
                        if self.cancelled or status["stopped"]:
                            return
                        if (text, lang) in seen or self.speech.cached(text, lang):
                            continue
                        seen.add((text, lang))
                        # An endpoint without a key is our own and costs nothing: no limit.
                        if self.speech.free(lang):
                            status["local_chars"] += len(text)
                        elif status["new_chars"] + len(text) > max_chars:
                            status["stopped"] = "character limit reached"
                            return
                        else:
                            status["new_chars"] += len(text)
                    if dry_run:
                        continue
                    try:
                        self.speech.audio(text, lang)
                        with guard:
                            status["files"] += 1
                    except SpeechError as error:
                        with guard:
                            status["errors"] += 1
                            if status["errors"] >= 5:  # no money or provider down: stop asking
                                status["stopped"] = str(error)

            def card(card_id):
                if self.cancelled or status["stopped"]:
                    return
                items = None if card_id in skipped else self.prepare(card_id, rewrite=not dry_run)
                if items is not None:
                    with guard:
                        status["cards"] += 1
                    speak(items)
                with guard:
                    status["done"] += 1

            speak(self.extras())
            # Several cards at once, one copy of the local voice left free for live reviews.
            workers = 1 if dry_run else max(1, self.settings.speech_workers - 1)
            with ThreadPoolExecutor(workers) as pool:
                list(pool.map(card, card_ids))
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
