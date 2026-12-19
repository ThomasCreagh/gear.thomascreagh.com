"""Report unexpected errors: always logged, and emailed to developers.

Python raises exceptions instead of returning errors, so anything a route
doesn't handle reaches the app-wide handler in main.py, which calls
report_error. Scheduled jobs call it too. Repeats of the same error are
emailed at most once an hour so a broken page can't flood the inbox.
"""

import logging
import threading
import time

import models
from database import SessionLocal
from mailer import send_error_report

logger = logging.getLogger("uvicorn.error")

EMAIL_EVERY_SECONDS = 60 * 60
_last_emailed: dict[str, float] = {}
_lock = threading.Lock()


def report_error(summary: str, details: str):
    logger.error("%s\n%s", summary, details)

    now = time.monotonic()
    with _lock:
        last = _last_emailed.get(summary)
        if last is not None and now - last < EMAIL_EVERY_SECONDS:
            return
        _last_emailed[summary] = now

    try:
        db = SessionLocal()
        try:
            emails = [user.email for user in db.query(models.User).filter(models.User.role == "developer")]
        finally:
            db.close()
    except Exception:
        # The database may be what failed; the log above still has the error.
        logger.exception("Could not look up developers to email an error report")
        return
    for email in emails:
        send_error_report(email, summary, details)
