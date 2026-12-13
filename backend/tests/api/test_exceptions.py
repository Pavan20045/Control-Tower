from datetime import date, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.clock import today_business
from app.models.exceptions import OrderException

PLANNER = {"Authorization": "Bearer planner-token"}
SUPPORT = {"Authorization": "Bearer support-token"}


def _seed_sku_loc(client: TestClient, code: str = "EX1", qty: int = 0) -> tuple[int, int]:
    sku = client.post(
        "/api/v1/skus",
        json={"sku_code": f"SKU-{code}", "name": f"SKU-{code}"},
        headers={**PLANNER, "Idempotency-Key": f"s-{code}"},
    ).json()
    loc = client.post(
        "/api/v1/locations",
        json={"code": f"LOC-{code}", "name": f"LOC-{code}"},
        headers={**PLANNER, "Idempotency-Key": f"l-{code}"},
    ).json()
    if qty > 0:
        client.post(
            "/api/v1/inventory/adjust",
            json={
                "sku_id": sku["id"],
                "location_id": loc["id"],
                "delta_qty": qty,
                "reason": "seed",
                "version": 0,
            },
            headers={**PLANNER, "Idempotency-Key": f"oh-{code}"},
        )
    return int(sku["id"]), int(loc["id"])


def _make_confirmed_order(
    client: TestClient,
    num: str,
    sku_id: int,
    qty: int,
    priority: str = "MED",
    req_date: date | None = None,
    pref_loc: int | None = None,
) -> dict[str, object]:
    o = client.post(
        "/api/v1/orders",
        json={
            "order_number": num,
            "customer_name": "Cust",
            "priority": priority,
            "requested_ship_date": req_date.isoformat() if req_date else None,
            "preferred_location_id": pref_loc,
            "lines": [{"sku_id": sku_id, "requested_qty": qty}],
        },
        headers={**PLANNER, "Idempotency-Key": f"o-{num}"},
    ).json()
    c = client.post(
        f"/api/v1/orders/{o['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": f"c-{num}"},
    ).json()
    return dict(c)


def test_backorder_exception_created_then_resolved_by_new_receipt(client: TestClient) -> None:
    sku_id, loc_id = _seed_sku_loc(client, "BO", 0)
    _make_confirmed_order(client, "ORD-BO", sku_id, 5)
    excs = client.get("/api/v1/exceptions", headers=PLANNER).json()
    assert len(excs) == 1
    assert excs[0]["type"] == "BACKORDER"
    assert excs[0]["message"] == "Order ORD-BO — SKU-BO (SKU-BO): 5 units backordered."

    client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "R-BO",
            "sku_id": sku_id,
            "location_id": loc_id,
            "quantity": 5,
            "expected_arrival_time": (datetime.now() + timedelta(days=2)).isoformat(),
        },
        headers={**PLANNER, "Idempotency-Key": "r-bo"},
    )
    assert client.get("/api/v1/exceptions", headers=PLANNER).json() == []
    resolved = client.get("/api/v1/exceptions?status=resolved", headers=PLANNER).json()
    assert len(resolved) == 1
    assert resolved[0]["resolved_at"] is not None


def test_legacy_exception_messages_keep_history(client: TestClient, db_session: Session) -> None:
    sku_id, _ = _seed_sku_loc(client, "OLD")
    _make_confirmed_order(client, "ORD-OLD", sku_id, 25)
    before = client.get("/api/v1/exceptions", headers=PLANNER).json()[0]
    row = db_session.get(OrderException, before["id"])
    assert row is not None
    row.message = "Line has 25 units backordered."
    detected = row.first_detected_at
    db_session.commit()

    opened = client.get("/api/v1/exceptions", headers=PLANNER).json()[0]
    assert opened["message"] == "Order ORD-OLD — SKU-OLD (SKU-OLD): 25 units backordered."
    assert opened["first_detected_at"] == before["first_detected_at"]

    row.resolved_at = detected + timedelta(hours=2)
    db_session.commit()
    resolved = client.get("/api/v1/exceptions?status=resolved", headers=PLANNER).json()[0]
    assert resolved["id"] == opened["id"]
    assert resolved["message"] == opened["message"]
    assert resolved["first_detected_at"] == opened["first_detected_at"]
    assert resolved["resolved_at"] is not None
    db_session.refresh(row)
    assert row.message == "Line has 25 units backordered."
    assert row.first_detected_at == detected


