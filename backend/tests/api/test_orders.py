from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import get_db
from app.main import app
from app.models.audit import AuditLog
from app.models.orders import Allocation, LinePlan
from app.models.supply import InventoryTransaction
from app.repositories.supply import lock_skus
from app.services.planning import recompute_skus

PLANNER = {"Authorization": "Bearer planner-token"}
SUPPORT = {"Authorization": "Bearer support-token"}


def _setup_sku_loc_oh(client: TestClient, qty: int = 10, code: str = "SKU-O1") -> tuple[int, int]:
    sku = client.post(
        "/api/v1/skus",
        json={"sku_code": code, "name": code},
        headers={**PLANNER, "Idempotency-Key": f"s-{code}"},
    ).json()
    loc = client.post(
        "/api/v1/locations",
        json={"code": f"WH-{code}", "name": f"WH-{code}"},
        headers={**PLANNER, "Idempotency-Key": f"l-{code}"},
    ).json()
    if qty > 0:
        client.post(
            "/api/v1/inventory/adjust",
            json={
                "sku_id": sku["id"],
                "location_id": loc["id"],
                "delta_qty": qty,
                "reason": "init",
                "version": 0,
            },
            headers={**PLANNER, "Idempotency-Key": f"oh-{code}"},
        )
    return int(sku["id"]), int(loc["id"])


def _create_order(
    client: TestClient,
    num: str,
    sku_id: int,
    qty: int,
    priority: str = "MED",
    pref: int | None = None,
) -> dict[str, object]:
    r = client.post(
        "/api/v1/orders",
        json={
            "order_number": num,
            "customer_name": "Acme",
            "priority": priority,
            "preferred_location_id": pref,
            "lines": [{"sku_id": sku_id, "requested_qty": qty}],
        },
        headers={**PLANNER, "Idempotency-Key": f"ord-{num}"},
    )
    assert r.status_code == 201
    return dict(r.json())


def test_create_order_draft_with_preview_and_no_persisted_plans(
    client: TestClient, db_session: Session
) -> None:
    sku_id, _ = _setup_sku_loc_oh(client, 10)
    ord_data = _create_order(client, "ORD-1", sku_id, 4)
    assert ord_data["status"] == "DRAFT"
    lines = ord_data["lines"]
    assert isinstance(lines, list)
    assert lines[0]["plan"]["is_preview"] is True
    assert lines[0]["plan"]["allocated_qty"] == 4
    assert len(list(db_session.scalars(select(LinePlan)))) == 0


def test_draft_does_not_reduce_atp(client: TestClient) -> None:
    sku_id, loc_id = _setup_sku_loc_oh(client, 10)
    _create_order(client, "ORD-D1", sku_id, 6)
    atp = client.get(f"/api/v1/atp?sku_id={sku_id}&location_id={loc_id}", headers=PLANNER).json()
    assert atp[0]["cumulative_atp"] == 10


