"""Verify credential fallback without sending any network requests."""

from pathlib import Path

import httpx
import pytest

from app.ai.provider import MockAIProvider, OpenAIProvider, get_ai_provider
from app.ai.resilience import CircuitBreaker, call_with_retry
from app.core.config import Settings, settings
from app.core.errors import ServiceUnavailableError


@pytest.fixture
def provider_transport(monkeypatch: pytest.MonkeyPatch) -> tuple[list[int | str], list[str]]:
    responses: list[int | str] = []
    credentials: list[str] = []
    client = httpx.Client

    def handle(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://provider.example/v1/chat/completions"
        credentials.append(request.headers["Authorization"])
        response = responses.pop(0)
        if isinstance(response, str):
            raise httpx.ReadTimeout(response, request=request)
        if response == 200:
            return httpx.Response(200, json={"choices": [{"message": {"content": "success"}}]})
        return httpx.Response(response, text="would echo credential in body")

    monkeypatch.setattr(
        httpx, "Client", lambda **kwargs: client(transport=httpx.MockTransport(handle), **kwargs)
    )
    return responses, credentials


def _provider(secondary: str | None = "fixture-backup") -> OpenAIProvider:
    return OpenAIProvider(
        "fixture-primary", "fixture-model", "https://provider.example/v1", 1, secondary
    )


def test_primary_success_does_not_use_secondary(
    provider_transport: tuple[list[int | str], list[str]],
) -> None:
    responses, credentials = provider_transport
    responses.append(200)
    provider = _provider()
    assert provider.complete("system", "user") == "success"
    assert not provider.used_secondary
    assert credentials == ["Bearer fixture-primary"]


@pytest.mark.parametrize("failure", [401, 403, 429, 503, "transport may print key"])
def test_primary_failure_uses_secondary(
    provider_transport: tuple[list[int | str], list[str]], failure: int | str
) -> None:
    responses, credentials = provider_transport
    responses.extend([failure, 200])
    breaker = CircuitBreaker(failure_threshold=1)
    provider = _provider()
    assert call_with_retry(lambda: provider.complete("system", "user"), breaker) == "success"
    assert provider.used_secondary
    assert credentials == ["Bearer fixture-primary", "Bearer fixture-backup"]
    assert breaker.allow_request()


@pytest.mark.parametrize("secondary_status", [401, 503])
def test_dual_failure_uses_existing_retry_and_circuit(
    provider_transport: tuple[list[int | str], list[str]], secondary_status: int
) -> None:
    responses, credentials = provider_transport
    responses.extend([429, secondary_status] * 2)
    breaker = CircuitBreaker(failure_threshold=1)
    provider = _provider()
    with pytest.raises(ServiceUnavailableError, match="after retries") as error:
        call_with_retry(
            lambda: provider.complete("system", "user"),
            breaker,
            max_retries=1,
            sleep_fn=lambda _: None,
        )
    assert "credential" not in str(error.value)
    assert "fixture-" not in str(error.value)
    assert credentials == ["Bearer fixture-primary", "Bearer fixture-backup"] * 2
    assert not breaker.allow_request()


@pytest.mark.parametrize(
    "status,secondary", [(400, "fixture-backup"), (401, None), (401, "fixture-primary")]
)
def test_client_error_or_no_distinct_secondary_does_not_fail_over(
    provider_transport: tuple[list[int | str], list[str]], status: int, secondary: str | None
) -> None:
    responses, credentials = provider_transport
    responses.append(status)
    with pytest.raises(ServiceUnavailableError, match=f"Provider HTTP {status}"):
        call_with_retry(lambda: _provider(secondary).complete("system", "user"), CircuitBreaker())
    assert credentials == ["Bearer fixture-primary"]


def test_secondary_env_config_is_masked_and_mock_provider_ignores_it(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("AI_SECONDARY_API_KEY", "fake-secondary-from-environment")
    configured = Settings()
    assert configured.ai_secondary_api_key is not None
    assert "fake-secondary-from-environment" not in repr(configured)
    monkeypatch.setattr(settings, "ai_secondary_api_key", configured.ai_secondary_api_key)
    monkeypatch.setattr(settings, "ai_provider", "mock")
    assert isinstance(get_ai_provider(), MockAIProvider)
    monkeypatch.setattr(settings, "ai_provider", "openai")
    assert isinstance(get_ai_provider(), OpenAIProvider)
