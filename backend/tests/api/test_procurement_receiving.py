from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit import AuditLog
from app.models.procurement import PurchaseOrder, PurchaseOrderLine, PurchaseOrderStatus
from app.models.supply import InventoryTransaction, ReceiptEvent
from tests.api.test_procurement import _new_multi_sku_po, _transition, headers_for


def _po(client: TestClient) -> dict[str, Any]:
    rows = client.get("/api/v1/purchase-orders", headers=headers_for("planner")).json()
    assert len(rows) == 1
    return dict(rows[0])


def _linked(client: TestClient, *, per_line: bool = True) -> dict[str, Any]:
    po_id = _new_multi_sku_po(client)
    assert _transition(client, po_id, "approve", 1, "receive-approve").status_code == 200
    if not per_line:
        response = _transition(client, po_id, "confirm", 2, "receive-confirm-default")
        assert response.status_code == 200, response.text
        return dict(response.json())
    eta = datetime.now(timezone.utc) + timedelta(days=8)
    lines = [
        {
            "line_id": line["id"],
            "confirmed_qty": 7 + index,
            "expected_arrival_time": (eta + timedelta(days=index)).isoformat(),
        }
        for index, line in enumerate(_po(client)["lines"])
    ]
    path = f"/api/v1/purchase-orders/{po_id}/confirm"
    bad = client.post(
        path,
        json={"version": 2, "reason": "Confirmed", "lines": lines[:1]},
        headers=headers_for("planner", "receive-incomplete"),
    )
    assert bad.status_code == 422
    response = client.post(
        path,
        json={"version": 2, "reason": "Confirmed", "lines": lines},
        headers=headers_for("planner", "receive-confirm"),
    )
    assert response.status_code == 200, response.text
    purchase = dict(response.json())
    assert sorted((x["ordered_qty"], x["confirmed_qty"]) for x in purchase["lines"]) == [
        (5, 7),
        (5, 8),
    ]
    assert all(line["confirmed_qty"] == line["remaining_qty"] for line in purchase["lines"])
    return purchase


def test_receiving_moves_partial_stock_once_and_reconciles_all_lines(
    client: TestClient, db_session: Session
) -> None:
    purchase = _linked(client)
    first, second = purchase["lines"]
    path = f"/api/v1/receipts/{first['receipt_id']}/receive"
    payload = {"version": 1, "quantity": 3, "reason": "Three units on first truck"}
    forbidden = client.post(path, json=payload, headers=headers_for("support", "receive-403"))
    assert forbidden.status_code == 403
    partial = client.post(path, json=payload, headers=headers_for("planner", "receive-first"))
    assert partial.status_code == 200, partial.text
    same = client.post(path, json=payload, headers=headers_for("planner", "receive-first"))
    assert same.json() == partial.json()
    assert partial.json()["received_qty"] == 3
    assert partial.json()["remaining_qty"] == first["confirmed_qty"] - 3
    assert partial.json()["purchase_order_id"] == purchase["id"]
    in_progress = _po(client)
    assert in_progress["status"] == "PARTIALLY_RECEIVED" and in_progress["version"] == 4
    stale = client.post(path, json=payload, headers=headers_for("planner", "receive-stale"))
    assert stale.status_code == 409
    too_many = client.post(
        path,
        json={"version": 2, "quantity": first["confirmed_qty"]},
        headers=headers_for("planner", "receive-too-many"),
    )
    assert too_many.status_code == 422
    finish = client.post(path, json={"version": 2}, headers=headers_for("planner", "receive-rest"))
    assert finish.status_code == 200, finish.text
    assert finish.json()["received_qty"] == first["confirmed_qty"]
    assert _po(client)["status"] == "PARTIALLY_RECEIVED"
    next_path = f"/api/v1/receipts/{second['receipt_id']}/receive"
    done = client.post(
        next_path, json={"version": 1}, headers=headers_for("planner", "receive-line2")
    )
    assert done.status_code == 200, done.text
    final = _po(client)
    assert final["status"] == "RECEIVED" and final["version"] == 6
    assert all(x["remaining_qty"] == 0 for x in final["lines"])
    assert _transition(client, purchase["id"], "cancel", 6, "cancel-complete").status_code == 409
    duplicate = client.post(
        path, json={"version": 3}, headers=headers_for("planner", "receive-full-again")
    )
    assert duplicate.status_code == 409
    assert sum(db_session.scalars(select(InventoryTransaction.delta_qty))) == 15
    assert len(list(db_session.scalars(select(ReceiptEvent.id)))) == 3
    assert (
        len(list(db_session.scalars(select(AuditLog.id).where(AuditLog.action == "PO_RECEIVE"))))
        == 3
    )


def test_cancel_partial_remainder_keeps_stock_and_records_reason(
    client: TestClient, db_session: Session
) -> None:
    purchase = _linked(client, per_line=False)
    first = purchase["lines"][0]
    path = f"/api/v1/receipts/{first['receipt_id']}"
    result = client.post(
        f"{path}/receive",
        json={"version": 1, "quantity": 2},
        headers=headers_for("planner", "cancel-after-partial"),
    )
    assert result.status_code == 200
    direct = client.post(
        f"{path}/cancel",
        json={"version": 2, "reason": "Short delivery"},
        headers=headers_for("planner", "cancel-direct-refused"),
    )
    assert direct.status_code == 409
    cancel_path = f"/api/v1/purchase-orders/{purchase['id']}/cancel"
    empty = client.post(
        cancel_path,
        json={"version": 4, "reason": "  "},
        headers=headers_for("planner", "cancel-empty"),
    )
    assert empty.status_code == 422
    done = client.post(
        cancel_path,
        json={"version": 4, "reason": "Short delivery"},
        headers=headers_for("planner", "cancel-po-remainder"),
    )
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "CANCELED"
    assert done.json()["cancellation_reason"] == "Short delivery"
    assert sorted((x["received_qty"], x["remaining_qty"]) for x in done.json()["lines"]) == [
        (0, 0),
        (2, 0),
    ]
    row = client.get(path, headers=headers_for("planner")).json()
    assert (row["status"], row["received_qty"], row["remaining_qty"]) == ("CANCELED", 2, 0)
    assert list(db_session.scalars(select(InventoryTransaction.delta_qty))) == [2]
    assert list(db_session.scalars(select(ReceiptEvent.quantity_received))) == [2]


def test_reject_cancel_on_stale_legacy_header_with_terminal_receipts(
    client: TestClient, db_session: Session
) -> None:
    purchase = _linked(client, per_line=False)
    for index, line in enumerate(purchase["lines"]):
        got = client.post(
            f"/api/v1/receipts/{line['receipt_id']}/receive",
            json={"version": 1},
            headers=headers_for("planner", f"legacy-receipt-{index}"),
        )
        assert got.status_code == 200, got.text
    po = db_session.get(PurchaseOrder, purchase["id"])
    assert po is not None
    po.status = PurchaseOrderStatus.SUPPLIER_CONFIRMED
    for line in db_session.scalars(select(PurchaseOrderLine)):
        line.received_qty = 0
    db_session.commit()
    refuse = _transition(client, po.id, "cancel", po.version, "cancel-stale-legacy")
    assert refuse.status_code == 409
    assert "fully received" in refuse.text
    assert sum(db_session.scalars(select(InventoryTransaction.delta_qty))) == 10