def test_confirm_persists_plans_and_allocations(client: TestClient, db_session: Session) -> None:
    sku_id, _ = _setup_sku_loc_oh(client, 10)
    o = _create_order(client, "ORD-C1", sku_id, 4)
    res = client.post(
        f"/api/v1/orders/{o['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "conf-1"},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "CONFIRMED"
    assert res.json()["lines"][0]["plan"]["is_preview"] is False
    assert len(list(db_session.scalars(select(LinePlan)))) == 1
    assert len(list(db_session.scalars(select(Allocation)))) == 1


def test_confirm_twice_returns_409(client: TestClient) -> None:
    sku_id, _ = _setup_sku_loc_oh(client, 10)
    o = _create_order(client, "ORD-C2", sku_id, 4)
    assert (
        client.post(
            f"/api/v1/orders/{o['id']}/confirm",
            json={"version": 1},
            headers={**PLANNER, "Idempotency-Key": "c2-1"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/orders/{o['id']}/confirm",
            json={"version": 2},
            headers={**PLANNER, "Idempotency-Key": "c2-2"},
        ).status_code
        == 409
    )


def test_stale_order_version_returns_409(client: TestClient) -> None:
    sku_id, _ = _setup_sku_loc_oh(client, 10)
    o = _create_order(client, "ORD-STALE", sku_id, 4)
    res = client.patch(
        f"/api/v1/orders/{o['id']}",
        json={"version": 99, "customer_name": "New"},
        headers=PLANNER,
    )
    assert res.status_code == 409


def test_last_units_high_priority_wins_via_api(client: TestClient) -> None:
    sku_id, _ = _setup_sku_loc_oh(client, 8)
    o_med = _create_order(client, "ORD-M", sku_id, 6, priority="MED")
    o_high = _create_order(client, "ORD-H", sku_id, 6, priority="HIGH")
    client.post(
        f"/api/v1/orders/{o_med['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "cm"},
    )
    client.post(
        f"/api/v1/orders/{o_high['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "ch"},
    )
    d_high = client.get(f"/api/v1/orders/{o_high['id']}", headers=PLANNER).json()
    d_med = client.get(f"/api/v1/orders/{o_med['id']}", headers=PLANNER).json()
    assert d_high["lines"][0]["plan"]["allocated_qty"] == 6
    assert d_med["lines"][0]["plan"]["allocated_qty"] == 2


def test_reduce_qty_after_confirm_frees_supply_for_next_order(client: TestClient) -> None:
    sku_id, _ = _setup_sku_loc_oh(client, 10)
    o1 = _create_order(client, "ORD-R1", sku_id, 8, priority="HIGH")
    o2 = _create_order(client, "ORD-R2", sku_id, 6, priority="LOW")
    client.post(
        f"/api/v1/orders/{o1['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "cr1"},
    )
    client.post(
        f"/api/v1/orders/{o2['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "cr2"},
    )
    line_id = o1["lines"][0]["id"]  # type: ignore[index]
    client.patch(
        f"/api/v1/orders/{o1['id']}/lines/{line_id}",
        json={"version": 2, "requested_qty": 4},
        headers=PLANNER,
    )
    d2 = client.get(f"/api/v1/orders/{o2['id']}", headers=PLANNER).json()
    assert d2["lines"][0]["plan"]["allocated_qty"] == 6


def test_add_and_delete_line_after_confirm_recomputes(client: TestClient) -> None:
    sku1, _ = _setup_sku_loc_oh(client, 10, "S1")
    sku2, _ = _setup_sku_loc_oh(client, 5, "S2")
    o = _create_order(client, "ORD-AD", sku1, 4)
    c = client.post(
        f"/api/v1/orders/{o['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "cad"},
    ).json()
    added = client.post(
        f"/api/v1/orders/{o['id']}/lines",
        json={"version": c["version"], "sku_id": sku2, "requested_qty": 3},
        headers={**PLANNER, "Idempotency-Key": "add-l"},
    ).json()
    assert len(added["lines"]) == 2
    assert added["lines"][1]["plan"]["allocated_qty"] == 3

    line1_id = added["lines"][0]["id"]
    deleted = client.delete(
        f"/api/v1/orders/{o['id']}/lines/{line1_id}?version={added['version']}",
        headers=PLANNER,
    ).json()
    assert deleted["lines"][0]["canceled_at"] is not None


def test_delete_shipped_line_409_and_reduce_below_shipped_422(client: TestClient) -> None:
    sku_id, _ = _setup_sku_loc_oh(client, 10)
    o = _create_order(client, "ORD-SH", sku_id, 6)
    c = client.post(
        f"/api/v1/orders/{o['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "csh"},
    ).json()
    rel = client.post(
        f"/api/v1/orders/{o['id']}/release",
        json={"version": c["version"]},
        headers={**PLANNER, "Idempotency-Key": "rsh"},
    ).json()
    line_id = rel["lines"][0]["id"]
    shipped = client.post(
        f"/api/v1/orders/{o['id']}/ship",
        json={"version": rel["version"], "lines": [{"line_id": line_id, "qty": 4}]},
        headers={**PLANNER, "Idempotency-Key": "ssh"},
    ).json()
    assert (
        client.delete(
            f"/api/v1/orders/{o['id']}/lines/{line_id}?version={shipped['version']}",
            headers=PLANNER,
        ).status_code
        == 409
    )
    assert (
        client.patch(
            f"/api/v1/orders/{o['id']}/lines/{line_id}",
            json={"version": shipped["version"], "requested_qty": 2},
            headers=PLANNER,
        ).status_code
        == 422
    )


def test_cancel_order_releases_supply_to_next_order(client: TestClient) -> None:
    sku_id, _ = _setup_sku_loc_oh(client, 6)
    o1 = _create_order(client, "ORD-X1", sku_id, 6, priority="HIGH")
    o2 = _create_order(client, "ORD-X2", sku_id, 6, priority="LOW")
    client.post(
        f"/api/v1/orders/{o1['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "cx1"},
    )
    client.post(
        f"/api/v1/orders/{o2['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "cx2"},
    )
    client.post(
        f"/api/v1/orders/{o1['id']}/cancel",
        json={"version": 2, "reason": "Customer canceled"},
        headers={**PLANNER, "Idempotency-Key": "can-x1"},
    )
    d2 = client.get(f"/api/v1/orders/{o2['id']}", headers=PLANNER).json()
    assert d2["lines"][0]["plan"]["allocated_qty"] == 6


def test_receipt_delay_moves_promise_later_via_api(client: TestClient) -> None:
    sku_id, loc_id = _setup_sku_loc_oh(client, 0)
    rec = client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "R-DEL",
            "sku_id": sku_id,
            "location_id": loc_id,
            "quantity": 10,
            "expected_arrival_time": "2026-12-20T10:00:00",
        },
        headers={**PLANNER, "Idempotency-Key": "rdel"},
    ).json()
    o = _create_order(client, "ORD-DEL", sku_id, 5)
    client.post(
        f"/api/v1/orders/{o['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "cdel"},
    )
    client.patch(
        f"/api/v1/receipts/{rec['id']}",
        json={
            "expected_arrival_time": "2026-12-25T10:00:00",
            "reason": "Delayed",
            "version": 1,
        },
        headers=PLANNER,
    )
    d = client.get(f"/api/v1/orders/{o['id']}", headers=PLANNER).json()
    assert d["lines"][0]["plan"]["promised_ship_date"] == "2026-12-25"


