from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient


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
