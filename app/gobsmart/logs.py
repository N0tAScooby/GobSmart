"""One format for everything GobSmart logs. LOG_LEVEL=DEBUG shows more.

Card text, what you said, passwords and keys are never logged; cards appear by id."""

import logging
import os

import httpx


def setup():
    log = logging.getLogger("gobsmart")
    if not log.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s"))
        log.addHandler(handler)
    log.setLevel(os.environ.get("LOG_LEVEL", "").strip().upper() or "INFO")


def reason(error: Exception) -> str:
    """Why a call failed, short, with what the provider said about it."""
    cause = error.__cause__ if isinstance(error.__cause__, httpx.HTTPError) else error
    if isinstance(cause, httpx.HTTPStatusError):
        return f"HTTP {cause.response.status_code}: {cause.response.text[:200]!r}"
    return f"{type(cause).__name__}: {str(cause)[:200]}"