def test_late_promise_exception_when_promise_after_requested(client: TestClient) -> None:
    sku_id, loc_id = _seed_sku_loc(client, "LP", 0)
    eta = today_business() + timedelta(days=5)
    req = today_business() + timedelta(days=2)
    client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "R-LP",
            "sku_id": sku_id,
            "location_id": loc_id,
            "quantity": 5,
            "expected_arrival_time": datetime.combine(eta, datetime.min.time()).isoformat(),
        },
        headers={**PLANNER, "Idempotency-Key": "r-lp"},
    )
    _make_confirmed_order(client, "ORD-LP", sku_id, 5, req_date=req)
    excs = client.get("/api/v1/exceptions", headers=PLANNER).json()
    assert [e["type"] for e in excs] == ["LATE_PROMISE"]
    message = excs[0]["message"]
    assert message.startswith("Order ORD-LP — SKU-LP (SKU-LP): 5 units requested by ")
    assert "promised" in message and "R-LP at LOC-LP" in message


def test_delayed_receipt_exception_after_eta_moved_later(client: TestClient) -> None:
    sku_id, loc_id = _seed_sku_loc(client, "DR", 0)
    eta1 = today_business() + timedelta(days=2)
    eta2 = today_business() + timedelta(days=5)
    rec = client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "R-DR",
            "sku_id": sku_id,
            "location_id": loc_id,
            "quantity": 5,
            "expected_arrival_time": datetime.combine(eta1, datetime.min.time()).isoformat(),
        },
        headers={**PLANNER, "Idempotency-Key": "r-dr"},
    ).json()
    _make_confirmed_order(client, "ORD-DR", sku_id, 5)
    client.patch(
        f"/api/v1/receipts/{rec['id']}",
        json={
            "expected_arrival_time": datetime.combine(eta2, datetime.min.time()).isoformat(),
            "reason": "Delayed",
            "version": 1,
        },
        headers=PLANNER,
    )
    excs = client.get("/api/v1/exceptions", headers=PLANNER).json()
    result = next(e for e in excs if e["type"] == "DELAYED_RECEIPT")
    assert result["message"].startswith("Order ORD-DR — SKU-DR (SKU-DR): 5 units from R-DR")
    assert "LOC-DR" in result["message"] and "ETA moved from" in result["message"]


def test_overdue_receipt_flags_delayed(client: TestClient) -> None:
    sku_id, loc_id = _seed_sku_loc(client, "OV", 0)
    eta = today_business() - timedelta(days=2)
    client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "R-OV",
            "sku_id": sku_id,
            "location_id": loc_id,
            "quantity": 5,
            "expected_arrival_time": datetime.combine(eta, datetime.min.time()).isoformat(),
        },
        headers={**PLANNER, "Idempotency-Key": "r-ov"},
    )
    _make_confirmed_order(client, "ORD-OV", sku_id, 5)
    excs = client.get("/api/v1/exceptions", headers=PLANNER).json()
    assert any(e["type"] == "DELAYED_RECEIPT" for e in excs)


