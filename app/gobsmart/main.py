import collections
import contextlib
import dataclasses
import hashlib
import hmac
import logging
import mimetypes
import secrets
import tarfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .deckname import DeckNames
from . import pictures
from .cards import Part, Rules, Skip, clean
from .config import Settings, load_token
from . import logs, prices
from .logs import reason
from .detect import Detector
from .explain import ExplainError, Explainer
from .pregen import Pregen
from .transfer import import_archive, stream_export, wanted
from .remote import RemoteStore
from .rewrite import Rewriter
from .languages import LANGUAGES
from .routing import LOCAL_SPEECH, ROLES, SPEECH_ROLES
from .speakable import deck_title
from .state import State
from .store import AnkiStore, NotFound, Stale
from .sync import SyncError
from .tts import Speech, SpeechError, segments

log = logging.getLogger("gobsmart.app")

MAX_OFFLINE_CARDS = 3000   # a week of a very large collection; more would not fit a phone anyway
DAILY_GOAL = 50  # reviews


def summarize(history: dict) -> dict:
    """Streaks and totals from reviews per day, keyed by days ago."""
    days = {int(ago): n for ago, n in history.items() if int(ago) >= 0}
    best = run = 0
    previous = None
    for ago in sorted(days):
        run = run + 1 if previous == ago - 1 else 1
        previous, best = ago, max(best, run)
    # A day that is not over yet does not break the streak.
    ago = 0 if 0 in days else 1
    streak = 0
    while ago + streak in days:
        streak += 1
    total = sum(days.values())
    return {"days": days, "today": days.get(0, 0), "streak": streak, "best": best, "total": total,
            "year_days": sum(1 for ago in days if ago < 365),
            "average": round(total / len(days)) if days else 0, "goal": DAILY_GOAL}


# Things the app says by itself, so that no screen is needed.

PHRASES = {
    "de": {
        "done": "Keine Karte mehr fällig.", "undone": "Zurückgenommen.",
        "nothing": "Nichts zum Zurücknehmen.", "skipped": "Übersprungen.", "flagged": "Markiert.", "unflagged": "Markierung entfernt.",
        "stale": "Die Karte war schon bewertet.", "noexample": "Kein Beispiel.",
        "paused": "Pause.", "goal": "Tagesziel erreicht.", "stopped": "Sitzung beendet.", "ready": "Sprachbefehle bereit.",
        "help": "Sag zuerst Befehl, dann eines davon. Aufdecken zeigt die Antwort. Bewerten mit: nochmal, schwer, "
                "gut oder leicht. Wiederholen liest die Karte noch einmal vor. Außerdem: Beispiel, erklär mir mehr, "
                "zurück, überspringen, markieren, pause, weiter, stopp, dunkel, hell und Hilfe.",
    },
    "en": {
        "done": "No more cards due.", "undone": "Undone.", "nothing": "Nothing to undo.",
        "skipped": "Skipped.", "flagged": "Flagged.", "unflagged": "Flag removed.", "stale": "That card was already rated.", "noexample": "No example.",
        "paused": "Paused.", "goal": "Daily goal reached.", "stopped": "Session ended.", "ready": "Voice commands ready.",
        "help": "Say command first, then one of these. Show reveals the answer. Rate with again, hard, good or "
                "easy. Repeat reads the card once more. Also: example, explain more, undo, skip, flag, pause, continue, "
                "stop, dark, light and help.",
    },
}

MESSAGES = {
    "de": {"no_card": "Diese Karte kann nicht erklärt werden.", "unavailable": "Das ist gerade nicht verfügbar.",
           "no_model": "Kein Sprachmodell für Erklärungen konfiguriert.",
           "failed": "Die Erklärung konnte nicht erzeugt werden."},
    "en": {"no_card": "This card cannot be explained.", "unavailable": "That is not available right now.",
           "no_model": "No language model is set up for explanations.",
           "failed": "The explanation could not be written."},
}


class SessionBody(BaseModel):
    deck_id: int | None = None
    random: bool = False  # due cards of all decks, in shuffled order
    sync: bool = True  # false: the client has just synced
    grouped: bool = False  # random, but one deck after the other
    look: bool = False     # only the cards that cannot be done by ear, read on screen


class AnswerBody(BaseModel):
    request_id: str = Field(min_length=8, max_length=64)
    card_id: int
    reps: int
    rating: int = Field(ge=1, le=4)
    think_ms: int = 0


class ChoiceBody(BaseModel):
    role: str
    backend: str
    rank: int = 0   # speech only: 0 the voice to generate with, 1 to 3 the preferred order in reviews


class SampleBody(BaseModel):
    lang: str
    backend: str


