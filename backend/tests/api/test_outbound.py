from datetime import date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.main import create_app
from app.models.supply import InventoryBalance

PLANNER = {"Authorization": "Bearer planner-token"}
SUPPORT = {"Authorization": "Bearer support-token"}


def _post(client: TestClient, path: str, payload: dict[str, object], key: str) -> dict[str, Any]:
    response = client.post(
        "/api/v1" + path, json=payload, headers={**PLANNER, "Idempotency-Key": key}
    )
    assert response.status_code in (200, 201), response.text
    return dict(response.json())


def _catalog(client: TestClient, code: str, stock: int) -> tuple[int, int]:
    sku_id = int(
        _post(client, "/skus", {"sku_code": "SKU-" + code, "name": "Product " + code}, code + "-s")[
            "id"
        ]
    )
    warehouse_id = int(
        _post(
            client, "/locations", {"code": "WH-" + code, "name": "Warehouse " + code}, code + "-l"
        )["id"]
    )
    if stock:
        _post(
            client,
            "/inventory/adjust",
            {
                "sku_id": sku_id,
                "location_id": warehouse_id,
                "delta_qty": stock,
                "reason": "isolated outbound fixture",
                "version": 0,
            },
            code + "-stock",
        )
    return sku_id, warehouse_id


def _order(
    client: TestClient, code: str, sku_id: int, requested: int, *, priority: str = "MED"
) -> dict[str, Any]:
    draft = _post(
        client,
        "/orders",
        {
            "order_number": code,
            "customer_name": "Customer " + code,
            "priority": priority,
            "lines": [{"sku_id": sku_id, "requested_qty": requested}],
        },
        code + "-new",
    )
    return _post(
        client, f"/orders/{draft['id']}/confirm", {"version": draft["version"]}, code + "-confirm"
    )


def test_outbound_readiness_counts_only_physical_allocations(client: TestClient) -> None:
    full_sku, _ = _catalog(client, "FULL", 6)
    partial_sku, partial_wh = _catalog(client, "PARTIAL", 4)
    waiting_sku, waiting_wh = _catalog(client, "WAIT", 0)
    _post(
        client,
        "/receipts",
        {
            "receipt_code": "OUTBOUND-ETA",
            "sku_id": waiting_sku,
            "location_id": waiting_wh,
            "quantity": 8,
            "expected_arrival_time": "2099-01-02T06:00:00Z",
        },
        "outbound-eta",
    )
    _order(client, "OUT-FULL", full_sku, 6, priority="HIGH")
    _order(client, "OUT-PARTIAL", partial_sku, 6)
    _order(client, "OUT-WAIT", waiting_sku, 6)
    response = client.get("/api/v1/outbound", headers=SUPPORT)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["summary"] == {
        "ready_full": 1,
        "ready_partial": 1,
        "waiting_for_stock": 1,
        "not_shipped": 3,
        "partially_shipped": 0,
        "shipped": 0,
        "total_ready_qty": 10,
    }
    rows = {row["order_number"]: row for row in data["orders"]}
    assert rows["OUT-WAIT"]["ready_qty"] == 0
    assert rows["OUT-WAIT"]["promised_ship_date"] is not None
    assert rows["OUT-PARTIAL"]["lines"][0]["warehouses"][0]["ready_qty"] == 4
    filtered = client.get(
        "/api/v1/outbound",
        params={"sku_id": partial_sku, "location_id": partial_wh, "q": "Product PARTIAL"},
        headers=SUPPORT,
    ).json()
    assert filtered["total"] == 1
    assert filtered["orders"][0]["order_number"] == "OUT-PARTIAL"
    assert filtered["summary"]["total_ready_qty"] == 4
    page = client.get("/api/v1/outbound?page=2&page_size=1", headers=SUPPORT).json()
    assert len(page["orders"]) == 1
    assert page["total"] == 3
    assert page["summary"]["total_ready_qty"] == 10


def test_outbound_does_not_double_count_stale_physical_stock_across_filters(
    client: TestClient, db_session: Session
) -> None:
    sku_id, warehouse_id = _catalog(client, "SCARCE", 8)
    _order(client, "OUT-LOW", sku_id, 4, priority="LOW")
    _order(client, "OUT-HIGH", sku_id, 4, priority="HIGH")
    balance = db_session.scalar(
        select(InventoryBalance).where(
            InventoryBalance.sku_id == sku_id, InventoryBalance.location_id == warehouse_id
        )
    )
    assert balance is not None
    balance.on_hand_qty = 5
    db_session.commit()
    queue = client.get("/api/v1/outbound", headers=SUPPORT).json()
    assert queue["summary"]["total_ready_qty"] == 5
    low = client.get("/api/v1/outbound?q=OUT-LOW", headers=SUPPORT).json()["orders"][0]
    assert low["ready_qty"] == 1
    assert low["readiness"] == "READY_PARTIAL"


def test_outbound_history_reads_actual_shipments_and_ist_dates(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    sku_id, warehouse_id = _catalog(client, "HISTORY", 4)
    order = _order(client, "OUT-HISTORY", sku_id, 6)
    monkeypatch.setattr(
        "app.services.order_shipping.now_utc", lambda: datetime(2026, 12, 12, 18, 30)
    )
    _post(
        client,
        "/actions/split-shipment",
        {"order_id": order["id"], "order_version": order["version"], "reason": "Ship four now"},
        "outbound-history-split",
    )
    queue = client.get("/api/v1/outbound", headers=SUPPORT).json()["orders"][0]
    assert queue["progress"] == "PARTIALLY_SHIPPED"
    assert queue["readiness"] == "WAITING_FOR_STOCK"
    assert (queue["ready_qty"], queue["shipped_qty"], queue["remaining_qty"]) == (0, 4, 2)
    assert client.get("/api/v1/outbound/shipments").status_code == 401
    params = {
        "order_id": order["id"],
        "location_id": warehouse_id,
        "sku_id": sku_id,
        "date_from": date(2026, 12, 13).isoformat(),
        "date_to": date(2026, 12, 13).isoformat(),
        "progress": "PARTIALLY_SHIPPED",
    }
    response = client.get("/api/v1/outbound/shipments", params=params, headers=SUPPORT)
    assert response.status_code == 200, response.text
    assert response.json()["total"] == 1
    row = response.json()["shipments"][0]
    assert row["qty"] == 4
    assert row["shipment_type"] == "PARTIAL"
    assert row["action_type"] == "ACTION_SPLIT_SHIPMENT"
    assert row["reason"] == "Ship four now"
    assert row["actor"]
    assert row["shipped_at"] == "2026-12-12T18:30:00Z"
    assert (
        client.get("/api/v1/outbound/shipments?date_to=2026-12-12", headers=SUPPORT).json()["total"]
        == 0
    )
    assert (
        client.get(
            "/api/v1/outbound/shipments?date_from=2026-12-13&date_to=2026-12-12", headers=SUPPORT
        ).status_code
        == 422
    )


def test_public_outbound_exposes_only_queue(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "demo_planner_token", SecretStr("p" * 40))
    monkeypatch.setattr(settings, "demo_support_token", SecretStr("s" * 40))
    monkeypatch.setattr(settings, "public_demo_read_only", True)
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as guest:
        assert guest.get("/api/v1/outbound").status_code == 200
        assert guest.get("/api/v1/outbound/shipments").status_code == 401
        assert (
            guest.get(
                "/api/v1/outbound/shipments", headers={"Authorization": "Bearer " + "s" * 40}
            ).status_code
            == 200
        )