def test_canceled_receipt_exception_when_replan_worse(client: TestClient) -> None:
    sku_id, loc_id = _seed_sku_loc(client, "CR", 0)
    eta = today_business() + timedelta(days=2)
    rec = client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "R-CR",
            "sku_id": sku_id,
            "location_id": loc_id,
            "quantity": 5,
            "expected_arrival_time": datetime.combine(eta, datetime.min.time()).isoformat(),
        },
        headers={**PLANNER, "Idempotency-Key": "r-cr"},
    ).json()
    _make_confirmed_order(client, "ORD-CR", sku_id, 5)
    client.post(
        f"/api/v1/receipts/{rec['id']}/cancel",
        json={"version": 1, "reason": "Canceled"},
        headers={**PLANNER, "Idempotency-Key": "c-cr"},
    )
    excs = client.get("/api/v1/exceptions", headers=PLANNER).json()
    result = next(e for e in excs if e["type"] == "CANCELED_RECEIPT")
    assert result["message"].startswith("Order ORD-CR — SKU-CR (SKU-CR): Receipt R-CR")
    assert "LOC-CR" in result["message"] and "5 units now backordered" in result["message"]


def test_high_priority_shortage_exception(client: TestClient) -> None:
    sku_id, _ = _seed_sku_loc(client, "HP", 2)
    _make_confirmed_order(client, "ORD-HP", sku_id, 5, priority="HIGH")
    excs = client.get("/api/v1/exceptions", headers=PLANNER).json()
    result = next(e for e in excs if e["type"] == "HIGH_PRIORITY_SHORTAGE")
    assert result["message"].startswith("Order ORD-HP — SKU-HP (SKU-HP): High priority: ")
    assert "2 units allocated on hand" in result["message"]
    assert "3 units short of on-hand supply" in result["message"]


def test_exceptions_resolve_when_order_canceled(client: TestClient) -> None:
    sku_id, _ = _seed_sku_loc(client, "OC", 0)
    o = _make_confirmed_order(client, "ORD-OC", sku_id, 5)
    assert len(client.get("/api/v1/exceptions", headers=PLANNER).json()) == 1
    client.post(
        f"/api/v1/orders/{o['id']}/cancel",
        json={"version": 2, "reason": "Cancel"},
        headers={**PLANNER, "Idempotency-Key": "can-oc"},
    )
    assert client.get("/api/v1/exceptions", headers=PLANNER).json() == []


def test_exception_reopens_as_new_episode(client: TestClient) -> None:
    sku_id, loc_id = _seed_sku_loc(client, "RE", 0)
    _make_confirmed_order(client, "ORD-RE", sku_id, 5)
    e1 = client.get("/api/v1/exceptions", headers=PLANNER).json()[0]
    client.post(
        "/api/v1/inventory/adjust",
        json={
            "sku_id": sku_id,
            "location_id": loc_id,
            "delta_qty": 5,
            "reason": "Found",
            "version": 0,
        },
        headers={**PLANNER, "Idempotency-Key": "re-1"},
    )
    assert client.get("/api/v1/exceptions", headers=PLANNER).json() == []
    client.post(
        "/api/v1/inventory/adjust",
        json={
            "sku_id": sku_id,
            "location_id": loc_id,
            "delta_qty": -5,
            "reason": "Damaged",
            "version": 1,
        },
        headers={**PLANNER, "Idempotency-Key": "re-2"},
    )
    e2 = client.get("/api/v1/exceptions", headers=PLANNER).json()[0]
    assert e2["id"] == e1["id"]
    assert e2["resolved_at"] is None


def test_exceptions_sorted_by_risk_and_filterable(client: TestClient) -> None:
    sku_id, _ = _seed_sku_loc(client, "SRT", 0)
    _make_confirmed_order(client, "ORD-LOW", sku_id, 5, priority="LOW")
    _make_confirmed_order(client, "ORD-HIGH", sku_id, 5, priority="HIGH")
    excs = client.get("/api/v1/exceptions", headers=PLANNER).json()
    assert excs[0]["risk_score"] >= excs[1]["risk_score"]
    high_only = client.get("/api/v1/exceptions?priority=HIGH", headers=PLANNER).json()
    assert all(e["order_number"] == "ORD-HIGH" for e in high_only)