def test_receipt_cancel_replans_to_backorder(client: TestClient) -> None:
    sku_id, loc_id = _setup_sku_loc_oh(client, 0)
    rec = client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "R-CAN-ORD",
            "sku_id": sku_id,
            "location_id": loc_id,
            "quantity": 10,
            "expected_arrival_time": "2026-12-20T10:00:00",
        },
        headers={**PLANNER, "Idempotency-Key": "rco"},
    ).json()
    o = _create_order(client, "ORD-RCO", sku_id, 5)
    client.post(
        f"/api/v1/orders/{o['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "crco"},
    )
    client.post(
        f"/api/v1/receipts/{rec['id']}/cancel",
        json={"version": 1, "reason": "Canceled"},
        headers={**PLANNER, "Idempotency-Key": "canc-rco"},
    )
    d = client.get(f"/api/v1/orders/{o['id']}", headers=PLANNER).json()
    assert d["lines"][0]["plan"]["backordered_qty"] == 5
    assert d["lines"][0]["plan"]["promised_ship_date"] is None


def test_receive_receipt_keeps_line_allocated_from_on_hand(client: TestClient) -> None:
    sku_id, loc_id = _setup_sku_loc_oh(client, 0)
    rec = client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "R-RCV-ORD",
            "sku_id": sku_id,
            "location_id": loc_id,
            "quantity": 10,
            "expected_arrival_time": "2026-12-20T10:00:00",
        },
        headers={**PLANNER, "Idempotency-Key": "rro"},
    ).json()
    o = _create_order(client, "ORD-RRO", sku_id, 5)
    client.post(
        f"/api/v1/orders/{o['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "crro"},
    )
    client.post(
        f"/api/v1/receipts/{rec['id']}/receive",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "rcvro"},
    )
    d = client.get(f"/api/v1/orders/{o['id']}", headers=PLANNER).json()
    assert d["lines"][0]["plan"]["allocated_qty"] == 5
    assert d["lines"][0]["allocations"][0]["source_type"] == "ON_HAND"


