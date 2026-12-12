from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app.core.clock import today_business

PLANNER = {"Authorization": "Bearer planner-token"}
SUPPORT = {"Authorization": "Bearer support-token"}


def test_sku_timeline_supply_demand_and_backorders(client: TestClient) -> None:
    sku = client.post(
        "/api/v1/skus",
        json={"sku_code": "TL-SKU", "name": "Timeline SKU"},
        headers={**PLANNER, "Idempotency-Key": "tl-s"},
    ).json()
    loc1 = client.post(
        "/api/v1/locations",
        json={"code": "TL-L1", "name": "Loc 1"},
        headers={**PLANNER, "Idempotency-Key": "tl-l1"},
    ).json()
    client.post(
        "/api/v1/inventory/adjust",
        json={
            "sku_id": sku["id"],
            "location_id": loc1["id"],
            "delta_qty": 5,
            "reason": "init",
            "version": 0,
        },
        headers={**PLANNER, "Idempotency-Key": "tl-oh"},
    )
    eta = today_business() + timedelta(days=3)
    client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "R-TL-1",
            "sku_id": sku["id"],
            "location_id": loc1["id"],
            "quantity": 5,
            "expected_arrival_time": datetime.combine(eta, datetime.min.time()).isoformat(),
        },
        headers={**PLANNER, "Idempotency-Key": "tl-r1"},
    )
    rec_can = client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "R-TL-CAN",
            "sku_id": sku["id"],
            "location_id": loc1["id"],
            "quantity": 10,
            "expected_arrival_time": datetime.combine(eta, datetime.min.time()).isoformat(),
        },
        headers={**PLANNER, "Idempotency-Key": "tl-rcan"},
    ).json()
    client.post(
        f"/api/v1/receipts/{rec_can['id']}/cancel",
        json={"version": 1, "reason": "Canceled"},
        headers={**PLANNER, "Idempotency-Key": "tl-rcan-2"},
    )
    o = client.post(
        "/api/v1/orders",
        json={
            "order_number": "ORD-TL",
            "customer_name": "C",
            "priority": "HIGH",
            "lines": [{"sku_id": sku["id"], "requested_qty": 12}],
        },
        headers={**PLANNER, "Idempotency-Key": "tl-o"},
    ).json()
    client.post(
        f"/api/v1/orders/{o['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "tl-c"},
    )

    tl = client.get(
        f"/api/v1/skus/{sku['id']}/timeline?location_ids={loc1['id']}",
        headers=SUPPORT,
    )
    assert tl.status_code == 200
    events = tl.json()
    kinds = [e["kind"] for e in events]
    assert kinds[0] == "ON_HAND"
    assert "RECEIPT" in kinds
    assert "ALLOCATION" in kinds
    assert kinds[-1] == "BACKORDER"
    assert events[-1]["date"] is None
    assert events[-1]["qty"] == -2