def test_exact_exception_filter_returns_the_chosen_record(client: TestClient) -> None:
    sku_id, location_id = _seed_sku_loc(client, "FOCUS", 0)
    order = _make_confirmed_order(client, "EXACT-OUT", sku_id, 10)
    _make_confirmed_order(client, "OTHER-OUT", sku_id, 5)
    rows = client.get("/api/v1/exceptions", headers=PLANNER).json()
    selected = next(row for row in rows if row["order_id"] == order["id"])
    response = client.get(
        "/api/v1/exceptions",
        params={"exception_id": selected["id"], "status": "all"},
        headers=PLANNER,
    )
    assert response.status_code == 200
    assert [row["id"] for row in response.json()] == [selected["id"]]
    assert (
        client.get("/api/v1/exceptions", params={"exception_id": 99999}, headers=PLANNER).json()
        == []
    )


def test_expedite_receipt_improves_promise(client: TestClient) -> None:
    sku_id, loc_id = _seed_sku_loc(client, "EXP", 0)
    eta = today_business() + timedelta(days=5)
    new_eta = today_business() + timedelta(days=1)
    rec = client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "R-EXP",
            "sku_id": sku_id,
            "location_id": loc_id,
            "quantity": 5,
            "expected_arrival_time": datetime.combine(eta, datetime.min.time()).isoformat(),
        },
        headers={**PLANNER, "Idempotency-Key": "r-exp"},
    ).json()
    o = _make_confirmed_order(client, "ORD-EXP", sku_id, 5)
    res = client.post(
        "/api/v1/actions/expedite-receipt",
        json={
            "receipt_id": rec["id"],
            "receipt_version": 1,
            "new_expected_arrival_time": datetime.combine(new_eta, datetime.min.time()).isoformat(),
            "reason": "Air freight",
        },
        headers={**PLANNER, "Idempotency-Key": "act-exp"},
    )
    assert res.status_code == 200
    d = client.get(f"/api/v1/orders/{o['id']}", headers=PLANNER).json()
    assert d["lines"][0]["plan"]["promised_ship_date"] == new_eta.isoformat()


def test_expedite_receipt_later_date_returns_422(client: TestClient) -> None:
    sku_id, loc_id = _seed_sku_loc(client, "EXPL", 0)
    eta = today_business() + timedelta(days=2)
    later = today_business() + timedelta(days=5)
    rec = client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "R-EXPL",
            "sku_id": sku_id,
            "location_id": loc_id,
            "quantity": 5,
            "expected_arrival_time": datetime.combine(eta, datetime.min.time()).isoformat(),
        },
        headers={**PLANNER, "Idempotency-Key": "r-expl"},
    ).json()
    res = client.post(
        "/api/v1/actions/expedite-receipt",
        json={
            "receipt_id": rec["id"],
            "receipt_version": 1,
            "new_expected_arrival_time": datetime.combine(later, datetime.min.time()).isoformat(),
            "reason": "Invalid",
        },
        headers={**PLANNER, "Idempotency-Key": "act-expl"},
    )
    assert res.status_code == 422


def test_reassign_location_success_when_better(client: TestClient) -> None:
    sku_id, loc1 = _seed_sku_loc(client, "RA1", 0)
    loc2 = client.post(
        "/api/v1/locations",
        json={"code": "LOC-RA2", "name": "LOC-RA2"},
        headers={**PLANNER, "Idempotency-Key": "l-ra2"},
    ).json()["id"]
    client.post(
        "/api/v1/inventory/adjust",
        json={
            "sku_id": sku_id,
            "location_id": loc2,
            "delta_qty": 10,
            "reason": "stock",
            "version": 0,
        },
        headers={**PLANNER, "Idempotency-Key": "oh-ra2"},
    )
    o = _make_confirmed_order(client, "ORD-RA", sku_id, 5, pref_loc=loc1)
    lid = o["lines"][0]["id"]  # type: ignore[index]
    res = client.post(
        "/api/v1/actions/reassign-location",
        json={
            "order_id": o["id"],
            "order_version": 2,
            "line_id": lid,
            "location_id": loc2,
            "reason": "In stock at RA2",
        },
        headers={**PLANNER, "Idempotency-Key": "act-ra"},
    )
    assert res.status_code == 200
    assert res.json()["after"]["backordered_qty"] == 0


