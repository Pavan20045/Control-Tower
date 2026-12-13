"""Extract only bounded numeric retry hints; never propagate upstream response bodies."""

import math
import random
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx


def backoff_delay(attempt: int) -> float:
    delays = (0.5, 1.0, 2.0)
    return delays[min(attempt, len(delays) - 1)] + random.uniform(0, 0.1)


def _seconds(value: str) -> float | None:
    try:
        seconds = float(value)
    except (ValueError, OverflowError):
        return None
    return seconds if math.isfinite(seconds) and seconds >= 0 else None


def _header_seconds(value: str) -> float | None:
    direct = _seconds(value)
    if direct is not None:
        return direct
    try:
        when = parsedate_to_datetime(value)
        return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return None


def _error_record(response: httpx.Response) -> dict[str, object]:
    try:
        payload = response.json()
    except (ValueError, UnicodeError):
        return {}
    error = payload.get("error") if isinstance(payload, dict) else None
    return error if isinstance(error, dict) else {}


def _retry_info(details: object) -> list[float]:
    if not isinstance(details, list):
        return []
    delays = []
    for item in details:
        if not isinstance(item, dict) or item.get("@type") != (
            "type.googleapis.com/google.rpc.RetryInfo"
        ):
            continue
        value = item.get("retryDelay")
        if isinstance(value, str) and re.fullmatch(r"\d+(?:\.\d{1,9})?s", value):
            seconds = _seconds(value[:-1])
            if seconds is not None:
                delays.append(seconds)
    return delays


def retry_after(response: httpx.Response) -> float | None:
    """Honor the longest valid delay provided by the header or Gemini RetryInfo."""
    header = response.headers.get("Retry-After")
    seconds = _header_seconds(header) if header is not None else None
    error = _error_record(response)
    details = error.get("details")
    delays = _retry_info(details)
    if seconds is not None:
        delays.append(seconds)
    # An invalid explicit header still indicates an upstream backoff request.
    quota = _is_quota_error(error, details)
    return max(delays, default=60.0 if header is not None or quota else None)


_QUOTA_CODES = ("429", "RESOURCE_EXHAUSTED", "insufficient_quota", "rate_limit_exceeded")
_QUOTA_REASONS = ("RATE_LIMIT_EXCEEDED", "QUOTA_EXCEEDED", "RESOURCE_EXHAUSTED")


def _is_quota_error(error: dict[str, object], details: object) -> bool:
    if str(error.get("code")) in _QUOTA_CODES or error.get("status") in _QUOTA_CODES:
        return True
    if not isinstance(details, list):
        return False
    return any(
        isinstance(item, dict)
        and (
            item.get("@type") == "type.googleapis.com/google.rpc.QuotaFailure"
            or item.get("reason") in _QUOTA_REASONS
        )
        for item in details
    )
