from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.engine import Engine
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


def test_negative_adjust_writes_no_ledger_and_received_blocks_edit_cancel(
    client: TestClient, db_session: Session
) -> None:
    sku_id, loc_id = _seed_sku_and_loc(client)

    # Negative adjustment -> 422, no ledger row
    neg = client.post(
        "/api/v1/inventory/adjust",
        json={
            "sku_id": sku_id,
            "location_id": loc_id,
            "delta_qty": -1,
            "reason": "Invalid",
            "version": 0,
        },
        headers={**PLANNER_HEADERS, "Idempotency-Key": "neg-no-tx"},
    )
    assert neg.status_code == 422
    assert len(list(db_session.scalars(select(InventoryTransaction)))) == 0

    # Create and receive receipt
    rec = client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "R-300",
            "sku_id": sku_id,
            "location_id": loc_id,
            "quantity": 15,
            "expected_arrival_time": "2026-12-20T10:00:00",
        },
        headers={**PLANNER_HEADERS, "Idempotency-Key": "rec-300"},
    ).json()
    rcv = client.post(
        f"/api/v1/receipts/{rec['id']}/receive",
        json={"version": 1},
        headers={**PLANNER_HEADERS, "Idempotency-Key": "rcv-300"},
    )
    assert rcv.status_code == 200

    # Edit or cancel RECEIVED -> 409
    assert (
        client.patch(
            f"/api/v1/receipts/{rec['id']}",
            json={"quantity": 20, "reason": "Late", "version": 2},
            headers=PLANNER_HEADERS,
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/receipts/{rec['id']}/cancel",
            json={"version": 2, "reason": "Late"},
            headers={**PLANNER_HEADERS, "Idempotency-Key": "cancel-rcv-300"},
        ).status_code
        == 409
    )


def test_parallel_receives_and_parallel_adjustments(
    test_engine: Engine, db_session: Session
) -> None:
    from collections.abc import Generator
    from concurrent.futures import ThreadPoolExecutor

    from sqlalchemy.orm import sessionmaker

    from app.core.database import get_db
    from app.main import app
    from app.models.audit import AuditLog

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
            sku_id, loc_id = _seed_sku_and_loc(c)
            rec = c.post(
                "/api/v1/receipts",
                json={
                    "receipt_code": "R-PAR",
                    "sku_id": sku_id,
                    "location_id": loc_id,
                    "quantity": 40,
                    "expected_arrival_time": "2026-12-22T10:00:00",
                },
                headers={**PLANNER_HEADERS, "Idempotency-Key": "rec-par-create"},
            ).json()

            def do_receive(key: str) -> int:
                with TestClient(app) as tc:
                    r = tc.post(
                        f"/api/v1/receipts/{rec['id']}/receive",
                        json={"version": 1},
                        headers={**PLANNER_HEADERS, "Idempotency-Key": key},
                    )
                    return int(r.status_code)

            with ThreadPoolExecutor(max_workers=2) as pool:
                f1 = pool.submit(do_receive, "par-rcv-1")
                f2 = pool.submit(do_receive, "par-rcv-2")
                assert sorted([f1.result(), f2.result()]) == [200, 200]

            inv = c.get(f"/api/v1/inventory?sku_id={sku_id}", headers=PLANNER_HEADERS).json()
            assert inv[0]["on_hand_qty"] == 40

            # Two sequential-or-parallel adjustments: test with version=1 vs retry
            adj1 = c.post(
                "/api/v1/inventory/adjust",
                json={
                    "sku_id": sku_id,
                    "location_id": loc_id,
                    "delta_qty": 10,
                    "reason": "Count +10",
                    "version": inv[0]["version"],
                },
                headers={**PLANNER_HEADERS, "Idempotency-Key": "adj-par-1"},
            )
            assert adj1.status_code == 200
            adj2 = c.post(
                "/api/v1/inventory/adjust",
                json={
                    "sku_id": sku_id,
                    "location_id": loc_id,
                    "delta_qty": 5,
                    "reason": "Count +5",
                    "version": adj1.json()["version"],
                },
                headers={**PLANNER_HEADERS, "Idempotency-Key": "adj-par-2"},
            )
            assert adj2.status_code == 200
            assert adj2.json()["on_hand_qty"] == 55

            with session_factory() as s:
                txs = list(
                    s.scalars(select(InventoryTransaction).order_by(InventoryTransaction.id))
                )
                assert [t.balance_after for t in txs] == [40, 50, 55]
                audits = list(s.scalars(select(AuditLog)))
                assert len(audits) >= 6
    finally:
        app.dependency_overrides.clear()


