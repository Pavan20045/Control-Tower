"""OpenAI-compatible HTTP transport with quota-safe credential failover."""

from collections.abc import Sequence
from time import sleep
from typing import Any

import httpx

from app.ai.credential_health import CredentialLabel, Lease, shared_health
from app.ai.provider_errors import (
    ProviderCooldownError,
    ProviderHTTPError,
    ProviderUnavailableError,
)
from app.ai.provider_retry import backoff_delay, retry_after

_MAX_RETRIES = 5
_AUTH_ERRORS = {401, 403}


class _AttemptError(Exception):
    """Internal metadata only, never a provider response body."""

    def __init__(self, status: int | None = None, delay: float | None = None) -> None:
        self.status = status
        self.delay = delay
        super().__init__("Provider request failed")

    @property
    def shared(self) -> bool:
        return self.status == 429 or self.delay is not None

    @property
    def transient(self) -> bool:
        return self.status is None or 500 <= self.status <= 599

    @property
    def auth_failure(self) -> bool:
        return self.status in _AUTH_ERRORS


class OpenAIProvider:
    """A request-local facade with a shared, thread-safe health pool."""

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str,
        timeout: float,
        secondary_api_key: str | None = None,
        max_retries: int = 3,
    ) -> None:
        secondary = secondary_api_key if secondary_api_key != api_key else None
        self._keys: dict[CredentialLabel, str] = {}
        if api_key:
            self._keys["primary"] = api_key
        if secondary:
            self._keys["secondary"] = secondary
        self.credential_used: CredentialLabel | None = None
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._attempts = 2 if len(self._keys) == 2 else 1 + min(_MAX_RETRIES, max(0, max_retries))
        self._health = shared_health(self.base_url, api_key, secondary)

    @property
    def used_secondary(self) -> bool:
        """Compatibility for callers that previously read the secondary marker."""
        return self.credential_used == "secondary"

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        self.credential_used = None
        for key in sorted(self._keys.values(), key=len, reverse=True):
            system_prompt = system_prompt.replace(key, "[redacted]")
            user_prompt = user_prompt.replace(key, "[redacted]")
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0,
        }
        self._validate_endpoint()
        return self._complete(payload)

    def _validate_endpoint(self) -> None:
        try:
            url = httpx.URL(self.base_url)
        except (httpx.InvalidURL, ValueError):
            raise ProviderUnavailableError("AI provider endpoint is invalid") from None
        if (
            url.scheme not in ("http", "https")
            or not url.host
            or url.userinfo
            or url.query
            or url.fragment
            or any(key in self.base_url for key in self._keys.values())
        ):
            raise ProviderUnavailableError("AI provider endpoint is invalid")

    def _complete(self, payload: dict[str, Any]) -> str:
        labels = tuple(self._keys)
        lease = self._health.take(labels)
        if lease is None:
            raise ProviderCooldownError("AI provider credentials unavailable or cooling down")
        for attempt in range(self._attempts):
            try:
                result = self._complete_with_key(self._keys[lease.label], payload)
            except _AttemptError as failure:
                lease = self._next_lease(failure, lease, labels, attempt)
            except (ProviderUnavailableError, ProviderHTTPError):
                self._health.failed(lease)
                raise
            else:
                self._health.succeeded(lease)
                self.credential_used = lease.label
                return result
        raise AssertionError("Provider attempts must terminate")

    def _next_lease(
        self, failure: _AttemptError, lease: Lease, labels: Sequence[CredentialLabel], attempt: int
    ) -> Lease:
        remaining = attempt + 1 < self._attempts
        if failure.shared:
            self._health.failed(lease, shared=True, retry_after=failure.delay)
            raise ProviderCooldownError("AI provider requested a shared cooldown") from None
        if len(labels) == 1 and failure.transient and remaining and not lease.scope_probe:
            sleep(backoff_delay(attempt))
            if self._health.can_continue(lease):
                return lease
        self._health.failed(
            lease, credential_rejected=failure.auth_failure, transient=failure.transient
        )
        if remaining and not lease.scope_probe and (failure.transient or failure.auth_failure):
            if failure.transient:
                sleep(backoff_delay(attempt))
            next_lease = self._health.take(tuple(label for label in labels if label != lease.label))
            if next_lease:
                return next_lease
        if failure.status is not None:
            raise ProviderHTTPError(failure.status) from None
        raise ProviderUnavailableError("AI provider network unavailable") from None

    def _complete_with_key(self, api_key: str, payload: dict[str, Any]) -> str:
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(
                    f"{self.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json=payload,
                )
        except httpx.TransportError:
            raise _AttemptError() from None
        except (httpx.HTTPError, ValueError):
            raise ProviderUnavailableError("AI provider request could not be sent") from None

        if not response.is_success:
            raise _AttemptError(response.status_code, retry_after(response))
        return self._safe_content(response)

    def _safe_content(self, response: httpx.Response) -> str:
        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (ValueError, IndexError, KeyError, TypeError):
            raise ProviderUnavailableError("Invalid AI provider response") from None
        if not isinstance(content, str) or any(key in content for key in self._keys.values()):
            raise ProviderUnavailableError("Invalid AI provider response")
        return content