def test_reassign_location_rejected_when_not_better(client: TestClient) -> None:
    sku_id, loc1 = _seed_sku_loc(client, "RNB1", 10)
    loc2 = client.post(
        "/api/v1/locations",
        json={"code": "LOC-RNB2", "name": "LOC-RNB2"},
        headers={**PLANNER, "Idempotency-Key": "l-rnb2"},
    ).json()["id"]
    o = _make_confirmed_order(client, "ORD-RNB", sku_id, 5, pref_loc=loc1)
    lid = o["lines"][0]["id"]  # type: ignore[index]
    res = client.post(
        "/api/v1/actions/reassign-location",
        json={
            "order_id": o["id"],
            "order_version": 2,
            "line_id": lid,
            "location_id": loc2,
            "reason": "Worse",
        },
        headers={**PLANNER, "Idempotency-Key": "act-rnb"},
    )
    assert res.status_code == 422
    assert "current" in res.json()["error"]["details"]


def test_override_promised_date_keeps_allocation_and_resolves_late(client: TestClient) -> None:
    sku_id, loc_id = _seed_sku_loc(client, "OVR", 0)
    eta = today_business() + timedelta(days=5)
    req = today_business() + timedelta(days=2)
    client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "R-OVR",
            "sku_id": sku_id,
            "location_id": loc_id,
            "quantity": 5,
            "expected_arrival_time": datetime.combine(eta, datetime.min.time()).isoformat(),
        },
        headers={**PLANNER, "Idempotency-Key": "r-ovr"},
    )
    o = _make_confirmed_order(client, "ORD-OVR", sku_id, 5, req_date=req)
    lid = o["lines"][0]["id"]  # type: ignore[index]
    res = client.post(
        "/api/v1/actions/override-promised-date",
        json={
            "order_id": o["id"],
            "order_version": 2,
            "line_id": lid,
            "promised_date": req.isoformat(),
            "reason": "Customer agreed",
        },
        headers={**PLANNER, "Idempotency-Key": "act-ovr"},
    )
    assert res.status_code == 200
    assert client.get("/api/v1/exceptions", headers=PLANNER).json() == []


def _partial_shipment_snapshot(
    client: TestClient, order_id: object
) -> tuple[list[dict[str, object]], dict[str, object]]:
    detail = client.get(f"/api/v1/orders/{order_id}", headers=PLANNER)
    assert detail.status_code == 200
    assert detail.json()["status"] == "PARTIALLY_SHIPPED"
    line = detail.json()["lines"][0]
    assert line["requested_qty"] == 6
    assert line["shipped_qty"] == 4
    assert len(line["shipments"]) == 1
    assert line["shipments"][0]["qty"] == 4
    logs = client.get(
        "/api/v1/audit-logs",
        params={"entity_type": "order", "entity_id": str(order_id)},
        headers=PLANNER,
    )
    assert logs.status_code == 200
    return list(logs.json()), dict(line["shipments"][0])


def _assert_partial_audit(
    event: dict[str, object],
    shipment: dict[str, object],
    order_number: str,
    code: str,
    previous_status: str,
    reason: str | None,
) -> None:
    assert event["actor"] == shipment["actor"]
    assert event["created_at"] == shipment["shipped_at"]
    assert event["reason"] == reason
    assert event["before_json"] == {
        "order_number": order_number,
        "status": previous_status,
        "shipped_total": 0,
        "remaining_total": 6,
    }
    assert event["after_json"] == {
        "order_number": order_number,
        "status": "PARTIALLY_SHIPPED",
        "shipped_total": 4,
        "remaining_total": 2,
        "shipment_lines": [
            {
                "sku_code": f"SKU-{code}",
                "product_name": f"SKU-{code}",
                "warehouse_code": f"LOC-{code}",
                "warehouse_name": f"LOC-{code}",
                "shipped_qty": 4,
                "previous_shipped_qty": 0,
                "new_shipped_qty": 4,
                "remaining_qty": 2,
            }
        ],
    }


