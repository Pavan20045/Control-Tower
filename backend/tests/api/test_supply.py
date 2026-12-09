from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.supply import InventoryTransaction, ReceiptEvent

PLANNER_HEADERS = {"Authorization": "Bearer planner-token"}


def _seed_sku_and_loc(client: TestClient) -> tuple[int, int]:
    sku = client.post(
        "/api/v1/skus",
        json={"sku_code": "SKU-SUP-1", "name": "Supply Widget"},
        headers={**PLANNER_HEADERS, "Idempotency-Key": "sup-sku-1"},
    ).json()
    loc = client.post(
        "/api/v1/locations",
        json={"code": "WH-1", "name": "Warehouse 1"},
        headers={**PLANNER_HEADERS, "Idempotency-Key": "sup-loc-1"},
    ).json()
    return int(sku["id"]), int(loc["id"])


def test_inventory_adjust_ledger_and_negative_guard(
    client: TestClient, db_session: Session
) -> None:
    sku_id, loc_id = _seed_sku_and_loc(client)

    # Negative initial adjustment -> 422
    neg = client.post(
        "/api/v1/inventory/adjust",
        json={
            "sku_id": sku_id,
            "location_id": loc_id,
            "delta_qty": -5,
            "reason": "Bad count",
            "version": 0,
        },
        headers={**PLANNER_HEADERS, "Idempotency-Key": "adj-neg-1"},
    )
    assert neg.status_code == 422

    # Positive adjustment -> 200
    adj1 = client.post(
        "/api/v1/inventory/adjust",
        json={
            "sku_id": sku_id,
            "location_id": loc_id,
            "delta_qty": 20,
            "reason": "Initial count",
            "version": 0,
        },
        headers={**PLANNER_HEADERS, "Idempotency-Key": "adj-1"},
    )
    assert adj1.status_code == 200
    assert adj1.json()["on_hand_qty"] == 20
    assert adj1.json()["version"] == 1

    # Stale version -> 409
    stale = client.post(
        "/api/v1/inventory/adjust",
        json={
            "sku_id": sku_id,
            "location_id": loc_id,
            "delta_qty": 5,
            "reason": "Stale",
            "version": 0,
        },
        headers={**PLANNER_HEADERS, "Idempotency-Key": "adj-stale"},
    )
    assert stale.status_code == 409

    # Ledger entry recorded
    txs = list(db_session.scalars(select(InventoryTransaction)))
    assert len(txs) == 1
    assert txs[0].delta_qty == 20
    assert txs[0].balance_after == 20


def test_receipt_lifecycle_and_idempotent_receive(client: TestClient, db_session: Session) -> None:
    sku_id, loc_id = _seed_sku_and_loc(client)

    # Create receipt
    rec = client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "R-100",
            "sku_id": sku_id,
            "location_id": loc_id,
            "quantity": 50,
            "expected_arrival_time": "2026-12-15T10:00:00",
        },
        headers={**PLANNER_HEADERS, "Idempotency-Key": "rec-create-1"},
    )
    assert rec.status_code == 201
    rec_data = rec.json()
    assert rec_data["status"] == "PLANNED"

    # Edit receipt ETA & qty
    upd = client.patch(
        f"/api/v1/receipts/{rec_data['id']}",
        json={
            "quantity": 60,
            "expected_arrival_time": "2026-12-16T10:00:00",
            "reason": "Vendor update",
            "version": 1,
        },
        headers=PLANNER_HEADERS,
    )
    assert upd.status_code == 200
    assert upd.json()["quantity"] == 60
    assert upd.json()["version"] == 2

    # Transition PLANNED -> IN_TRANSIT
    transit = client.post(
        f"/api/v1/receipts/{rec_data['id']}/ship-in-transit",
        json={"version": 2},
        headers={**PLANNER_HEADERS, "Idempotency-Key": "rec-transit-1"},
    )
    assert transit.status_code == 200
    assert transit.json()["status"] == "IN_TRANSIT"
    assert transit.json()["version"] == 3

    # Receive receipt
    rcv1 = client.post(
        f"/api/v1/receipts/{rec_data['id']}/receive",
        json={"version": 3, "reason": "Dock 1"},
        headers={**PLANNER_HEADERS, "Idempotency-Key": "rec-rcv-1"},
    )
    assert rcv1.status_code == 200
    assert rcv1.json()["status"] == "RECEIVED"

    # Second receive with DIFFERENT Idempotency-Key and STALE version -> still 200, no double-count
    rcv2 = client.post(
        f"/api/v1/receipts/{rec_data['id']}/receive",
        json={"version": 1, "reason": "Duplicate scan"},
        headers={**PLANNER_HEADERS, "Idempotency-Key": "rec-rcv-2"},
    )
    assert rcv2.status_code == 200
    assert rcv2.json()["status"] == "RECEIVED"

    inv = client.get(f"/api/v1/inventory?sku_id={sku_id}", headers=PLANNER_HEADERS).json()
    assert len(inv) == 1
    assert inv[0]["on_hand_qty"] == 60
    assert len(list(db_session.scalars(select(ReceiptEvent)))) == 1


def test_receipt_cancel_prevents_receive_and_edit(client: TestClient) -> None:
    sku_id, loc_id = _seed_sku_and_loc(client)
    rec = client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "R-200",
            "sku_id": sku_id,
            "location_id": loc_id,
            "quantity": 30,
            "expected_arrival_time": "2026-12-20T10:00:00",
        },
        headers={**PLANNER_HEADERS, "Idempotency-Key": "rec-create-2"},
    ).json()

    canceled = client.post(
        f"/api/v1/receipts/{rec['id']}/cancel",
        json={"version": 1, "reason": "PO canceled"},
        headers={**PLANNER_HEADERS, "Idempotency-Key": "rec-cancel-1"},
    )
    assert canceled.status_code == 200
    assert canceled.json()["status"] == "CANCELED"

    # Cannot receive or edit canceled receipt -> 409
    assert (
        client.post(
            f"/api/v1/receipts/{rec['id']}/receive",
            json={"version": 2},
            headers={**PLANNER_HEADERS, "Idempotency-Key": "rec-rcv-canceled"},
        ).status_code
        == 409
    )
    assert (
        client.patch(
            f"/api/v1/receipts/{rec['id']}",
            json={"quantity": 10, "reason": "Late edit", "version": 2},
            headers=PLANNER_HEADERS,
        ).status_code
        == 409
    )
