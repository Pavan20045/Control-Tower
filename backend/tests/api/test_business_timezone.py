from datetime import date, datetime, timedelta, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import BUSINESS_TIMEZONE, as_utc_naive, business_date, warehouse_days_later
from app.models.supply import Receipt

PLANNER = {"Authorization": "Bearer planner-token"}


def test_business_calendar_boundaries() -> None:
    before = datetime(2026, 12, 12, 18, 29, 59)
    midnight = datetime(2026, 12, 12, 18, 30)
    assert business_date(before) == date(2026, 12, 12)
    assert business_date(midnight) == date(2026, 12, 13)
    assert business_date(midnight, "America/New_York") == date(2026, 12, 12)
    assert as_utc_naive(
        datetime(2026, 12, 13, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    ) == (midnight)
    # One New York calendar day across spring DST is only 23 elapsed hours.
    assert warehouse_days_later(datetime(2026, 3, 7, 17), 1, "America/New_York") == datetime(
        2026, 3, 8, 16
    )


def test_ist_receipt_promise_atp_timeline_and_exception(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    def post(path: str, body: dict[str, Any], key: str) -> Any:
        result = client.post(
            f"/api/v1/{path}", json=body, headers={**PLANNER, "Idempotency-Key": key}
        )
        assert result.status_code < 300, result.text
        return result.json()

    clock = datetime(2026, 12, 12, 18, 29, 59)
    monkeypatch.setattr("app.services.planning.now_utc", lambda: clock)
    monkeypatch.setattr("app.services.timeline.now_utc", lambda: clock)
    monkeypatch.setattr("app.services.exceptions.now_utc", lambda: clock)

    loc = post("locations", {"code": "BOM-BOUNDARY", "name": "IST boundary"}, "ist-loc")
    assert loc["timezone"] == BUSINESS_TIMEZONE
    sku = post("skus", {"sku_code": "IST-SKU", "name": "IST test"}, "ist-sku")
    receipt = post(
        "receipts",
        {
            "receipt_code": "R-IST",
            "sku_id": sku["id"],
            "location_id": loc["id"],
            "quantity": 8,
            "expected_arrival_time": "2026-12-13T00:00:00+05:30",
        },
        "ist-receipt",
    )
    assert receipt["expected_arrival_time"] == "2026-12-12T18:30:00"
    stored = db_session.scalar(select(Receipt).where(Receipt.id == receipt["id"]))
    assert stored is not None
    assert stored.expected_arrival_time == datetime(2026, 12, 12, 18, 30)

    order = post(
        "orders",
        {
            "order_number": "O-IST",
            "customer_name": "Boundary demo",
            "priority": "MED",
            "requested_ship_date": "2026-12-13",
            "lines": [{"sku_id": sku["id"], "requested_qty": 5}],
        },
        "ist-order",
    )
    post(f"orders/{order['id']}/confirm", {"version": 1}, "ist-confirm")
    detail = client.get(f"/api/v1/orders/{order['id']}", headers=PLANNER).json()
    line = detail["lines"][0]
    assert line["plan"]["promised_ship_date"] == "2026-12-13"
    assert line["allocations"][0]["available_date"] == "2026-12-13"
    assert not line["open_exceptions"]
    atp_url = f"/api/v1/atp?sku_id={sku['id']}&location_id={loc['id']}"
    expected = [{"date": "2026-12-13", "cumulative_atp": 3}]
    assert client.get(atp_url, headers=PLANNER).json() == expected

    clock = datetime(2026, 12, 12, 18, 30, 1)
    assert client.get(atp_url, headers=PLANNER).json() == expected
    timeline = client.get(f"/api/v1/skus/{sku['id']}/timeline", headers=PLANNER).json()
    assert next(event for event in timeline if event["kind"] == "RECEIPT")["date"] == "2026-12-13"

    # Same UTC date, different warehouse date: 23:59 IST is earlier than midnight IST.
    exp = post(
        "actions/expedite-receipt",
        {
            "receipt_id": receipt["id"],
            "receipt_version": receipt["version"],
            "new_expected_arrival_time": "2026-12-12T23:59:00+05:30",
            "reason": "Midnight regression test",
        },
        "ist-expedite",
    )
    assert exp
    detail = client.get(f"/api/v1/orders/{order['id']}", headers=PLANNER).json()
    assert "DELAYED_RECEIPT" in {
        exc["exception_type"] for exc in detail["lines"][0]["open_exceptions"]
    }
