from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.catalog import Sku
from app.models.exceptions import ExceptionType, OrderException, Severity
from app.models.orders import Order, OrderLine, OrderStatus, Priority

COUNTS_PATH = "/api/v1/dashboard/counts"
PLANNER = {"Authorization": "Bearer planner-token"}
FIXTURE_TIME = datetime(2026, 7, 1)


def _seed_more_than_one_page(db: Session) -> None:
    sku = Sku(sku_code="SKU-DASH", name="Dashboard fixture")
    db.add(sku)
    orders = [
        Order(
            order_number=f"COUNT-{i:03}",
            customer_name="Fixture",
            priority=Priority.MED,
            status=OrderStatus.CONFIRMED if i < 107 else OrderStatus.SHIPPED,
        )
        for i in range(127)
    ]
    db.add_all(orders)
    db.flush()
    lines = [OrderLine(order_id=order.id, sku_id=sku.id, requested_qty=1) for order in orders]
    db.add_all(lines)
    db.flush()
    for index, line in enumerate(lines[:107]):
        db.add(
            OrderException(
                order_id=line.order_id,
                order_line_id=line.id,
                sku_id=sku.id,
                exception_type=ExceptionType.BACKORDER
                if index < 90
                else ExceptionType.LATE_PROMISE,
                severity=Severity.HIGH if index < 66 else Severity.LOW,
                risk_score=80 if index < 66 else 15,
                message="Fixture exception",
                first_detected_at=FIXTURE_TIME,
                resolved_at=FIXTURE_TIME if index == 106 else None,
            )
        )
    db.commit()


def test_dashboard_counts_use_every_row(client: TestClient, db_session: Session) -> None:
    _seed_more_than_one_page(db_session)
    orders = client.get("/api/v1/orders?page=1&page_size=100", headers=PLANNER).json()
    assert len(orders["items"]) == 100 and orders["total"] == 127
    exceptions = client.get("/api/v1/exceptions?page=1&page_size=100", headers=PLANNER)
    assert len(exceptions.json()) == 100
    response = client.get(COUNTS_PATH, headers=PLANNER)
    assert response.status_code == 200
    assert response.json() == {
        "total_orders": 127,
        "active_orders": 107,
        "order_status_counts": {
            "DRAFT": 0,
            "CONFIRMED": 107,
            "FULFILLING": 0,
            "PARTIALLY_SHIPPED": 0,
            "SHIPPED": 20,
            "CANCELED": 0,
        },
        "open_exceptions": 106,
        "high_critical_exceptions": 66,
        "exception_type_counts": {
            "LATE_PROMISE": 16,
            "BACKORDER": 90,
            "DELAYED_RECEIPT": 0,
            "CANCELED_RECEIPT": 0,
            "HIGH_PRIORITY_SHORTAGE": 0,
        },
    }


def test_dashboard_counts_match_demo_read_policy(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "public_demo_read_only", False)
    assert client.get(COUNTS_PATH).status_code == 401
    monkeypatch.setattr(settings, "public_demo_read_only", True)
    response = client.get(COUNTS_PATH)
    assert response.status_code == 200
    assert response.json()["total_orders"] == 0
    assert response.json()["open_exceptions"] == 0