def test_ship_partial_then_rest_updates_status_ledger_and_on_hand(
    client: TestClient, db_session: Session
) -> None:
    sku_id, loc_id = _setup_sku_loc_oh(client, 10)
    o = _create_order(client, "ORD-SP", sku_id, 6)
    c = client.post(
        f"/api/v1/orders/{o['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "csp"},
    ).json()
    rel = client.post(
        f"/api/v1/orders/{o['id']}/release",
        json={"version": c["version"]},
        headers={**PLANNER, "Idempotency-Key": "rsp"},
    ).json()
    line_id = rel["lines"][0]["id"]
    p1 = client.post(
        f"/api/v1/orders/{o['id']}/ship",
        json={"version": rel["version"], "lines": [{"line_id": line_id, "qty": 2}]},
        headers={**PLANNER, "Idempotency-Key": "sp1"},
    ).json()
    assert p1["status"] == "PARTIALLY_SHIPPED"
    p2 = client.post(
        f"/api/v1/orders/{o['id']}/ship",
        json={"version": p1["version"]},
        headers={**PLANNER, "Idempotency-Key": "sp2"},
    ).json()
    assert p2["status"] == "SHIPPED"
    inv = client.get(
        f"/api/v1/inventory?sku_id={sku_id}&location_id={loc_id}", headers=PLANNER
    ).json()
    assert inv[0]["on_hand_qty"] == 4
    txs = list(db_session.scalars(select(InventoryTransaction).order_by(InventoryTransaction.id)))
    assert [t.delta_qty for t in txs] == [10, -2, -4]


def test_ship_more_than_shippable_returns_422(client: TestClient) -> None:
    sku_id, _ = _setup_sku_loc_oh(client, 5)
    o = _create_order(client, "ORD-SM", sku_id, 5)
    c = client.post(
        f"/api/v1/orders/{o['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "csm"},
    ).json()
    rel = client.post(
        f"/api/v1/orders/{o['id']}/release",
        json={"version": c["version"]},
        headers={**PLANNER, "Idempotency-Key": "rsm"},
    ).json()
    line_id = rel["lines"][0]["id"]
    res = client.post(
        f"/api/v1/orders/{o['id']}/ship",
        json={"version": rel["version"], "lines": [{"line_id": line_id, "qty": 6}]},
        headers={**PLANNER, "Idempotency-Key": "ssm"},
    )
    assert res.status_code == 422


def test_recompute_twice_produces_identical_rows(client: TestClient, db_session: Session) -> None:
    sku_id, _ = _setup_sku_loc_oh(client, 10)
    o = _create_order(client, "ORD-IDEM", sku_id, 4)
    client.post(
        f"/api/v1/orders/{o['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "cidem"},
    )
    lock_skus(db_session, [sku_id])
    recompute_skus(db_session, [sku_id])
    db_session.commit()
    plans = list(db_session.scalars(select(LinePlan)))
    allocs = list(db_session.scalars(select(Allocation)))
    assert len(plans) == 1
    assert len(allocs) == 1


def test_parallel_confirms_compete_for_last_units_follow_tie_breaker(
    test_engine: Engine, db_session: Session
) -> None:
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    def override_get_db() -> Generator[Session, None, None]:
        s = session_factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as c:
            sku_id, _ = _setup_sku_loc_oh(c, 5)
            o1 = _create_order(c, "ORD-P1", sku_id, 5, priority="HIGH")
            o2 = _create_order(c, "ORD-P2", sku_id, 5, priority="LOW")

            def do_conf(oid: int, key: str) -> int:
                with TestClient(app) as tc:
                    return int(
                        tc.post(
                            f"/api/v1/orders/{oid}/confirm",
                            json={"version": 1},
                            headers={**PLANNER, "Idempotency-Key": key},
                        ).status_code
                    )

            with ThreadPoolExecutor(max_workers=2) as pool:
                f1 = pool.submit(do_conf, int(str(o1["id"])), "pc1")
                f2 = pool.submit(do_conf, int(str(o2["id"])), "pc2")
                assert [f1.result(), f2.result()] == [200, 200]

            d1 = c.get(f"/api/v1/orders/{o1['id']}", headers=PLANNER).json()
            d2 = c.get(f"/api/v1/orders/{o2['id']}", headers=PLANNER).json()
            assert d1["lines"][0]["plan"]["allocated_qty"] == 5
            assert d2["lines"][0]["plan"]["allocated_qty"] == 0
    finally:
        app.dependency_overrides.clear()


def test_parallel_line_edits_same_version_one_wins_one_409(
    test_engine: Engine, db_session: Session
) -> None:
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    def override_get_db() -> Generator[Session, None, None]:
        s = session_factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as c:
            sku_id, _ = _setup_sku_loc_oh(c, 10)
            o = _create_order(c, "ORD-PLE", sku_id, 5)
            lid = o["lines"][0]["id"]  # type: ignore[index]

            def do_edit(qty: int) -> int:
                with TestClient(app) as tc:
                    return int(
                        tc.patch(
                            f"/api/v1/orders/{o['id']}/lines/{lid}",
                            json={"version": 1, "requested_qty": qty},
                            headers=PLANNER,
                        ).status_code
                    )

            with ThreadPoolExecutor(max_workers=2) as pool:
                f1 = pool.submit(do_edit, 6)
                f2 = pool.submit(do_edit, 7)
                assert sorted([f1.result(), f2.result()]) == [200, 409]
    finally:
        app.dependency_overrides.clear()


