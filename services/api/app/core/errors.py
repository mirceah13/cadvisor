"""
Telling someone when something breaks.

An unhandled error in a request or in a background task is logged in full
(the log is JSON in production, so a log service can alert on it) and, when
ERROR_WEBHOOK_URL is set, announced to a chat webhook.

The announcement says what kind of error it was and where in the code, never
the error's own text: that can hold a file name, an address, a fragment of a
drawing. The full text stays in the log, next to the reference.
"""
import logging
import re
import threading
import time
import traceback
from typing import Dict, Optional

import httpx

from app.core.config import settings

logger = logging.getLogger("cadvisor.errors")

# The same error is announced once in this many seconds, however often it happens
QUIET_SECONDS = 600
_last_announced: Dict[str, float] = {}
_lock = threading.Lock()


_ID = re.compile(r"(?<=/)(?:[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}|\d+|[A-Za-z0-9_-]{24,})(?=/|$)")


def without_ids(path: str) -> str:
    """A request path with ids, numbers and tokens replaced by {id}: /files/{id}/retry."""
    return _ID.sub("{id}", path)


def where_in_our_code(exc: BaseException) -> str:
    """`module.py:123 in function`, for the deepest frame that is the product's own code."""
    place = "unknown"
    for frame in traceback.extract_tb(exc.__traceback__):
        if "/app/" in frame.filename and "site-packages" not in frame.filename:
            place = f"{frame.filename.split('/app/', 1)[-1]}:{frame.lineno} in {frame.name}"
    return place


def _should_announce(signature: str, now: float) -> bool:
    with _lock:
        last = _last_announced.get(signature)
        if last is not None and now - last < QUIET_SECONDS:
            return False
        _last_announced[signature] = now
        if len(_last_announced) > 500:
            for key in [k for k, at in _last_announced.items() if now - at >= QUIET_SECONDS]:
                del _last_announced[key]
        return True


def _post(url: str, text: str) -> None:
    try:
        httpx.post(url, json={"text": text}, timeout=5.0)
    except Exception as e:
        # Reporting an error must never become another error
        logger.warning(f"Error webhook could not be reached: {type(e).__name__}")


def report(exc: BaseException, during: str, reference: Optional[str] = None) -> dict:
    """
    Record an unhandled error. `during` is the request ("POST /api/v1/...") or
    the task's name; `reference` is the request or task id, which the person
    who saw the failure can quote. Returns what was recorded.
    """
    kind = type(exc).__name__
    place = where_in_our_code(exc)
    record = {"kind": kind, "place": place, "during": during, "reference": reference}
    logger.error(f"Unhandled {kind} during {during} at {place} [{reference}]: {exc}",
                 exc_info=(type(exc), exc, exc.__traceback__), extra={"error_" + k: v for k, v in record.items()})
    url = settings.ERROR_WEBHOOK_URL
    if url and _should_announce(f"{kind}@{place}", time.time()):
        text = f"CADVisor ({settings.ENVIRONMENT}): {kind} during {during}, at {place}. Reference {reference or 'none'}."
        threading.Thread(target=_post, args=(url, text), daemon=True).start()
        record["announced"] = True
    return record
