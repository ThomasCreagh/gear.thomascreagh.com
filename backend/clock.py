"""Current time in UTC, as the naive datetimes the database already stores.

Replaces datetime.utcnow(), which Python 3.12 deprecates.
"""

from datetime import datetime, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)