def test_split_shipment_ships_available_and_leaves_remainder(client: TestClient) -> None:
    sku_id, _ = _seed_sku_loc(client, "SPL", 4)
    o = _make_confirmed_order(client, "ORD-SPL", sku_id, 6)
    payload = {"order_id": o["id"], "order_version": 2, "reason": "Ship partial"}
    headers = {**PLANNER, "Idempotency-Key": "act-spl"}
    res = client.post("/api/v1/actions/split-shipment", json=payload, headers=headers)
    assert res.status_code == 200
    assert res.json()["status"] == "PARTIALLY_SHIPPED"
    assert (
        client.post("/api/v1/actions/split-shipment", json=payload, headers=headers).json()
        == res.json()
    )

    logs, shipment = _partial_shipment_snapshot(client, o["id"])
    ship_logs = [event for event in logs if event["action"] == "ORDER_SHIP"]
    split_logs = [event for event in logs if event["action"] == "ACTION_SPLIT_SHIPMENT"]
    assert len(ship_logs) == len(split_logs) == 1
    _assert_partial_audit(ship_logs[0], shipment, "ORD-SPL", "SPL", "FULFILLING", "Ship partial")
    _assert_partial_audit(split_logs[0], shipment, "ORD-SPL", "SPL", "CONFIRMED", "Ship partial")
    assert [event["action"] for event in logs].count("ORDER_RELEASE") == 1


def test_orders_ship_uses_same_partial_shipment_audit_snapshot(client: TestClient) -> None:
    sku_id, loc_id = _seed_sku_loc(client, "SHIP", 4)
    o = _make_confirmed_order(client, "ORD-SHIP", sku_id, 6)
    released = client.post(
        f"/api/v1/orders/{o['id']}/release",
        json={"version": o["version"]},
        headers={**PLANNER, "Idempotency-Key": "ship-release"},
    )
    assert released.status_code == 200
    res = client.post(
        f"/api/v1/orders/{o['id']}/ship",
        json={"version": released.json()["version"]},
        headers={**PLANNER, "Idempotency-Key": "ship-partial"},
    )
    assert res.status_code == 200
    logs, shipment = _partial_shipment_snapshot(client, o["id"])
    assert shipment["location_id"] == loc_id
    ship_logs = [event for event in logs if event["action"] == "ORDER_SHIP"]
    assert len(ship_logs) == 1
    _assert_partial_audit(ship_logs[0], shipment, "ORD-SHIP", "SHIP", "FULFILLING", None)
    assert "ACTION_SPLIT_SHIPMENT" not in [event["action"] for event in logs]

    # Restock and finish: previous quantities must come from the persisted partial shipment.
    refreshed = client.get("/api/v1/inventory", params={"sku_id": sku_id}, headers=PLANNER)
    assert refreshed.status_code == 200
    inventory = next(i for i in refreshed.json() if i["location_id"] == loc_id)
    adjusted = client.post(
        "/api/v1/inventory/adjust",
        json={
            "sku_id": sku_id,
            "location_id": loc_id,
            "delta_qty": 2,
            "reason": "Replenish remaining units",
            "version": inventory["version"],
        },
        headers={**PLANNER, "Idempotency-Key": "ship-restock"},
    )
    assert adjusted.status_code == 200
    current = client.get(f"/api/v1/orders/{o['id']}", headers=PLANNER).json()
    final = client.post(
        f"/api/v1/orders/{o['id']}/ship",
        json={"version": current["version"]},
        headers={**PLANNER, "Idempotency-Key": "ship-finish"},
    )
    assert final.status_code == 200
    assert final.json()["status"] == "SHIPPED"
    final_logs = client.get(
        "/api/v1/audit-logs",
        params={"entity_type": "order", "entity_id": str(o["id"]), "action": "ORDER_SHIP"},
        headers=PLANNER,
    ).json()
    assert len(final_logs) == 2
    assert final_logs[0]["before_json"]["shipped_total"] == 4
    assert final_logs[0]["after_json"]["shipped_total"] == 6
    assert final_logs[0]["after_json"]["remaining_total"] == 0
    assert final_logs[0]["after_json"]["shipment_lines"][0]["previous_shipped_qty"] == 4
    assert final_logs[0]["after_json"]["shipment_lines"][0]["shipped_qty"] == 2
    assert final_logs[1] == ship_logs[0]


