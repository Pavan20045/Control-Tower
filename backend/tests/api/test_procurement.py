from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import cast

from fastapi.testclient import TestClient
from httpx import Response


def headers_for(role: str, idempotency_key: str | None = None) -> dict[str, str]:
    token = "planner-token" if role == "planner" else "support-token"
    h = {"Authorization": f"Bearer {token}"}
    if idempotency_key:
        h["Idempotency-Key"] = idempotency_key
    return h


def _create_sku_and_location(client: TestClient) -> tuple[int, int]:
    sku_resp = client.post(
        "/api/v1/skus",
        json={
            "sku_code": "PROC-SKU-1",
            "name": "Procurement Widget",
            "uom": "each",
            "lead_time_days": 5,
        },
        headers=headers_for("planner", "proc-sku-1"),
    )
    assert sku_resp.status_code == 201
    loc_resp = client.post(
        "/api/v1/locations",
        json={"code": "PROC-DC", "name": "Procurement DC", "timezone": "UTC"},
        headers=headers_for("planner", "proc-loc-1"),
    )
    assert loc_resp.status_code == 201
    return sku_resp.json()["id"], loc_resp.json()["id"]


def test_procurement_supplier_and_po_lifecycle(client: TestClient) -> None:
    sku_id, loc_id = _create_sku_and_location(client)

    # Support cannot create a supplier
    forbidden_sup = client.post(
        "/api/v1/suppliers",
        json={"code": "SUP-FORBID", "name": "Forbidden Supplier"},
        headers=headers_for("support", "sup-forbid-1"),
    )
    assert forbidden_sup.status_code == 403

    # Planner creates supplier with SKU lead time
    sup_resp = client.post(
        "/api/v1/suppliers",
        json={
            "code": "SUP-001",
            "name": "Acme Components",
            "contact_email": "orders@acme.example",
            "skus": [{"sku_id": sku_id, "lead_time_days": 7}],
        },
        headers=headers_for("planner", "sup-create-1"),
    )
    assert sup_resp.status_code == 201
    sup_id = sup_resp.json()["id"]
    assert sup_resp.json()["sku_links"][0]["lead_time_days"] == 7

    # Create PO
    eta = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
    po_resp = client.post(
        "/api/v1/purchase-orders",
        json={
            "po_number": "PO-1001",
            "supplier_id": sup_id,
            "notes": "Initial procurement",
            "lines": [
                {
                    "sku_id": sku_id,
                    "location_id": loc_id,
                    "ordered_qty": 25,
                    "expected_arrival_time": eta,
                }
            ],
        },
        headers=headers_for("planner", "po-create-1"),
    )
    assert po_resp.status_code == 201
    po = po_resp.json()
    po_id = po["id"]
    assert po["status"] == "DRAFT"
    assert po["version"] == 1

    # Approve -> Supplier Confirmed (missing reason rejected with 422)
    r_app = client.post(
        f"/api/v1/purchase-orders/{po_id}/approve",
        json={"version": po["version"], "reason": "Budget approved"},
        headers=headers_for("planner", "po-app-1"),
    )
    assert r_app.status_code == 200
    assert r_app.json()["status"] == "APPROVED"

    r_no_reason = client.post(
        f"/api/v1/purchase-orders/{po_id}/confirm",
        json={"version": r_app.json()["version"], "confirmed_qty": 30},
        headers=headers_for("planner", "po-conf-noreason"),
    )
    assert r_no_reason.status_code == 422

    confirmed_eta = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()
    r_conf = client.post(
        f"/api/v1/purchase-orders/{po_id}/confirm",
        json={
            "version": r_app.json()["version"],
            "reason": "Supplier confirmed 30 units",
            "confirmed_qty": 30,
            "expected_arrival_time": confirmed_eta,
        },
        headers=headers_for("planner", "po-conf-1"),
    )
    assert r_conf.status_code == 200
    conf_po = r_conf.json()
    assert conf_po["status"] == "SUPPLIER_CONFIRMED"
    assert len(conf_po["lines"]) == 1
    assert conf_po["lines"][0]["ordered_qty"] == 30
    receipt_id = conf_po["lines"][0]["receipt_id"]
    assert receipt_id is not None

    # Re-confirming returns 409 and does not duplicate receipt
    r_reconf = client.post(
        f"/api/v1/purchase-orders/{po_id}/confirm",
        json={"version": conf_po["version"]},
        headers=headers_for("planner", "po-reconf-1"),
    )
    assert r_reconf.status_code == 409

    # Cancel PO -> cancels linked receipt
    r_cancel = client.post(
        f"/api/v1/purchase-orders/{po_id}/cancel",
        json={"version": conf_po["version"], "reason": "No longer needed"},
        headers=headers_for("planner", "po-cancel-1"),
    )
    assert r_cancel.status_code == 200
    assert r_cancel.json()["status"] == "CANCELED"

    # Linked receipt is now CANCELED
    rec_resp = client.get(f"/api/v1/receipts/{receipt_id}", headers=headers_for("support"))
    assert rec_resp.status_code == 200
    assert rec_resp.json()["status"] == "CANCELED"


