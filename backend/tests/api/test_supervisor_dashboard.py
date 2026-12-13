from collections.abc import Generator
from datetime import date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import Role, User, require_supervisor
from app.core.clock import business_date, now_utc
from app.main import app
from app.models.exceptions import ExceptionType, OrderException, Severity
from app.models.orders import Order

PLANNER = {"Authorization": "Bearer planner-token"}
SUPPORT = {"Authorization": "Bearer support-token"}
DASHBOARD = "/api/v1/supervisor/dashboard"


@pytest.fixture
def supervisor_client(client: TestClient) -> Generator[TestClient, None, None]:
    app.dependency_overrides[require_supervisor] = lambda: User(
        username="test-supervisor", role=Role.SUPERVISOR
    )
    try:
        yield client
    finally:
        del app.dependency_overrides[require_supervisor]


def _post(client: TestClient, path: str, payload: dict[str, object], key: str) -> dict[str, Any]:
    result = client.post(
        "/api/v1" + path, json=payload, headers={**PLANNER, "Idempotency-Key": key}
    )
    assert result.status_code in (200, 201), result.text
    return dict(result.json())


def _sku(client: TestClient, code: str, uom: str) -> int:
    return int(
        _post(client, "/skus", {"sku_code": code, "name": code, "unit_of_measure": uom}, code)["id"]
    )


def _order(client: TestClient, code: str, sku: int, qty: int, priority: str = "MED") -> int:
    draft = _post(
        client,
        "/orders",
        {
            "order_number": code,
            "customer_name": code + " customer",
            "priority": priority,
            "lines": [{"sku_id": sku, "requested_qty": qty}],
        },
        code + "-create",
    )
    return int(
        _post(
            client,
            f"/orders/{draft['id']}/confirm",
            {"version": draft["version"]},
            code + "-confirm",
        )["id"]
    )


def _stock(client: TestClient, sku: int, warehouse: int, qty: int) -> None:
    _post(
        client,
        "/inventory/adjust",
        {
            "sku_id": sku,
            "location_id": warehouse,
            "delta_qty": qty,
            "reason": "isolated dashboard fixture",
            "version": 0,
        },
        f"stock-{sku}-{warehouse}",
    )


def test_dashboard_scope_uom_readiness_and_actual_history(supervisor_client: TestClient) -> None:
    client = supervisor_client
    first = int(_post(client, "/locations", {"code": "BOM", "name": "Mumbai"}, "bom")["id"])
    _post(client, "/locations", {"code": "NEW", "name": "New depot"}, "new-depot")
    ea = _sku(client, "COUNTED", "each")
    box = _sku(client, "BOXED", "box")
    shortage = _sku(client, "SOLD-OUT", "kg")
    _stock(client, ea, first, 4)
    _stock(client, box, first, 9)
    order_id = _order(client, "SUP-READY", ea, 6)
    _order(client, "SUP-UNASSIGNED", shortage, 8, "HIGH")

    initial = client.get(DASHBOARD)
    assert initial.status_code == 200, initial.text
    snapshot = initial.json()
    assert snapshot["kpis"]["total_warehouses"] == 2
    assert snapshot["kpis"]["active_orders"] == 2
    assert snapshot["kpis"]["ready_orders"] == 1
    assert snapshot["warehouse_rows"][1]["stocked_skus"] == 0
    warehouse = snapshot["warehouse_rows"][0]
    assert warehouse["ready_partial"] == 1
    assert warehouse["inventory_by_uom"] == [
        {"uom": "box", "on_hand": 9, "reserved": 0, "unallocated": 9},
        {"uom": "each", "on_hand": 4, "reserved": 4, "unallocated": 0},
    ]
    assert snapshot["unassigned"]["outstanding_by_uom"] == [{"uom": "kg", "qty": 8}]
    assert snapshot["unassigned"]["backordered_by_uom"] == [{"uom": "kg", "qty": 8}]
    assert snapshot["issues"]["items"][0]["recommendation"]
    assert snapshot["issues"]["items"][0]["exception_link"].startswith("/exceptions?exception_id=")

    receipt = _post(
        client,
        "/receipts",
        {
            "receipt_code": "SUP-INBOUND",
            "sku_id": ea,
            "location_id": first,
            "quantity": 4,
            "expected_arrival_time": (now_utc() + timedelta(days=2)).isoformat(),
        },
        "supervisor-receipt",
    )
    supply = client.get(DASHBOARD, params={"location_id": first, "sku_id": ea}).json()
    assert supply["warehouse_rows"][0]["inbound_by_uom"] == [{"uom": "each", "qty": 4}]
    assert supply["warehouse_rows"][0]["ready_partial"] == 1

    _post(
        client,
        f"/receipts/{receipt['id']}/receive",
        {"version": receipt["version"]},
        "supervisor-receive",
    )
    full = client.get(DASHBOARD, params={"location_id": first, "sku_id": ea}).json()
    assert full["warehouse_rows"][0]["ready_full"] == 1
    assert full["warehouse_rows"][0]["inbound_by_uom"] == []
    assert full["warehouse_rows"][0]["inventory_by_uom"] == [
        {"uom": "each", "on_hand": 8, "reserved": 6, "unallocated": 2},
    ]

    _post(
        client,
        "/actions/split-shipment",
        {"order_id": order_id, "order_version": 2, "reason": "isolated dispatch"},
        "supervisor-ship",
    )
    today = business_date(now_utc()).isoformat()
    shipped = client.get(
        DASHBOARD, params={"location_id": first, "sku_id": ea, "date_from": today, "date_to": today}
    ).json()
    assert shipped["kpis"]["completed_shipments"] == 1
    assert shipped["charts"]["history"] == [
        {"date": today, "uom": "each", "shipped_qty": 6, "inventory_in": 8, "inventory_out": 6}
    ]
    assert shipped["warehouse_rows"][0]["inventory_by_uom"] == [
        {"uom": "each", "on_hand": 2, "reserved": 0, "unallocated": 2},
    ]


