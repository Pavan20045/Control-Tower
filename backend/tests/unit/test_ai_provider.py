"""Verify credential fallback, shared quota gates, and safe errors without external I/O."""

import json
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from app.ai import credential_health, openai_provider
from app.ai.credential_health import CredentialHealth
from app.ai.provider import (
    MockAIProvider,
    OpenAIProvider,
    get_ai_provider,
    redact_configured_credentials,
)
from app.ai.resilience import CircuitBreaker, call_with_retry
from app.core.config import Settings, settings
from app.core.errors import ServiceUnavailableError

PRIMARY = "fixture-primary"
SECONDARY = "fixture-backup"
PROVIDER = "https://provider.example/v1"
ProviderReply = int | str | httpx.Response
TransportFixture = tuple[list[ProviderReply], list[str], list[float]]


@pytest.fixture
def provider_transport(monkeypatch: pytest.MonkeyPatch) -> TransportFixture:
    responses: list[ProviderReply] = []
    credentials: list[str] = []
    clock = [1_000.0]
    client = httpx.Client

    def handle(request: httpx.Request) -> httpx.Response:
        assert str(request.url).startswith(f"{PROVIDER}/")
        assert request.url.path.endswith("/chat/completions")
        credentials.append(request.headers["Authorization"])
        payload = json.loads(request.content)
        assert payload["model"] == "fixture-model"
        assert all(PRIMARY not in row["content"] for row in payload["messages"])
        assert all(SECONDARY not in row["content"] for row in payload["messages"])
        response = responses.pop(0)
        if isinstance(response, httpx.Response):
            return response
        if isinstance(response, str):
            raise httpx.ReadTimeout(response, request=request)
        if response == 200:
            return httpx.Response(200, json={"choices": [{"message": {"content": "success"}}]})
        return httpx.Response(response, text="would echo credential in body")

    monkeypatch.setattr(
        httpx, "Client", lambda **kwargs: client(transport=httpx.MockTransport(handle), **kwargs)
    )
    monkeypatch.setattr(credential_health, "monotonic", lambda: clock[0])
    monkeypatch.setattr(openai_provider, "sleep", lambda _: None)
    return responses, credentials, clock


@pytest.fixture
def endpoint() -> str:
    return f"{PROVIDER}/{uuid4().hex}"


def _provider(
    endpoint: str, secondary: str | None = SECONDARY, max_retries: int = 3
) -> OpenAIProvider:
    return OpenAIProvider(PRIMARY, "fixture-model", endpoint, 1, secondary, max_retries)


def _run(provider: OpenAIProvider, breaker: CircuitBreaker | None = None) -> str:
    return call_with_retry(lambda: provider.complete("system", "user"), breaker or CircuitBreaker())


def test_primary_success_does_not_use_secondary(
    provider_transport: TransportFixture, endpoint: str
) -> None:
    responses, credentials, _ = provider_transport
    responses.append(200)
    provider = _provider(endpoint)
    assert provider.complete(f"system {SECONDARY}", f"user {PRIMARY}") == "success"
    assert provider.credential_used == "primary"
    assert not provider.used_secondary
    assert provider.credential_used == "primary"
    assert credentials == [f"Bearer {PRIMARY}"]


@pytest.mark.parametrize("failure", [401, 403, 503, "transport may print key"])
def test_primary_failure_uses_secondary(
    provider_transport: TransportFixture, endpoint: str, failure: int | str
) -> None:
    responses, credentials, _ = provider_transport
    responses.extend([failure, 200])
    breaker = CircuitBreaker(failure_threshold=1)
    provider = _provider(endpoint)
    assert _run(provider, breaker) == "success"
    assert provider.credential_used == "secondary"
    assert provider.used_secondary
    assert credentials == [f"Bearer {PRIMARY}", f"Bearer {SECONDARY}"]
    assert breaker.allow_request()


@pytest.mark.parametrize("secondary_status", [401, 503])
def test_dual_failure_is_bounded_and_opens_existing_circuit(
    provider_transport: TransportFixture, endpoint: str, secondary_status: int
) -> None:
    responses, credentials, _ = provider_transport
    responses.extend([503, secondary_status])
    breaker = CircuitBreaker(failure_threshold=1)
    provider = _provider(endpoint)
    with pytest.raises(ServiceUnavailableError) as error:
        _run(provider, breaker)
    assert "fixture-" not in str(error.value)
    assert provider.credential_used is None
    assert credentials == [f"Bearer {PRIMARY}", f"Bearer {SECONDARY}"]
    assert not breaker.allow_request()


@pytest.mark.parametrize("status,secondary", [(400, SECONDARY), (401, None), (401, PRIMARY)])
def test_client_error_or_no_distinct_secondary_does_not_fail_over(
    provider_transport: TransportFixture, endpoint: str, status: int, secondary: str | None
) -> None:
    responses, credentials, _ = provider_transport
    responses.append(status)
    with pytest.raises(ServiceUnavailableError, match=f"HTTP {status}"):
        _run(_provider(endpoint, secondary))
    assert credentials == [f"Bearer {PRIMARY}"]