def test_parallel_adjustments_same_sku_location(test_engine: Engine) -> None:
    from collections.abc import Generator
    from concurrent.futures import ThreadPoolExecutor

    from sqlalchemy.orm import sessionmaker

    from app.core.database import get_db
    from app.main import app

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
            sku_id, loc_id = _seed_sku_and_loc(c)
            init = c.post(
                "/api/v1/inventory/adjust",
                json={
                    "sku_id": sku_id,
                    "location_id": loc_id,
                    "delta_qty": 100,
                    "reason": "Seed",
                    "version": 0,
                },
                headers={**PLANNER_HEADERS, "Idempotency-Key": "par-adj-seed"},
            )
            assert init.status_code == 200

            def do_adjust(key: str, delta: int) -> int:
                with TestClient(app) as tc:
                    inv = tc.get(
                        f"/api/v1/inventory?sku_id={sku_id}&location_id={loc_id}",
                        headers=PLANNER_HEADERS,
                    ).json()
                    ver = inv[0]["version"]
                    r = tc.post(
                        "/api/v1/inventory/adjust",
                        json={
                            "sku_id": sku_id,
                            "location_id": loc_id,
                            "delta_qty": delta,
                            "reason": f"Parallel {delta}",
                            "version": ver,
                        },
                        headers={**PLANNER_HEADERS, "Idempotency-Key": key},
                    )
                    if r.status_code == 409:
                        ver = r.json()["error"]["details"]["current_version"]
                        r = tc.post(
                            "/api/v1/inventory/adjust",
                            json={
                                "sku_id": sku_id,
                                "location_id": loc_id,
                                "delta_qty": delta,
                                "reason": f"Parallel {delta}",
                                "version": ver,
                            },
                            headers={**PLANNER_HEADERS, "Idempotency-Key": f"{key}-retry"},
                        )
                    return int(r.status_code)

            with ThreadPoolExecutor(max_workers=2) as pool:
                f1 = pool.submit(do_adjust, "par-adj-1", 15)
                f2 = pool.submit(do_adjust, "par-adj-2", 25)
                assert [f1.result(), f2.result()] == [200, 200]

            inv = c.get(
                f"/api/v1/inventory?sku_id={sku_id}&location_id={loc_id}",
                headers=PLANNER_HEADERS,
            ).json()
            assert inv[0]["on_hand_qty"] == 140
            with session_factory() as s:
                txs = list(s.scalars(select(InventoryTransaction)))
                assert len(txs) == 3  # seed + 2 parallel adjustments
    finally:
        app.dependency_overrides.clear()


def test_cancel_already_canceled_receipt_returns_409(client: TestClient) -> None:
    sku_id, loc_id = _seed_sku_and_loc(client)
    rec = client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "R-CAN-2",
            "sku_id": sku_id,
            "location_id": loc_id,
            "quantity": 10,
            "expected_arrival_time": "2026-12-20T10:00:00",
        },
        headers={**PLANNER_HEADERS, "Idempotency-Key": "rec-can-2"},
    ).json()
    c1 = client.post(
        f"/api/v1/receipts/{rec['id']}/cancel",
        json={"version": 1, "reason": "First cancel"},
        headers={**PLANNER_HEADERS, "Idempotency-Key": "can-1"},
    )
    assert c1.status_code == 200
    c2 = client.post(
        f"/api/v1/receipts/{rec['id']}/cancel",
        json={"version": 2, "reason": "Second cancel"},
        headers={**PLANNER_HEADERS, "Idempotency-Key": "can-2"},
    )
    assert c2.status_code == 409