def test_dashboard_risk_order_and_later_pages_keep_complete_totals(
    supervisor_client: TestClient, db_session: Session
) -> None:
    client = supervisor_client
    sku = _sku(client, "TIE", "each")
    numbers = ["LATE-MED", "EARLY-MED", "TOP-HIGH", "RESOLVED"]
    orders = [
        _order(client, name, sku, 3, "HIGH" if name == "TOP-HIGH" else "MED") for name in numbers
    ]
    for record in db_session.scalars(select(Order).where(Order.id.in_(orders))):
        if record.order_number == "EARLY-MED":
            record.requested_ship_date = date(2099, 1, 1)
        elif record.order_number == "LATE-MED":
            record.requested_ship_date = date(2099, 1, 2)
    detected = datetime(2026, 12, 12, 18, 31)
    for exception in db_session.scalars(select(OrderException)):
        exception.risk_score = 75
        exception.severity = Severity.CRITICAL
        exception.first_detected_at = detected
        if exception.order_id == orders[-1] or exception.exception_type != ExceptionType.BACKORDER:
            exception.resolved_at = detected
    db_session.commit()

    actual = client.get(DASHBOARD, params={"issue_page_size": 1, "min_risk": 75}).json()
    assert actual["kpis"]["critical_exceptions"] == 3
    assert actual["kpis"]["affected_orders"] == 3
    assert actual["issues"]["total"] == 3
    assert actual["issues"]["items"][0]["order_number"] == "TOP-HIGH"
    other = client.get(
        DASHBOARD, params={"issue_page_size": 1, "issue_page": 2, "min_risk": 75}
    ).json()
    assert other["issues"]["items"][0]["order_number"] == "EARLY-MED"
    assert other["kpis"] == actual["kpis"]
    assert client.get(DASHBOARD, params={"min_risk": 76}).json()["issues"]["total"] == 0
    assert client.get(DASHBOARD, params={"date_to": "2026-12-12"}).json()["issues"]["total"] == 0
    assert client.get(DASHBOARD, params={"date_from": "2026-12-13"}).json()["issues"]["total"] == 3


def test_dashboard_route_restricts_roles(client: TestClient) -> None:
    assert client.get(DASHBOARD).status_code == 401
    assert client.get(DASHBOARD, headers=PLANNER).status_code == 403
    assert client.get(DASHBOARD, headers=SUPPORT).status_code == 403
