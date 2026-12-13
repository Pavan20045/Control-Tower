from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

BUSINESS_TIMEZONE = "Asia/Kolkata"


def now_utc() -> datetime:
    """Return current UTC datetime (naive, for timestamp storage)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def today_utc() -> date:
    """Return the UTC calendar date, not the fulfillment date."""
    return now_utc().date()


@lru_cache(maxsize=128)
def warehouse_zone(name: str = BUSINESS_TIMEZONE) -> ZoneInfo:
    """Use the location zone, with a business-zone fallback for legacy bad data."""
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo(BUSINESS_TIMEZONE)


def as_utc_naive(value: datetime) -> datetime:
    """Normalize offset-aware input; legacy offset-less API input is already UTC."""
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def warehouse_time(value: datetime, zone: str = BUSINESS_TIMEZONE) -> datetime:
    instant = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
    return instant.astimezone(warehouse_zone(zone))


def business_date(value: datetime, zone: str = BUSINESS_TIMEZONE) -> date:
    return warehouse_time(value, zone).date()


def today_business() -> date:
    return business_date(now_utc())


def warehouse_days_later(value: datetime, days: int, zone: str = BUSINESS_TIMEZONE) -> datetime:
    """Move an ETA by calendar days without moving its local clock time across DST."""
    return as_utc_naive(warehouse_time(value, zone) + timedelta(days=days))


def business_midnight_utc(day: date, zone: str = BUSINESS_TIMEZONE) -> datetime:
    """Return a local calendar boundary as a naive UTC storage timestamp."""
    return as_utc_naive(datetime.combine(day, time.min, warehouse_zone(zone)))