def test_bulk_create_is_all_or_nothing(client: TestClient) -> None:
    sku_id, _ = _setup_sku_loc_oh(client, 10)
    res = client.post(
        "/api/v1/orders/bulk",
        json={
            "orders": [
                {
                    "order_number": "BULK-1",
                    "customer_name": "A",
                    "priority": "MED",
                    "lines": [{"sku_id": sku_id, "requested_qty": 2}],
                },
                {
                    "order_number": "BULK-2",
                    "customer_name": "B",
                    "priority": "MED",
                    "lines": [{"sku_id": 999999, "requested_qty": 2}],
                },
            ]
        },
        headers={**PLANNER, "Idempotency-Key": "bulk-fail"},
    )
    assert res.status_code == 422
    assert client.get("/api/v1/orders", headers=PLANNER).json()["items"] == []


def test_atp_endpoint_returns_buckets(client: TestClient) -> None:
    sku_id, loc_id = _setup_sku_loc_oh(client, 10)
    res = client.get(f"/api/v1/atp?sku_id={sku_id}&location_id={loc_id}", headers=PLANNER)
    assert res.status_code == 200
    assert res.json()[0]["cumulative_atp"] == 10


def test_every_order_mutation_writes_audit_row(client: TestClient, db_session: Session) -> None:
    sku_id, _ = _setup_sku_loc_oh(client, 10)
    o = _create_order(client, "ORD-AUD", sku_id, 4)
    client.post(
        f"/api/v1/orders/{o['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "caud"},
    )
    actions = [a.action for a in db_session.scalars(select(AuditLog).order_by(AuditLog.id))]
    assert "ORDER_CREATE" in actions
    assert "ORDER_CONFIRM" in actions


def test_support_cannot_mutate_orders(client: TestClient) -> None:
    sku_id, _ = _setup_sku_loc_oh(client, 10)
    res = client.post(
        "/api/v1/orders",
        json={
            "order_number": "ORD-SUP",
            "customer_name": "A",
            "priority": "MED",
            "lines": [{"sku_id": sku_id, "requested_qty": 2}],
        },
        headers={**SUPPORT, "Idempotency-Key": "sup-o"},
    )
    assert res.status_code == 403


def test_bug030_increase_qty_on_partially_shipped_stays_partially_shipped_and_replans(
    client: TestClient,
) -> None:
    sku_id, loc_id = _setup_sku_loc_oh(client, 10)
    o = _create_order(client, "ORD-B30", sku_id, 6)
    c = client.post(
        f"/api/v1/orders/{o['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "cb30"},
    ).json()
    rel = client.post(
        f"/api/v1/orders/{o['id']}/release",
        json={"version": c["version"]},
        headers={**PLANNER, "Idempotency-Key": "rb30"},
    ).json()
    line_id = rel["lines"][0]["id"]
    shipped = client.post(
        f"/api/v1/orders/{o['id']}/ship",
        json={"version": rel["version"], "lines": [{"line_id": line_id, "qty": 4}]},
        headers={**PLANNER, "Idempotency-Key": "sb30"},
    ).json()
    assert shipped["status"] == "PARTIALLY_SHIPPED"

    upd = client.patch(
        f"/api/v1/orders/{o['id']}/lines/{line_id}",
        json={"version": shipped["version"], "requested_qty": 7},
        headers=PLANNER,
    )
    assert upd.status_code == 200
    body = upd.json()
    assert body["status"] == "PARTIALLY_SHIPPED"
    ln = body["lines"][0]
    assert ln["requested_qty"] == 7
    assert ln["shipped_qty"] == 4
    assert ln["plan"]["allocated_qty"] == 3
    assert ln["plan"]["backordered_qty"] == 0

    inv = client.get(f"/api/v1/inventory?sku_id={sku_id}&location_id={loc_id}", headers=PLANNER)
    assert inv.json()[0]["on_hand_qty"] == 6


