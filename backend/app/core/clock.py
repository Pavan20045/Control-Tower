from datetime import date, datetime, timezone


def now_utc() -> datetime:
    """Return current UTC datetime (naive, for MySQL DATETIME storage)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def today_utc() -> date:
    """Return current UTC date."""
    return now_utc().date()
