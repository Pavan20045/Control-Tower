import logging
from collections.abc import Iterator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.resilience import CircuitBreaker, TokenBucketLimiter
from app.core.clock import now_utc
from app.core.config import settings
from app.core.errors import ServiceUnavailableError
from app.core.logging import JsonFormatter, logger
from app.models.ai import AiInteraction
from app.models.supply import Receipt
from app.services import ai_proposals, ai_summary

PLANNER = {"Authorization": "Bearer planner-token"}


@pytest.fixture()
def activity_records(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[logging.LogRecord]]:
    monkeypatch.setattr(logger, "level", logging.INFO)
    monkeypatch.setattr(logger, "disabled", False)

    class Collector(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            if record.msg == "ai_credential_outcome":
                records.append(record)

    records: list[logging.LogRecord] = []
    collector = Collector()
    logger.addHandler(collector)
    try:
        yield records
    finally:
        logger.removeHandler(collector)


def _create(client: TestClient, path: str, value: dict[str, object], key: str) -> int:
    response = client.post(path, json=value, headers={**PLANNER, "Idempotency-Key": key})
    assert response.status_code == 201
    return int(response.json()["id"])


@pytest.fixture()
def shortage_order(client: TestClient) -> tuple[int, int]:
    sku = _create(client, "/api/v1/skus", {"sku_code": "CREDS-SKU", "name": "Test SKU"}, "sku")
    loc = _create(client, "/api/v1/locations", {"code": "CREDS", "name": "Test DC"}, "loc")
    receipt = _create(
        client,
        "/api/v1/receipts",
        {
            "receipt_code": "CREDS-1",
            "sku_id": sku,
            "location_id": loc,
            "quantity": 1,
            "expected_arrival_time": (now_utc() + timedelta(days=2)).isoformat(),
        },
        "receipt",
    )
    order = _create(
        client,
        "/api/v1/orders",
        {
            "order_number": "CREDS-ORDER",
            "customer_name": "Sample customer",
            "priority": "HIGH",
            "lines": [{"sku_id": sku, "requested_qty": 4}],
        },
        "order",
    )
    resp = client.post(
        f"/api/v1/orders/{order}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "confirm"},
    )
    assert resp.status_code == 200
    return order, receipt


class _DownProvider:
    credential_used = None

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        raise ServiceUnavailableError("sensitive marker must never be reflected")


def test_all_advisories_fall_back_without_exposing_provider_errors(
    client: TestClient,
    db_session: Session,
    shortage_order: tuple[int, int],
    monkeypatch: pytest.MonkeyPatch,
    activity_records: list[logging.LogRecord],
) -> None:
    monkeypatch.setattr(ai_summary, "get_ai_provider", _DownProvider)
    monkeypatch.setattr(ai_summary, "ai_breaker", CircuitBreaker())
    monkeypatch.setattr(ai_summary, "ai_limiter", TokenBucketLimiter(30))
    order, _ = shortage_order
    expected = [
        (f"/orders/{order}/exception-summary", "exception_summary"),
        (f"/orders/{order}/customer-message", "customer_message_draft"),
        ("/shortage-insights", "shortage_insights"),
    ]
    for path, feature in expected:
        resp = client.post(f"/api/v1/ai{path}", headers={**PLANNER, "Idempotency-Key": feature})
        assert resp.status_code == 200, resp.text
        assert "sensitive marker" not in resp.text
        log = JsonFormatter().format(activity_records[-1])
        assert f'"ai_feature": "{feature}"' in log
        assert '"credential_source": "fallback"' in log
        assert "sensitive marker" not in log
    audits = db_session.scalars(select(AiInteraction)).all()
    assert len(audits) == len(expected)
    assert all(row.error and "sensitive marker" not in row.error for row in audits)


def test_planner_fallback_previews_without_writing_receipt(
    client: TestClient,
    db_session: Session,
    shortage_order: tuple[int, int],
    monkeypatch: pytest.MonkeyPatch,
    activity_records: list[logging.LogRecord],
) -> None:
    monkeypatch.setattr(ai_proposals, "get_ai_provider", _DownProvider)
    monkeypatch.setattr(ai_proposals, "ai_breaker", CircuitBreaker())
    monkeypatch.setattr(ai_proposals, "ai_limiter", TokenBucketLimiter(30))
    _, receipt = shortage_order
    record = db_session.get(Receipt, receipt)
    assert record is not None
    original_eta = record.expected_arrival_time
    fixture_secret = "sample-redaction-fixture-only"
    monkeypatch.setattr(settings, "ai_api_key", fixture_secret)
    result = client.post(
        "/api/v1/ai/proposals",
        headers={**PLANNER, "Idempotency-Key": "fallback-proposal"},
        json={"note": f"CREDS-1 slips by 2 days. Accidental paste: {fixture_secret}"},
    )
    assert result.status_code == 201, result.text
    assert result.json()["status"] == "PENDING"
    assert vars(activity_records[-1])["credential_source"] == "fallback"
    assert fixture_secret not in result.text
    row = db_session.scalar(select(AiInteraction))
    assert row is not None and fixture_secret not in row.input_text
    db_session.refresh(record)
    assert record.expected_arrival_time == original_eta


@pytest.mark.parametrize("source", ["primary", "secondary"])
def test_customer_draft_records_actual_credential_label(
    source: str,
    client: TestClient,
    shortage_order: tuple[int, int],
    monkeypatch: pytest.MonkeyPatch,
    activity_records: list[logging.LogRecord],
) -> None:
    class Provider:
        credential_used = source

        def complete(self, system_prompt: str, user_prompt: str) -> str:
            return '{"tone":"neutral"}'

    monkeypatch.setattr(ai_summary, "get_ai_provider", Provider)
    monkeypatch.setattr(ai_summary, "ai_breaker", CircuitBreaker())
    monkeypatch.setattr(ai_summary, "ai_limiter", TokenBucketLimiter(30))
    order, _ = shortage_order
    response = client.post(f"/api/v1/ai/orders/{order}/customer-message", headers=PLANNER)
    assert response.status_code == 200
    assert vars(activity_records[-1])["credential_source"] == source