def test_receipt_patch_without_reason_returns_422(client: TestClient) -> None:
    sku_id, loc_id = _seed_sku_and_loc(client)
    rec = client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "R-NOREASON",
            "sku_id": sku_id,
            "location_id": loc_id,
            "quantity": 10,
            "expected_arrival_time": "2026-12-20T10:00:00",
        },
        headers={**PLANNER_HEADERS, "Idempotency-Key": "rec-noreason"},
    ).json()
    res = client.patch(
        f"/api/v1/receipts/{rec['id']}",
        json={"quantity": 20, "version": 1},
        headers=PLANNER_HEADERS,
    )
    assert res.status_code == 422


def test_every_mutation_writes_one_audit_row(client: TestClient, db_session: Session) -> None:
    from app.models.audit import AuditLog

    sku = client.post(
        "/api/v1/skus",
        json={"sku_code": "AUD-SKU", "name": "Audit SKU"},
        headers={**PLANNER_HEADERS, "Idempotency-Key": "aud-1"},
    ).json()
    client.patch(
        f"/api/v1/skus/{sku['id']}",
        json={"name": "Audit SKU 2", "version": 1},
        headers=PLANNER_HEADERS,
    )
    loc = client.post(
        "/api/v1/locations",
        json={"code": "AUD-LOC", "name": "Audit Loc"},
        headers={**PLANNER_HEADERS, "Idempotency-Key": "aud-2"},
    ).json()
    client.patch(
        f"/api/v1/locations/{loc['id']}",
        json={"name": "Audit Loc 2", "version": 1},
        headers=PLANNER_HEADERS,
    )
    client.post(
        "/api/v1/inventory/adjust",
        json={
            "sku_id": sku["id"],
            "location_id": loc["id"],
            "delta_qty": 10,
            "reason": "Audit init",
            "version": 0,
        },
        headers={**PLANNER_HEADERS, "Idempotency-Key": "aud-3"},
    )
    rec1 = client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "AUD-R1",
            "sku_id": sku["id"],
            "location_id": loc["id"],
            "quantity": 5,
            "expected_arrival_time": "2026-12-20T10:00:00",
        },
        headers={**PLANNER_HEADERS, "Idempotency-Key": "aud-4"},
    ).json()
    client.patch(
        f"/api/v1/receipts/{rec1['id']}",
        json={"quantity": 6, "reason": "Audit edit", "version": 1},
        headers=PLANNER_HEADERS,
    )
    client.post(
        f"/api/v1/receipts/{rec1['id']}/ship-in-transit",
        json={"version": 2},
        headers={**PLANNER_HEADERS, "Idempotency-Key": "aud-5"},
    )
    client.post(
        f"/api/v1/receipts/{rec1['id']}/receive",
        json={"version": 3},
        headers={**PLANNER_HEADERS, "Idempotency-Key": "aud-6"},
    )
    rec2 = client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "AUD-R2",
            "sku_id": sku["id"],
            "location_id": loc["id"],
            "quantity": 5,
            "expected_arrival_time": "2026-12-21T10:00:00",
        },
        headers={**PLANNER_HEADERS, "Idempotency-Key": "aud-7"},
    ).json()
    client.post(
        f"/api/v1/receipts/{rec2['id']}/cancel",
        json={"version": 1, "reason": "Audit cancel"},
        headers={**PLANNER_HEADERS, "Idempotency-Key": "aud-8"},
    )

    actions = [a.action for a in db_session.scalars(select(AuditLog).order_by(AuditLog.id))]
    assert actions == [
        "SKU_CREATE",
        "SKU_UPDATE",
        "LOCATION_CREATE",
        "LOCATION_UPDATE",
        "INVENTORY_ADJUST",
        "RECEIPT_CREATE",
        "RECEIPT_UPDATE",
        "RECEIPT_IN_TRANSIT",
        "RECEIPT_RECEIVE",
        "RECEIPT_CREATE",
        "RECEIPT_CANCEL",
    ]
