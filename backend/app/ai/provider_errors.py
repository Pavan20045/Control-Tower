"""Provider error types carry only application-defined messages and status codes."""


class ProviderTransientError(Exception):
    """A retryable provider or transport failure for generic retry callers."""


class ProviderHTTPError(Exception):
    """An HTTP response failure, without provider bodies, URLs or headers."""

    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        super().__init__(f"Provider HTTP {status_code}")


class ProviderUnavailableError(Exception):
    """A provider attempt exhausted its own bounded retry policy."""


class ProviderCooldownError(ProviderUnavailableError):
    """The provider or credential pool should not be contacted yet."""