class LimitsBody(BaseModel):
    workers: int = Field(0, ge=0, le=8)   # 0: automatic
    models: int = Field(0, ge=0, le=3)


class PregenBody(BaseModel):
    days: int | None = None
    max_chars: int | None = None
    dry_run: bool = False


class CardBody(BaseModel):
    card_id: int


class SkipBody(CardBody):
    tz: str = "UTC"   # whose days a skip ends with


class LanguageBody(BaseModel):
    lang: str


class CardLanguageBody(BaseModel):
    deck: str = Field("", max_length=500)  # empty: the default for all cards
    lang: str = ""                         # empty: no choice of its own


class LoginBody(BaseModel):
    user: str = Field(max_length=200)
    password: str = Field(max_length=200)


def create_app(settings: Settings | None = None, speech: Speech | None = None,
               rewriter: Rewriter | None = None, explainer: Explainer | None = None) -> FastAPI:
    logs.setup()
    settings = settings or Settings.from_env()
    token = load_token(settings)
    if not settings.app_token:
        log.info("APP_TOKEN is empty. Read the generated one with: docker compose exec app cat /data/app_token")
    if settings.anki_url:
        store = RemoteStore(settings.anki_url, token, settings.collection_path)
    else:
        store = AnkiStore(settings.collection_path)
        store.endpoint, store.sync_media = settings.sync_endpoint, settings.sync_media
    state = State(settings.data_dir / "gobsmart.db")
    rules = Rules(settings.cards_config, settings.data_dir / "cards.toml")
    speech = speech or Speech(settings)
    detector = Detector(store)
    decknames = DeckNames(settings, state)
    rewriter = rewriter or Rewriter(settings, state)
    settings.choices.update(state.choices())
    settings.ui_lang = settings.choices.pop("ui_lang", settings.ui_lang)
    explainer = explainer or Explainer(settings, state)
    log.info("Started. Interface %s, rewrite %s, explanations %s; settings chosen: %s", settings.ui_lang,
             settings.choice("rewrite"), settings.choice("explain"), dict(settings.choices) or "none")
    audio_index: dict = {}  # audio id -> ("tts", text, lang) or ("media", file name)
    # Kept on disk too: a restart must not end a review in progress.
    session = {"deck_id": None, "random": False, "seed": "", "deck_of": {}, "done": [], "grouped": False, "current": "", "look": False,
               **state.session()}
    failures = collections.defaultdict(collections.deque)

    def authorize(request: Request):
        client = request.client.host if request.client else "?"
        recent = failures[client]
        while recent and recent[0] < time.monotonic() - 60:
            recent.popleft()
        if len(recent) >= 10:
            raise HTTPException(429, "Too many failed logins. Wait a minute.")
        given = request.headers.get("authorization", "").removeprefix("Bearer ")
        if not hmac.compare_digest(given.encode(), token.encode()):
            recent.append(time.monotonic())
            log.warning("Refused %s: wrong or missing API key", request.url.path)
            raise HTTPException(401, "Wrong or missing API key")

    @contextlib.asynccontextmanager
    async def lifespan(app):
        yield
        ahead.shutdown(cancel_futures=True)   # the look-ahead must not touch a closed collection

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, dependencies=[Depends(authorize)],
                  lifespan=lifespan)
    app.state.store = store

    @app.exception_handler(NotFound)
    def not_found(request, error):
        return Response(str(error), 404, media_type="text/plain")

    @app.exception_handler(Stale)
    def stale(request, error):
        return Response(str(error), 409, media_type="text/plain")

    @app.exception_handler(SyncError)
    def sync_failed(request, error):
        return Response(str(error), 502, media_type="text/plain")

    def message(name: str) -> str:
        return MESSAGES[settings.ui_lang][name]

    def try_sync():
        """Before a session and before pregeneration. Offline must not stop a review."""
        try:
            status = store.sync_status()
            if status["logged_in"] and status["state"] not in ("new", "full_sync", "full_download", "full_upload"):
                store.sync()
        except SyncError as error:
            log.warning("Sync failed: %s", error)

    def register(parts, voice=None) -> list:
        """Give each spoken part an audio id; long text becomes several.

        `parts` is what the screen shows, `voice` what is said, if that differs."""
        result = []
        for shown, part in zip(parts, voice or parts):
            if part.media:
                items = [("media", part.media)]
            else:
                pieces = segments(part.text, part.lang, speech.available)
                if len({lang for _, lang in pieces}) > 1 and speech.joinable(pieces):
                    items = [("joined", tuple(pieces))]
                else:
                    items = [("tts", *piece) for piece in pieces]
            ids = []
            for item in items:
                audio_id = hashlib.sha256(repr(item).encode()).hexdigest()[:32]
                audio_index[audio_id] = item
                ids.append(audio_id)
            playable = part.media or speech.available(part.lang)
            result.append({"text": shown.text, "lang": part.lang, "audio": ids if playable else []})
        return result

    def speakable_card(data, formulas: bool):
        try:
            shown = {name: data.fields.get(name, "") for name in data.question_fields + data.answer_fields}
            detected = detector.fields(data.deck, data.notetype, shown)
        except Exception as error:  # a guess is not worth failing a review over
            log.warning("Language detection failed for %s: %s", data.deck, type(error).__name__)
            detected = {}
        return rules.speak(data, formulas, settings.card_lang, settings.deck_langs, detected)

    def spoken_for(data, rewrite: bool | None = None, missing: list | None = None):  # examples are read on request only: not rewritten
        """What to say for a card: the card's text for the screen and, per side, for the voice.
        rewrite: True asks the language model (preparing), False only looks at what is stored (estimates).
        None is a review: it asks only if making audio during reviews is allowed."""
        review = rewrite is None
        if review:
            rewrite = settings.live_generation
        spoken = speakable_card(data, rewriter.enabled)
        if isinstance(spoken, Skip):
            return spoken, {}
        sides = {"question": spoken.question, "answer": spoken.answer, "example": spoken.example}
        parts = [p for p in spoken.question + spoken.answer if p.text and not p.media]
        rewritten = None
        if rewriter.enabled and parts:
            items = [(p.lang, p.text) for p in parts]
            rewritten = rewriter.rewrite(data.deck, items, ask=rewrite)
            if rewritten is None and not rewrite and missing is not None:
                estimate = rewriter.estimate(data.deck, items)
                if estimate:
                    missing.append(estimate)   # a real run would ask the model about this card
        if rewritten is None and (rewrite or review) and isinstance(speakable_card(data, False), Skip):
            return Skip("formula"), {}  # formulas must not be read raw
        said = dict(zip(map(id, parts), rewritten or []))
        return spoken, {name: [Part(said.get(id(p), p.text), p.lang, p.media) for p in side]
                        for name, side in sides.items()}

    def prepare(card_id: int, rewrite: bool | None = True, missing: list | None = None):
        """(text, language) of everything the speech engine would be asked for this card."""
        spoken, voice = spoken_for(store.card(card_id), rewrite, missing)
        if isinstance(spoken, Skip):
            return None
        return [piece for p in voice["question"] + voice["answer"] if not p.media
                for piece in segments(p.text, p.lang, speech.available)]

    def title_part(deck: str):
        name = deck.split("::")[-1]
        lang = decknames.language(name)
        if not speech.available(lang):
            lang = settings.ui_lang
        return Part(deck_title(name, lang), lang)

    def leaf_names() -> list:
        return list(dict.fromkeys(deck["name"].split("::")[-1] for deck in store.decks()))

    def extras():
        titles = [title_part(name) for name in leaf_names()]
        return [(text, settings.ui_lang) for text in PHRASES[settings.ui_lang].values()] + \
            [(title.text, title.lang) for title in titles]

    pregen = Pregen(settings, store, state, speech, prepare, extras, try_sync,
                    before_making=lambda: decknames.learn(leaf_names()))
    pregen.start_schedule()

    def shuffled(card_ids) -> list:
        """Stable for the session, so undo brings the same card back."""
        def chance(value):
            return hashlib.sha256(f"{session['seed']}:{value}".encode()).digest()

        order = sorted(card_ids, key=chance)
        later = store.waiting(order)  # just rated "again": not straight back
        if not session["grouped"]:
            order.sort(key=lambda c: c in later)
            return order
        # One deck after the other: the one being asked stays first until nothing in it is ready.
        deck = store.card_decks(order)
        order.sort(key=lambda c: (c in later, deck[c] != session["current"], chance(deck[c])))
        return order

    def due():
        """Card ids in the order to ask them, their counts, and the deck each is answered in."""
        if not session["random"]:
            if session["deck_id"] is None:
                raise HTTPException(409, "No session. Pick a deck first.")
            card_ids, counts = store.queue(session["deck_id"])
            return card_ids, counts, dict.fromkeys(card_ids, session["deck_id"])
        if session["deck_id"] is not None:  # random within one deck and its subdecks
            card_ids, counts = store.queue(session["deck_id"])
            return shuffled(card_ids), counts, dict.fromkeys(card_ids, session["deck_id"])
        deck_of, counts = {}, collections.Counter(new=0, learn=0, review=0)
        for deck in store.decks():
            if deck["depth"] == 0:
                card_ids, deck_counts = store.queue(deck["id"])
                deck_of.update(dict.fromkeys(card_ids, deck["id"]))
                counts.update(deck_counts)
        return shuffled(deck_of), dict(counts), deck_of

    ahead = ThreadPoolExecutor(max_workers=1)

    def look_ahead(card_ids):
        for card_id in card_ids:
            try:
                data = store.card(card_id)
                spoken, voice = spoken_for(data)
                if isinstance(spoken, Skip):
                    continue
                parts = [title_part(data.deck), *voice["question"], *voice["answer"]]
                for part in parts:  # free speech is also made ahead, so it does not keep anyone waiting
                    if not part.media:
                        for chunk, lang in segments(part.text, part.lang, speech.available):
                            if settings.live_generation and speech.available(lang) and speech.free(lang):
                                speech.audio(chunk, lang)
            except Exception as error:  # only a head start: the card is prepared again when asked
                log.warning("Look-ahead failed (%s)", type(error).__name__)

    coming: list = []   # the card ids after the one being asked, for the browser to fetch ahead

    def save_session():
        state.save_session({k: session[k] for k in ("deck_id", "random", "seed", "done", "grouped", "current", "look")})

    def done(kind: str, card_id: int):
        """Remember a rating or skip, for "undo"."""
        session["done"] = [*session["done"], [kind, card_id]][-100:]
        save_session()

    def by_ear(data) -> str:
        """Why this card has to be looked at, or "" if the voice review asks it. Never asks a model."""
        spoken = rules.speak(data, rewriter.enabled)
        if isinstance(spoken, Skip):
            return spoken.reason
        if not settings.live_generation and isinstance(rules.speak(data, False), Skip):
            spoken = speakable_card(data, True)   # in the languages the rewrite was stored under
            items = [(p.lang, p.text) for p in spoken.question + spoken.answer if p.text and not p.media]
            if items and rewriter.rewrite(data.deck, items, ask=False) is None:
                return "formula"   # making audio in reviews is off, and no rewrite is stored
        return ""

    verdicts: dict = {}   # card id -> (has to be looked at, when that was found out)

    def looked_at(card_id: int) -> bool:
        """Remembered for a while: finding the few such cards means reading every due one."""
        known = verdicts.get(card_id)
        if known is None or time.monotonic() - known[1] > 600:
            known = verdicts[card_id] = (by_ear(store.card(card_id)) not in ("", "deck excluded"), time.monotonic())
        return known[0]

    def blocks(data, names: list, answer: bool) -> list:
        """pictures.side with the files turned into ids the browser can fetch."""
        def register_file(name):
            item = ("media", name)
            media_id = hashlib.sha256(repr(item).encode()).hexdigest()[:32]
            audio_index[media_id] = item
            return media_id

        result = pictures.side(data, names, answer)
        for block in result:
            for key in ("file", "over"):
                if key in block:
                    block["id" if key == "file" else key] = register_file(block.pop(key))
        return result

    def media_of(data) -> dict:
        return {"question": blocks(data, data.question_fields, False),
                "answer": blocks(data, data.answer_fields, True)}

    def plain(card_id: int, spoken, shown: dict) -> None:
        """A side with neither text nor picture: what Anki itself renders."""
        question, answer = store.rendered(card_id)
        for side, media, rendered in ((spoken.question, shown["question"], question),
                                        (spoken.answer, shown["answer"], answer)):
            if side or media:
                continue
            if text := clean(rendered):
                side.append(Part(text, settings.card_lang))
            else:
                side.append(Part("—", settings.card_lang))   # a broken note: nothing at all on this side

    def next_card(first: int | None = None) -> dict:
        """The next card to ask. `first`: a card just brought back, shown before the others."""
        card_ids, counts, session["deck_of"] = due()
        if first in card_ids:
            card_ids = [first, *(c for c in card_ids if c != first)]
        skipped = state.skipped()
        reasons = collections.Counter()
        for position, card_id in enumerate(card_ids):
            if card_id in skipped:
                reasons["marked by you"] += 1
                continue
            if session["look"] and not looked_at(card_id):
                continue
            data = store.card(card_id)
            if session["look"]:
                spoken = rules.look(data, settings.card_lang)
                shown = media_of(data)
                if not (spoken.question or shown["question"]) or not (spoken.answer or shown["answer"]):
                    plain(card_id, spoken, shown)
                voice = {"question": spoken.question, "answer": spoken.answer, "example": []}
            else:
                spoken, voice = spoken_for(data)
                if isinstance(spoken, Skip):
                    reasons[spoken.reason] += 1
                    log.debug("Card %d left out: %s", card_id, spoken.reason)
                    continue
                shown = media_of(data)
            coming[:] = [] if session["look"] else card_ids[position + 1:]
            if session["current"] != data.deck:
                session["current"] = data.deck
                save_session()
            if not session["look"]:
                ahead.submit(look_ahead, [c for c in card_ids[position + 1:position + 4] if c not in skipped])

            def said(parts, voiced):
                if not session["look"]:
                    return register(parts, voiced)
                # read on screen: only the collection's own recordings have sound
                return [register([p])[0] if p.media else {"text": p.text, "lang": p.lang, "audio": []} for p in parts]
            return {
                "card": {
                    "id": card_id, "reps": data.reps, "deck": data.deck, "flagged": card_id in state.flagged(),
                    "question": said(spoken.question, voice["question"]),
                    "answer": said(spoken.answer, voice["answer"]),
                    "example": said(spoken.example, voice["example"]),
                    "media": shown,
                    "intervals": store.intervals(card_id),
                    "explanations": explainer.saved(*card_text(data) or ("", "")),
                    # said by the PWA when the deck differs from the previous card's
                    "title": register([title_part(data.deck)])[0]["audio"],
                },
                "counts": counts, "skipped": dict(reasons),
            }
        coming.clear()
        return {"card": None, "counts": counts, "skipped": dict(reasons)}

    def ready(part) -> bool:
        """Whether this part's audio exists, so fetching it makes nothing and costs nothing."""
        if part.media:
            return True
        pieces = segments(part.text, part.lang, speech.available)
        return bool(pieces) and all(speech.cached(text, lang) for text, lang in pieces)

    def card_text(data):
        """Question and answer as plain text, or None for a card that cannot be spoken."""
        spoken = speakable_card(data, True)
        if isinstance(spoken, Skip):
            return None
        return tuple(" ".join(p.text for p in side) for side in (spoken.question, spoken.answer))

    @app.get("/api/look")
    def look(deck_id: int | None = None):
        """How many due cards have to be looked at."""
        if not store.exists:
            return {"cards": 0}
        decks = [deck_id] if deck_id else [d["id"] for d in store.decks() if d["depth"] == 0]
        skipped = state.skipped()
        ids = dict.fromkeys(c for deck in decks for c in store.queue(deck)[0])
        return {"cards": sum(c not in skipped and looked_at(c) for c in ids)}

    @app.post("/api/explain")
    def explain(body: CardBody):
        data = store.card(body.card_id)
        text = card_text(data)
        if text is None:
            raise HTTPException(409, message("no_card"))
        try:
            new = explainer.explain(data.deck, *text)
        except ExplainError as error:
            raise HTTPException(409, message(str(error))) from error
        return register([Part(text=new, lang="explain")])[0]

    def reachable(url: str) -> bool:
        try:
            httpx.get(url, timeout=1.5)
        except httpx.HTTPError:
            return False
        return True

    def options(role: str) -> list:
        """What could be picked for this role right now. No keys, ever."""
        result, up = [], {}
        voices = {v[0]: v[4] for v in LOCAL_SPEECH.get(SPEECH_ROLES.get(role), [])}
        for backend in ROLES[role]:
            if backend == "off" or role == "live":
                result.append({"backend": backend, "label": backend, "available": True})
                continue
            if role in SPEECH_ROLES:
                end = settings.endpoint(SPEECH_ROLES[role], backend)
            else:
                trial = dataclasses.replace(settings, choices={role: backend})
                end = trial.llm(role)
            if end is not None and backend != "hosted" and end["base_url"] not in up:
                up[end["base_url"]] = reachable(end["base_url"] + "/models")
            available = end is not None and (backend == "hosted" or up[end["base_url"]])
            model = end["model"] if end else "-"
            result.append({"backend": backend, "label": voices.get(backend, model), "available": available})
        return result

    @app.get("/api/settings")
    def get_settings():
        def current(role):
            choice = settings.choice(role)
            if role in SPEECH_ROLES and choice not in ROLES[role]:
                return ROLES[role][1 if len(ROLES[role]) > 1 else 0]  # saved before there were several voices
            return choice

        result = {role: {"choice": current(role), "options": options(role)} for role in ROLES}
        for role, lang in SPEECH_ROLES.items():
            result[role]["order"] = (settings.order(lang) + ["", "", ""])[:3]
        return result

    @app.post("/api/settings")
    def set_setting(body: ChoiceBody):
        if body.rank and not (body.role in SPEECH_ROLES and body.rank in (1, 2, 3)):
            raise HTTPException(400, "Unknown setting")
        if body.role not in ROLES or (body.backend not in ROLES[body.role] and not (body.rank and not body.backend)):
            raise HTTPException(400, "Unknown setting")
        key, value = body.role, body.backend
        if body.rank:   # any voice may be preferred, one that does not run here too: its audio can be uploaded
            lang = SPEECH_ROLES[body.role]
            order = (settings.order(lang) + ["", "", ""])[:3]
            order[body.rank - 1] = body.backend
            key, value = f"order_{lang}", ",".join(voice for voice in order if voice)
        elif not next(o for o in options(body.role) if o["backend"] == body.backend)["available"]:
            raise HTTPException(409, message("unavailable"))
        state.set_choice(key, value)
        settings.choices[key] = value
        return get_settings()

    def speech_limits():
        status = speech.local_status(fresh=True)
        return {"running": bool(status), "detected": status and status["detected"], "using": status and status["using"],
                "usable_gb": status and status["usable_gb"], "cpus": status and status["cpus"],
                "override": {"workers": int(settings.choices.get("speech_workers") or 0),
                             "models": int(settings.choices.get("speech_models") or 0)}}

    @app.get("/api/speech-limits")
    def get_speech_limits():
        return speech_limits()

    @app.post("/api/speech-limits")
    def set_speech_limits(body: LimitsBody):
        """The owner's say over what detection chose: 0 is automatic. Sent along with every speech request."""
        for key, value in (("speech_workers", body.workers), ("speech_models", body.models)):
            if value:
                state.set_choice(key, str(value))
                settings.choices[key] = str(value)
            else:
                state.clear_choice(key)
                settings.choices.pop(key, None)
        return speech_limits()

    import_lock = threading.Lock()
    MAX_IMPORT = 8_000_000_000

    lacking = {"at": 0.0, "for": None, "result": None}   # the last count: the start screen asks often

    @app.get("/api/missing-audio")
    def missing_audio():
        """Of the next cards, how many have audio that is neither here nor can be made here."""
        unable = [lang for lang in LANGUAGES if not settings.making(lang)]
        if not unable or not store.exists:   # nothing to warn about: do not spend time counting
            return {"cards": 0, "checked": 0}
        key = repr(sorted(settings.choices.items()))
        if lacking["for"] != key or time.monotonic() - lacking["at"] > 300:
            card_ids = store.upcoming(3)[:100]
            # Counting never asks the model. With reviews limited to what is prepared, count as they do.
            stored_only = False if settings.live_generation else None
            cards = sum(any(lang in unable and not speech.cached(text, lang)
                            for text, lang in prepare(card_id, rewrite=stored_only) or ()) for card_id in card_ids)
            lacking.update({"at": time.monotonic(), "for": key, "result": {"cards": cards, "checked": len(card_ids)}})
        return lacking["result"]

    @app.get("/api/transfer/export")
    def transfer_export(since: float = 0):
        """Everything generated (or the last `since` days of it) as one tar, for another installation."""
        return StreamingResponse(stream_export(settings, state, max(since, 0)), media_type="application/x-tar",
                                 headers={"Content-Disposition": 'attachment; filename="gobsmart-audio.tar"'})

    @app.post("/api/transfer/import")
    async def transfer_import(request: Request, use_settings: bool = False):
        """An archive from /api/transfer/export or the command line. Kept on disk while it is read, then removed."""
        if not import_lock.acquire(blocking=False):
            raise HTTPException(409, "Another import is running")
        path = settings.data_dir / "import.tar.part"
        try:
            size = 0
            with path.open("wb") as out:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > MAX_IMPORT:
                        raise HTTPException(413, "That file is too large")
                    await run_in_threadpool(out.write, chunk)
            try:
                with path.open("rb") as source:
                    result = await run_in_threadpool(import_archive, settings, state, source, use_settings)
            except (tarfile.TarError, ValueError, OSError, AttributeError) as error:
                log.warning("Import refused: %s", reason(error))
                raise HTTPException(400, "That is not an audio archive from GobSmart") from error
            settings.choices.update({k: v for k, v in state.choices().items() if wanted(k, v)})
            rules.load()
            lacking["for"] = None
            log.info("Imported audio: %s", result)
            return result
        finally:
            path.unlink(missing_ok=True)
            import_lock.release()

    @app.get("/api/card-languages")
    def card_languages():
        chosen = settings.deck_langs
        return {"default": settings.card_lang, "codes": list(LANGUAGES),
                "decks": [{"name": d["name"], "depth": d["depth"], "lang": chosen.get(d["name"], "")}
                          for d in (store.decks() if store.exists else [])]}

    @app.post("/api/card-languages")
    def set_card_language(body: CardLanguageBody):
        if body.lang and body.lang not in LANGUAGES:
            raise HTTPException(400, "Unknown language")
        key = f"deck_lang:{body.deck}" if body.deck else "card_lang"
        if body.lang:
            state.set_choice(key, body.lang)
            settings.choices[key] = body.lang
        else:
            state.clear_choice(key)
            settings.choices.pop(key, None)
        return card_languages()

    @app.post("/api/sample")
    def sample(body: SampleBody):
        """One fixed sentence with one backend, to compare by ear. Cached like any speech."""
        if body.lang not in LANGUAGES or body.backend not in ROLES[f"speech_{body.lang}"]:
            raise HTTPException(400, "Unknown sample")
        try:
            data, media_type = speech.audio(LANGUAGES[body.lang].sample, body.lang, body.backend)
        except SpeechError as error:
            raise HTTPException(502, str(error)) from error
        return Response(data, media_type=media_type)

    @app.post("/api/pregen")
    def start_pregen(body: PregenBody):
        days = settings.pregen_days if body.days is None else body.days
        limit = settings.pregen_max_chars if body.max_chars is None else body.max_chars
        if body.dry_run:
            plan = pregen.run(days, limit, dry_run=True)
            if "rewrite_cards" in plan and not plan["running"]:
                plan = {**plan, "cost": prices.estimate(settings, speech.client, plan)}
            return plan
        if not settings.tts_configured:
            raise HTTPException(409, "Speech is not configured")
        if not pregen.status["running"]:
            pregen.status = {"running": True, "done": 0, "total": 0}  # seen by the first poll
            threading.Thread(target=pregen.run, args=(days, limit), daemon=True).start()
        return pregen.status

    @app.post("/api/pregen/cancel")
    def cancel_pregen():
        pregen.cancelled = True
        return pregen.status

    @app.get("/api/pregen")
    def pregen_status():
        return pregen.status

    @app.get("/api/phrases")
    def phrases():
        return {name: register([Part(text, settings.ui_lang)])[0]["audio"]
                for name, text in PHRASES[settings.ui_lang].items()}

    @app.get("/api/status")
    def status():
        return {"collection": store.exists, "speech": settings.tts_configured or speech.has_audio(), "lang": settings.ui_lang}

    @app.post("/api/language")
    def language(body: LanguageBody):
        if body.lang not in PHRASES:
            raise HTTPException(400, "Unknown language")
        state.set_choice("ui_lang", body.lang)
        settings.ui_lang = body.lang
        return status()

    @app.get("/api/sync")
    def sync_status():
        return store.sync_status()

    @app.post("/api/sync")
    def sync_now():
        status = store.sync_status()
        return store.sync() if status["logged_in"] else status

    @app.post("/api/sync/login")
    def sync_login(body: LoginBody):
        return store.sync_login(body.user, body.password)

    @app.post("/api/sync/logout")
    def sync_logout():
        return store.sync_logout()

    @app.post("/api/sync/download")
    def sync_download():
        return store.full_download()

    @app.get("/api/decks")
    def decks():
        return store.decks()

    @app.get("/api/stats")
    def stats(tz: str = "UTC"):
        history = store.history(tz) if store.exists else {"date": None, "days": {}}
        return {**summarize(history["days"]), "date": history["date"]}

    @app.post("/api/session")
    def start(body: SessionBody):
        if not body.random and body.deck_id is None:
            raise HTTPException(422, "deck_id or random is required")
        if body.deck_id is not None:
            store.queue(body.deck_id, limit=1)  # rejects unknown decks
        if body.sync:
            try_sync()
        if settings.live_generation and decknames.unknown(names := leaf_names()):
            # On its own thread: neither the session nor the look-ahead waits for the model.
            threading.Thread(target=decknames.learn, args=(names,), daemon=True).start()
        session.update(deck_id=body.deck_id, random=body.random, seed=secrets.token_hex(8),
                       grouped=body.random and body.grouped, current="", look=body.look)
        save_session()
        log.info("Session: %s, deck %s", ("random by deck" if body.grouped else "random") if body.random else "in order", body.deck_id or "all")
        return next_card()

    @app.get("/api/session/next")
    def following():
        return next_card()

    def clips(card_id: int, example: bool = False) -> list | None:
        """The audio ids of one card's clips that are already there, or None if it is not asked.
        Never asks the language model."""
        data = store.card(card_id)
        spoken, voice = spoken_for(data, rewrite=False if settings.live_generation else None)
        if isinstance(spoken, Skip):
            return None
        sides = ["question", "answer", *(["example"] if example else [])]
        title = title_part(data.deck)
        pairs = [(title, title), *((shown, said) for side in sides for shown, said in zip(getattr(spoken, side), voice[side]))]
        pairs = [(shown, said) for shown, said in pairs if ready(said)]
        return [i for part in register([shown for shown, _ in pairs], [said for _, said in pairs]) for i in part["audio"]]

    @app.get("/api/session/ahead")
    def ahead_audio():
        """Clips of the next two cards. Asked separately so that rating a card does not wait for them."""
        ids, cards, skipped = [], 0, state.skipped()
        for card_id in list(coming):
            if cards == 2:
                break
            if card_id not in skipped and (found := clips(card_id)) is not None:
                cards += 1
                ids += found
        return {"audio": list(dict.fromkeys(ids))}

    @app.get("/api/offline-audio")
    def offline_audio():
        """Everything a phone can save for the next 7 days: the cards' clips and the spoken messages."""
        ids, cards = [], 0
        for card_id in (store.upcoming(7) if store.exists else [])[:MAX_OFFLINE_CARDS]:
            if (found := clips(card_id, example=True)) is not None:
                cards += 1
                ids += found
        messages = [Part(text, settings.ui_lang) for text in PHRASES[settings.ui_lang].values()]
        for part in register([p for p in messages if ready(p)]):
            ids += part["audio"]
        return {"audio": list(dict.fromkeys(ids)), "cards": cards}

    @app.get("/api/audio/{audio_id}")
    def audio(audio_id: str):
        item = audio_index.get(audio_id)
        if item is None:
            raise HTTPException(404, "Unknown audio. Reload the card.")
        if item[0] == "media":
            folder = settings.collection_path.with_suffix(".media").resolve()
            path = (folder / item[1]).resolve()
            if path.parent != folder or not path.is_file():
                raise HTTPException(404, "Sound file is missing from the collection")
            content = path.read_bytes()
            if path.suffix.lower() == ".svg":
                content = pictures.scalable(content)
            return Response(content, media_type=mimetypes.guess_type(path.name)[0] or "audio/mpeg",
                            headers={"X-Content-Type-Options": "nosniff"})
        speech.mark_live()
        try:
            content, media_type = speech.joined(item[1]) if item[0] == "joined" else speech.audio(*item[1:])
        except SpeechError as error:
            # Not 502: the browser takes that for a restarting server and keeps trying, in silence.
            raise HTTPException(424, str(error)) from error
        return Response(content, media_type=media_type)

    @app.post("/api/answer")
    def answer(body: AnswerBody):
        with store._lock:  # check and record must not interleave with a retry
            if not state.answered(body.request_id):
                if not session["deck_of"]:  # just restarted
                    session["deck_of"] = due()[2]
                deck_id = session["deck_of"].get(body.card_id)
                if deck_id is None:
                    raise Stale("This card was already rated or is no longer due.")
                store.answer(deck_id, body.card_id, body.reps, body.rating, body.think_ms)
                state.record(body.request_id, body.card_id)
                done("rate", body.card_id)
                log.info("Card %d rated %d", body.card_id, body.rating)
        return next_card()

    @app.post("/api/undo")
    def undo():
        """Take back the newest rating or skip; asked again, the one before it."""
        with store._lock:
            while session["done"]:
                kind, card_id = session["done"].pop()
                if kind == "skip":
                    if card_id not in state.skipped():  # taken back from the list already
                        continue
                    state.unskip(card_id)
                else:
                    card_id = store.undo()
                    if card_id is None:  # nothing left that can be taken back
                        session["done"] = []
                        break
                save_session()
                log.info("Undone: %s of card %d", kind, card_id)
                return {"undone": True, "rated": kind == "rate", **next_card(first=card_id)}
            save_session()
            return {"undone": False, "rated": False, **next_card()}

    def label_of(card_id: int) -> str:
        """The question's first words, for the lists of skipped and flagged cards."""
        data = store.card(card_id)
        return (clean(" ".join(data.fields.get(n, "") for n in data.question_fields)) or data.deck)[:80]

    def flagged_cards():
        return [{"card_id": c, "label": label} for c, label in state.flagged().items()]

    @app.post("/api/flag")
    def flag(body: CardBody):
        on = state.toggle_flag(body.card_id, label_of(body.card_id))
        log.info("Card %d %s", body.card_id, "flagged" if on else "unflagged")
        return {"flagged": on}

    @app.get("/api/flagged")
    def flagged():
        return flagged_cards()

    @app.post("/api/unflag")
    def unflag(body: CardBody):
        state.unflag(body.card_id)
        return flagged_cards()

    @app.post("/api/skip")
    def skip(body: SkipBody):
        log.info("Card %d skipped for today", body.card_id)
        state.skip(body.card_id, label_of(body.card_id), store.day_ends(body.tz))
        done("skip", body.card_id)
        return next_card()

    @app.get("/api/skipped")
    def skipped():
        return [{"card_id": c, "label": label} for c, label in state.skipped().items()]

    @app.post("/api/unskip")
    def unskip(body: CardBody):
        state.unskip(body.card_id)
        return skipped()

    return app
