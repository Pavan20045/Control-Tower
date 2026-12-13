from collections import OrderedDict
from math import ceil
from threading import Lock
from time import monotonic

from app.core.errors import RateLimitError

REVIEWER_ATTEMPTS_PER_MINUTE = 15
_WINDOW_SECONDS = 60
_MAX_TRACKED_PEERS = 2048


class ReviewerAttemptLimiter:
    """Bound password exchanges in the same worker that owns reviewer sessions."""

    def __init__(self) -> None:
        self._windows: OrderedDict[str, tuple[float, int]] = OrderedDict()
        self._lock = Lock()

    def consume(self, peer: str) -> None:
        """Count the attempt before validating any credential or changing a session."""
        with self._lock:
            now = monotonic()
            self._discard_expired(now)
            window = self._windows.get(peer)
            if window is None:
                if len(self._windows) >= _MAX_TRACKED_PEERS:
                    self._reject(next(iter(self._windows.values()))[0], now)
                self._windows[peer] = (now + _WINDOW_SECONDS, 1)
                return

            expires, attempts = window
            if attempts >= REVIEWER_ATTEMPTS_PER_MINUTE:
                self._reject(expires, now)
            self._windows[peer] = (expires, attempts + 1)

    def _discard_expired(self, now: float) -> None:
        while self._windows and next(iter(self._windows.values()))[0] <= now:
            self._windows.popitem(last=False)

    @staticmethod
    def _reject(expires: float, now: float) -> None:
        raise RateLimitError("Too many sign-in attempts", retry_after=max(1, ceil(expires - now)))