def test_one_credential_backs_off_without_multiplying_attempt_budget(
    provider_transport: TransportFixture, endpoint: str
) -> None:
    responses, credentials, _ = provider_transport
    responses.extend([503, 503, 200])
    provider = _provider(endpoint, secondary=None, max_retries=1)
    with pytest.raises(ServiceUnavailableError, match="HTTP 503"):
        _run(provider)
    assert credentials == [f"Bearer {PRIMARY}"] * 2


def test_primary_recovers_across_request_provider_instances(
    provider_transport: TransportFixture, endpoint: str
) -> None:
    responses, credentials, clock = provider_transport
    responses.extend([401, 200, 200, 200])
    first = _provider(endpoint)
    second = _provider(endpoint)
    assert _run(first) == _run(second) == "success"
    assert first.credential_used == second.credential_used == "secondary"
    clock[0] += 61
    third = _provider(endpoint)
    assert _run(third) == "success"
    assert third.credential_used == "primary"
    assert first.credential_used == "secondary"
    assert credentials == [f"Bearer {key}" for key in (PRIMARY, SECONDARY, SECONDARY, PRIMARY)]


@pytest.mark.parametrize(
    ("reply", "wait"),
    [
        (httpx.Response(429), 60),
        (httpx.Response(403, json={"error": {"status": "RESOURCE_EXHAUSTED"}}), 60),
        (httpx.Response(429, headers={"Retry-After": "90"}), 90),
        (
            httpx.Response(
                503,
                headers={"Retry-After": "5"},
                json={
                    "error": {
                        "details": [
                            {
                                "@type": "type.googleapis.com/google.rpc.RetryInfo",
                                "retryDelay": "91.25s",
                            }
                        ]
                    }
                },
            ),
            91.25,
        ),
    ],
)
def test_shared_provider_backoff_blocks_both_keys_and_probes_original(
    provider_transport: TransportFixture, endpoint: str, reply: httpx.Response, wait: float
) -> None:
    responses, credentials, clock = provider_transport
    responses.extend([reply, 200])
    breaker = CircuitBreaker(failure_threshold=1)
    with pytest.raises(ServiceUnavailableError, match="cooling down"):
        _run(_provider(endpoint), breaker)
    clock[0] += wait - 0.01
    with pytest.raises(ServiceUnavailableError, match="cooling down"):
        _run(_provider(endpoint), breaker)
    assert credentials == [f"Bearer {PRIMARY}"]
    clock[0] += 0.02
    assert _run(_provider(endpoint), breaker) == "success"
    assert credentials == [f"Bearer {PRIMARY}"] * 2


def test_secondary_quota_cutoff_does_not_switch_to_recovered_primary(
    provider_transport: TransportFixture, endpoint: str
) -> None:
    responses, credentials, clock = provider_transport
    responses.extend([401, 429, 200, 200])
    with pytest.raises(ServiceUnavailableError):
        _run(_provider(endpoint))
    clock[0] += 61
    assert _run(_provider(endpoint)) == "success"
    assert _run(_provider(endpoint)) == "success"
    assert credentials == [f"Bearer {key}" for key in (PRIMARY, SECONDARY, SECONDARY, PRIMARY)]


def test_expired_key_and_shared_scope_each_create_single_probe(
    provider_transport: TransportFixture,
) -> None:
    _, _, clock = provider_transport
    pool = CredentialHealth()
    first = pool.take(("primary",))
    assert first
    pool.failed(first, credential_rejected=True)
    clock[0] += 61
    primary = pool.take(("primary",))
    assert primary and primary.key_probe
    spare = pool.take(("primary", "secondary"))
    assert spare and spare.label == "secondary"
    pool.failed(primary, shared=True, retry_after=3)
    clock[0] += 2
    assert pool.take(("primary", "secondary")) is None
    clock[0] += 2
    recovered = pool.take(("primary", "secondary"))
    assert recovered and recovered.scope_probe
    assert pool.take(("primary", "secondary")) is None
    pool.succeeded(recovered)
    assert pool.take(("primary", "secondary")) is not None


def test_provider_response_cannot_return_keys_or_retry_malformed_payload(
    provider_transport: TransportFixture, endpoint: str
) -> None:
    responses, credentials, _ = provider_transport
    responses.append(httpx.Response(200, json={"choices": [{"message": {"content": SECONDARY}}]}))
    with pytest.raises(ServiceUnavailableError) as error:
        _run(_provider(endpoint))
    assert SECONDARY not in str(error.value)
    assert error.value.__cause__ is None
    assert credentials == [f"Bearer {PRIMARY}"]


def test_env_config_is_masked_and_mock_provider_ignores_keys(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("AI_API_KEY", PRIMARY)
    monkeypatch.setenv("AI_SECONDARY_API_KEY", SECONDARY)
    configured = Settings()
    assert configured.ai_secondary_api_key is not None
    assert SECONDARY not in repr(configured)
    monkeypatch.setattr(settings, "ai_api_key", configured.ai_api_key)
    monkeypatch.setattr(settings, "ai_secondary_api_key", configured.ai_secondary_api_key)
    assert redact_configured_credentials(f"{PRIMARY}/{SECONDARY}") == "[redacted]/[redacted]"
    monkeypatch.setattr(settings, "ai_provider", "mock")
    assert isinstance(get_ai_provider(), MockAIProvider)
    monkeypatch.setattr(settings, "ai_provider", "openai")
    assert isinstance(get_ai_provider(), OpenAIProvider)