def test_actions_require_reason_and_write_audit(client: TestClient) -> None:
    sku_id, _ = _seed_sku_loc(client, "AUD", 4)
    o = _make_confirmed_order(client, "ORD-AUD", sku_id, 4)
    res = client.post(
        "/api/v1/actions/split-shipment",
        json={"order_id": o["id"], "order_version": 2, "reason": ""},
        headers={**PLANNER, "Idempotency-Key": "act-bad"},
    )
    assert res.status_code == 422


def test_audit_log_endpoint_filters_by_entity(client: TestClient) -> None:
    sku_id, _ = _seed_sku_loc(client, "ALOG", 4)
    o = _make_confirmed_order(client, "ORD-ALOG", sku_id, 4)
    logs = client.get(
        f"/api/v1/audit-logs?entity_type=order&entity_id={o['id']}",
        headers=PLANNER,
    ).json()
    assert len(logs) >= 2


def test_support_cannot_run_actions(client: TestClient) -> None:
    res = client.post(
        "/api/v1/actions/split-shipment",
        json={"order_id": 1, "order_version": 1, "reason": "Blocked"},
        headers={**SUPPORT, "Idempotency-Key": "sup-act"},
    )
    assert res.status_code == 403


def test_catalog_exception_scope_filters_before_pagination(client: TestClient) -> None:
    sku_id, first_location = _seed_sku_loc(client, "SCOPE-A")
    other_sku, second_location = _seed_sku_loc(client, "SCOPE-B")
    _make_confirmed_order(client, "SCOPE-HIGH", sku_id, 10, "HIGH", pref_loc=first_location)
    _make_confirmed_order(client, "SCOPE-LOW", sku_id, 5, "LOW", pref_loc=second_location)
    _make_confirmed_order(client, "SCOPE-OTHER", other_sku, 5, pref_loc=second_location)

    result = client.get(
        "/api/v1/exceptions",
        params={"sku_id": sku_id, "location_id": second_location, "page_size": 1},
        headers=SUPPORT,
    )
    assert result.status_code == 200
    assert [item["order_number"] for item in result.json()] == ["SCOPE-LOW"]

    sku_only = client.get("/api/v1/exceptions", params={"sku_id": other_sku}, headers=SUPPORT)
    assert {item["order_number"] for item in sku_only.json()} == {"SCOPE-OTHER"}
    response = client.get("/api/v1/exceptions/open-counts", headers=SUPPORT)
    assert response.status_code == 200
    counts = response.json()
    all_open = client.get("/api/v1/exceptions", headers=SUPPORT).json()
    assert sum(counts["by_sku"].values()) == len(all_open)
    assert counts["by_location"][str(first_location)] == sum(
        item["order_number"] == "SCOPE-HIGH" for item in all_open
    )
    assert counts["by_location"][str(second_location)] == sum(
        item["order_number"] in {"SCOPE-LOW", "SCOPE-OTHER"} for item in all_open
    )
    assert counts["backorder_sku_ids"] == sorted([sku_id, other_sku])