def test_bug040_delete_unshipped_line_completes_partially_shipped_order(
    client: TestClient,
) -> None:
    sku_a, loc_id = _setup_sku_loc_oh(client, 10)
    sku_b = client.post(
        "/api/v1/skus",
        json={"sku_code": "SKU-B40", "name": "Part B", "lead_time_days": 5},
        headers={**PLANNER, "Idempotency-Key": "sb40-sku"},
    ).json()["id"]
    o = client.post(
        "/api/v1/orders",
        json={
            "order_number": "ORD-B40",
            "customer_name": "Test",
            "priority": "MED",
            "lines": [
                {"sku_id": sku_a, "requested_qty": 4},
                {"sku_id": sku_b, "requested_qty": 3},
            ],
        },
        headers={**PLANNER, "Idempotency-Key": "ob40"},
    ).json()
    c = client.post(
        f"/api/v1/orders/{o['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "cb40"},
    ).json()
    rel = client.post(
        f"/api/v1/orders/{o['id']}/release",
        json={"version": c["version"]},
        headers={**PLANNER, "Idempotency-Key": "rb40"},
    ).json()
    line_a_id = rel["lines"][0]["id"]
    line_b_id = rel["lines"][1]["id"]
    shipped = client.post(
        f"/api/v1/orders/{o['id']}/ship",
        json={"version": rel["version"], "lines": [{"line_id": line_a_id, "qty": 4}]},
        headers={**PLANNER, "Idempotency-Key": "sb40-ship"},
    ).json()
    assert shipped["status"] == "PARTIALLY_SHIPPED"

    d = client.delete(
        f"/api/v1/orders/{o['id']}/lines/{line_b_id}?version={shipped['version']}",
        headers=PLANNER,
    )
    assert d.status_code == 200
    after = client.get(f"/api/v1/orders/{o['id']}", headers=PLANNER).json()
    assert after["status"] == "SHIPPED"
    inv = client.get(f"/api/v1/inventory?sku_id={sku_a}&location_id={loc_id}", headers=PLANNER)
    assert inv.json()[0]["on_hand_qty"] == 6


def test_patch_requested_ship_date_refreshes_exceptions(client: TestClient) -> None:
    sku_id, _ = _setup_sku_loc_oh(client, 10)
    o = _create_order(client, "ORD-REQDATE", sku_id, 5)
    client.post(
        f"/api/v1/orders/{o['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "creqdate"},
    )
    d1 = client.get(f"/api/v1/orders/{o['id']}", headers=PLANNER).json()
    ex1_raw = client.get("/api/v1/exceptions?status=open", headers=PLANNER).json()
    ex1 = ex1_raw if isinstance(ex1_raw, list) else ex1_raw.get("rows", [])
    assert not any(ex["order_id"] == o["id"] and ex["type"] == "LATE_PROMISE" for ex in ex1)

    # Patch requested_ship_date to an earlier date than promised_ship_date -> LATE_PROMISE opens
    r_patch = client.patch(
        f"/api/v1/orders/{o['id']}",
        json={"version": d1["version"], "requested_ship_date": "2020-01-01"},
        headers=PLANNER,
    )
    assert r_patch.status_code == 200
    ex2_raw = client.get("/api/v1/exceptions?status=open", headers=PLANNER).json()
    ex2 = ex2_raw if isinstance(ex2_raw, list) else ex2_raw.get("rows", [])
    assert any(ex["order_id"] == o["id"] and ex["type"] == "LATE_PROMISE" for ex in ex2), ex2_raw


def test_order_detail_public_number_and_legacy_id(client: TestClient) -> None:
    sku_id, _ = _setup_sku_loc_oh(client)
    order = _create_order(client, "O-4003", sku_id, 4)
    old_id = order["id"]
    numeric_number = _create_order(client, str(old_id), sku_id, 2)

    for path in ("/api/v1/orders/O-4003", f"/api/v1/orders/{old_id}"):
        response = client.get(path, headers=SUPPORT)
        assert response.status_code == 200
        assert response.json()["id"] == old_id
        assert response.json()["order_number"] == "O-4003"

    numeric_response = client.get(
        "/api/v1/orders/by-number", params={"number": str(old_id)}, headers=SUPPORT
    )
    assert numeric_response.status_code == 200
    assert numeric_response.json()["id"] == numeric_number["id"]

    unknown = client.get("/api/v1/orders/O-400", headers=SUPPORT)
    assert unknown.status_code == 404
    assert unknown.json()["error"]["message"] == "Order not found"