def _new_multi_sku_po(client: TestClient) -> int:
    sku_id, location_id = _create_sku_and_location(client)
    second_sku = client.post(
        "/api/v1/skus",
        json={"sku_code": "PROC-SKU-2", "name": "Second Widget"},
        headers=headers_for("planner", "proc-sku-2"),
    )
    assert second_sku.status_code == 201
    supplier = client.post(
        "/api/v1/suppliers",
        json={"code": "PROC-SUP", "name": "Demo Supplier"},
        headers=headers_for("planner", "proc-supplier"),
    )
    assert supplier.status_code == 201
    eta = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
    po = client.post(
        "/api/v1/purchase-orders",
        json={
            "po_number": "PROC-MULTI",
            "supplier_id": supplier.json()["id"],
            "lines": [
                {
                    "sku_id": item,
                    "location_id": location_id,
                    "ordered_qty": 5,
                    "expected_arrival_time": eta,
                }
                for item in (second_sku.json()["id"], sku_id)
            ],
        },
        headers=headers_for("planner", "proc-po-multi"),
    )
    assert po.status_code == 201
    return int(po.json()["id"])


def _transition(client: TestClient, po_id: int, action: str, version: int, key: str) -> Response:
    response = client.post(
        f"/api/v1/purchase-orders/{po_id}/{action}",
        json={"version": version, "reason": "Synthetic procurement test"},
        headers=headers_for("planner", key),
    )
    return cast(Response, response)


def test_stale_po_transition_preserves_stock_and_linked_receipts(client: TestClient) -> None:
    po_id = _new_multi_sku_po(client)
    headers = headers_for("planner")
    approved = _transition(client, po_id, "approve", 1, "proc-approve")
    assert approved.status_code == 200
    assert approved.json()["version"] == 2
    assert _transition(client, po_id, "confirm", 1, "proc-stale-confirm").status_code == 409
    assert client.get("/api/v1/receipts", headers=headers).json() == []

    confirmed = _transition(client, po_id, "confirm", 2, "proc-confirm")
    assert confirmed.status_code == 200
    assert confirmed.json()["version"] == 3
    receipts = client.get("/api/v1/receipts", headers=headers).json()
    assert len(receipts) == 2
    assert all(r["status"] == "PLANNED" for r in receipts)
    receipt_id = receipts[0]["id"]
    receive = client.post(
        f"/api/v1/receipts/{receipt_id}/receive",
        json={"version": receipts[0]["version"], "reason": "Synthetic inbound delivery"},
        headers=headers_for("planner", "proc-receive"),
    )
    assert receive.status_code == 200
    receipts_after_receive = client.get("/api/v1/receipts", headers=headers).json()
    inventory = client.get("/api/v1/inventory", headers=headers).json()
    assert sum(row["on_hand_qty"] for row in inventory) == 5
    stale = _transition(client, po_id, "cancel", 2, "proc-stale-cancel")
    assert stale.status_code == 409
    assert stale.json()["error"]["details"] == {"current_version": 3}
    assert client.get("/api/v1/receipts", headers=headers).json() == receipts_after_receive
    assert client.get("/api/v1/inventory", headers=headers).json() == inventory

    assert _transition(client, po_id, "cancel", 3, "proc-cancel").status_code == 200
    statuses = [r["status"] for r in client.get("/api/v1/receipts", headers=headers).json()]
    assert sorted(statuses) == ["CANCELED", "RECEIVED"]
    assert client.get("/api/v1/inventory", headers=headers).json() == inventory


def test_stale_supplier_version_leaves_newer_edit_intact(client: TestClient) -> None:
    supplier = client.post(
        "/api/v1/suppliers",
        json={"code": "PROC-SUP-V", "name": "Before Update"},
        headers=headers_for("planner", "proc-versioned-supplier"),
    )
    assert supplier.status_code == 201
    path = f"/api/v1/suppliers/{supplier.json()['id']}"
    headers = headers_for("planner")
    updated = client.patch(path, json={"name": "New name", "version": 1}, headers=headers)
    assert updated.status_code == 200
    stale = client.patch(path, json={"name": "Stale name", "version": 1}, headers=headers)
    assert stale.status_code == 409
    assert stale.json()["error"]["details"] == {"current_version": 2}
    assert client.get("/api/v1/suppliers", headers=headers).json() == [updated.json()]
