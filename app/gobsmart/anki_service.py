"""Headless Anki: the only process that opens the collection, and the one that syncs it.
Internal network only, and it still wants the app's token."""

import dataclasses
import hmac
import logging
import threading
import time

from fastapi import Body, Depends, FastAPI, HTTPException, Request, Response

from . import logs
from .config import Settings, load_token
from .store import AnkiStore, NotFound, Stale
from .sync import SyncError

log = logging.getLogger("gobsmart.anki")

METHODS = {"decks", "queue", "upcoming", "waiting", "card_decks", "card", "rendered", "sample", "answer", "intervals", "undo",
           "history", "day_ends",
           "sync_status", "sync_login", "sync_logout", "sync", "full_download"}


def create_app(settings: Settings | None = None) -> FastAPI:
    logs.setup()
    settings = settings or Settings.from_env()
    token = load_token(settings)
    store = AnkiStore(settings.collection_path)
    store.endpoint, store.sync_media = settings.sync_endpoint, settings.sync_media

    def authorize(request: Request):
        given = request.headers.get("authorization", "").removeprefix("Bearer ")
        if not hmac.compare_digest(given.encode(), token.encode()):
            raise HTTPException(401)

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, dependencies=[Depends(authorize)])
    app.state.store = store
    for error, status in ((NotFound, 404), (Stale, 409), (SyncError, 502)):
        app.add_exception_handler(error, lambda request, e, status=status: Response(str(e), status))

    @app.post("/rpc/{method}")
    def call(method: str, args: list = Body()):
        if method not in METHODS:
            raise HTTPException(400, "Unknown method")
        try:
            result = getattr(store, method)(*args)
        except (NotFound, Stale, SyncError) as error:
            log.warning("%s: %s: %s", method, type(error).__name__, str(error)[:200])
            raise
        if method.startswith("sync_") or method in ("sync", "full_download"):
            if method != "sync_status":   # polled
                log.info("%s done: state %s", method, result.get("state"))
        if dataclasses.is_dataclass(result):
            return dataclasses.asdict(result)
        return sorted(result) if isinstance(result, set) else result

    def background_sync():
        try:  # once at start: picks up an interrupted media download
            if store.sync_status()["logged_in"]:
                store.sync()
        except SyncError as error:
            log.warning("Sync at start failed: %s", error)
        while True:
            time.sleep(60)
            store.sync_if_idle()

    threading.Thread(target=background_sync, daemon=True).start()
    return app
