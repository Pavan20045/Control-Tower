import threading
import time
from collections.abc import Callable

from app.ai.provider_errors import ProviderCooldownError, ProviderHTTPError, ProviderTransientError
from app.ai.provider_retry import backoff_delay
from app.core.errors import RateLimitError, ServiceUnavailableError


class CircuitBreaker:
    """In-process circuit breaker: opens after 5 consecutive failures for 30s."""

    def __init__(self, failure_threshold: int = 5, reset_seconds: float = 30.0) -> None:
        self.failure_threshold = failure_threshold
        self.reset_seconds = reset_seconds
        self._failures = 0
        self._opened_at: float | None = None
        self._trial_in_flight = False
        self._lock = threading.Lock()

    def allow_request(self) -> bool:
        with self._lock:
            if self._opened_at is None:
                return True
            if (
                time.monotonic() - self._opened_at >= self.reset_seconds
                and not self._trial_in_flight
            ):
                self._trial_in_flight = True
                return True
            return False

    def record_success(self) -> None:
        with self._lock:
            self._failures = 0
            self._opened_at = None
            self._trial_in_flight = False

    def release_trial(self) -> None:
        with self._lock:
            self._trial_in_flight = False

    def record_failure(self) -> None:
        with self._lock:
            self._failures += 1
            self._trial_in_flight = False
            if self._failures >= self.failure_threshold:
                self._opened_at = time.monotonic()


class TokenBucketLimiter:
    """In-process per-user token bucket rate limiter."""

    def __init__(self, rate_per_min: int) -> None:
        self.capacity = float(max(1, rate_per_min))
        self.refill_per_sec = self.capacity / 60.0
        self._buckets: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def consume(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            tokens, last = self._buckets.get(key, (self.capacity, now))
            tokens = min(self.capacity, tokens + (now - last) * self.refill_per_sec)
            if tokens < 1.0:
                retry_after = max(1, int((1.0 - tokens) / self.refill_per_sec))
                raise RateLimitError("AI rate limit exceeded", retry_after=retry_after)
            self._buckets[key] = (tokens - 1.0, now)


def call_with_retry(
    fn: Callable[[], str],
    breaker: CircuitBreaker,
    max_retries: int = 3,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> str:
    """Call provider with circuit breaker and exponential backoff + jitter."""
    if not breaker.allow_request():
        raise ServiceUnavailableError("AI service temporarily unavailable (circuit open)")

    for attempt in range(max_retries + 1):
        try:
            result = fn()
            breaker.record_success()
            return result
        except ProviderTransientError:
            if attempt < max_retries:
                sleep_fn(backoff_delay(attempt))
        except ProviderCooldownError:
            breaker.release_trial()
            raise ServiceUnavailableError("AI provider temporarily cooling down") from None
        except ProviderHTTPError as exc:
            breaker.record_failure()
            raise ServiceUnavailableError(f"AI provider error: HTTP {exc.status_code}") from None
        except Exception:
            breaker.record_failure()
            raise ServiceUnavailableError("AI provider error") from None

    breaker.record_failure()
    raise ServiceUnavailableError("AI provider unavailable after retries")
