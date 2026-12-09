from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import get_db
from app.main import app
from app.models.orders import Allocation, LinePlan
from app.models.supply import InventoryBalance, InventoryTransaction
from app.repositories.supply import lock_skus
from app.services.planning import recompute_skus

PLANNER = {"Authorization": "Bearer planner-token"}


def test_bulk_receipts_all_or_nothing(client: TestClient) -> None:
    sku = client.post(
        "/api/v1/skus",
        json={"sku_code": "BLK-S1", "name": "Bulk S1"},
        headers={**PLANNER, "Idempotency-Key": "blk-s1"},
    ).json()
    loc = client.post(
        "/api/v1/locations",
        json={"code": "BLK-L1", "name": "Bulk L1"},
        headers={**PLANNER, "Idempotency-Key": "blk-l1"},
    ).json()

    res = client.post(
        "/api/v1/receipts/bulk",
        json={
            "receipts": [
                {
                    "receipt_code": "BR-1",
                    "sku_id": sku["id"],
                    "location_id": loc["id"],
                    "quantity": 10,
                    "expected_arrival_time": "2026-12-20T10:00:00",
                },
                {
                    "receipt_code": "BR-2",
                    "sku_id": 999999,
                    "location_id": loc["id"],
                    "quantity": 10,
                    "expected_arrival_time": "2026-12-20T10:00:00",
                },
            ]
        },
        headers={**PLANNER, "Idempotency-Key": "blk-fail"},
    )
    assert res.status_code == 404
    assert client.get("/api/v1/receipts", headers=PLANNER).json() == []


def test_parallel_mixed_mutations_overlapping_skus_no_deadlock(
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
            loc = c.post(
                "/api/v1/locations",
                json={"code": "STR-LOC", "name": "Stress Loc"},
                headers={**PLANNER, "Idempotency-Key": "str-loc"},
            ).json()
            sku_ids = [
                c.post(
                    "/api/v1/skus",
                    json={"sku_code": f"STR-{i}", "name": f"Stress {i}"},
                    headers={**PLANNER, "Idempotency-Key": f"str-s-{i}"},
                ).json()["id"]
                for i in range(3)
            ]
            for sid in sku_ids:
                c.post(
                    "/api/v1/inventory/adjust",
                    json={
                        "sku_id": sid,
                        "location_id": loc["id"],
                        "delta_qty": 50,
                        "reason": "seed",
                        "version": 0,
                    },
                    headers={**PLANNER, "Idempotency-Key": f"str-oh-{sid}"},
                )

            order_ids = []
            for idx in range(6):
                o = c.post(
                    "/api/v1/orders",
                    json={
                        "order_number": f"STR-ORD-{idx}",
                        "customer_name": "Stress",
                        "priority": "MED",
                        "lines": [{"sku_id": sku_ids[idx % 3], "requested_qty": 5}],
                    },
                    headers={**PLANNER, "Idempotency-Key": f"str-o-{idx}"},
                ).json()
                order_ids.append(o["id"])

            def worker(idx: int) -> int:
                with TestClient(app) as tc:
                    if idx < 6:
                        r = tc.post(
                            f"/api/v1/orders/{order_ids[idx]}/confirm",
                            json={"version": 1},
                            headers={**PLANNER, "Idempotency-Key": f"w-conf-{idx}"},
                        )
                        return int(r.status_code)
                    sid = sku_ids[idx % 3]
                    r = tc.post(
                        "/api/v1/inventory/adjust",
                        json={
                            "sku_id": sid,
                            "location_id": loc["id"],
                            "delta_qty": 2,
                            "reason": f"w-{idx}",
                            "version": 1,
                        },
                        headers={**PLANNER, "Idempotency-Key": f"w-adj-{idx}"},
                    )
                    return int(r.status_code)

            with ThreadPoolExecutor(max_workers=20) as pool:
                futures = [pool.submit(worker, i) for i in range(20)]
                statuses = [f.result(timeout=60) for f in futures]

            assert all(s in (200, 201, 409, 422) for s in statuses)
    finally:
        app.dependency_overrides.clear()


def test_after_stress_recompute_matches_fresh_run(client: TestClient, db_session: Session) -> None:
    sku = client.post(
        "/api/v1/skus",
        json={"sku_code": "REC-S1", "name": "Recompute S1"},
        headers={**PLANNER, "Idempotency-Key": "rec-s1"},
    ).json()
    loc = client.post(
        "/api/v1/locations",
        json={"code": "REC-L1", "name": "Recompute L1"},
        headers={**PLANNER, "Idempotency-Key": "rec-l1"},
    ).json()
    client.post(
        "/api/v1/inventory/adjust",
        json={
            "sku_id": sku["id"],
            "location_id": loc["id"],
            "delta_qty": 10,
            "reason": "seed",
            "version": 0,
        },
        headers={**PLANNER, "Idempotency-Key": "rec-oh"},
    )
    o = client.post(
        "/api/v1/orders",
        json={
            "order_number": "REC-ORD",
            "customer_name": "C",
            "priority": "HIGH",
            "lines": [{"sku_id": sku["id"], "requested_qty": 6}],
        },
        headers={**PLANNER, "Idempotency-Key": "rec-o"},
    ).json()
    client.post(
        f"/api/v1/orders/{o['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "rec-c"},
    )

    before_plans = [
        (p.order_line_id, p.allocated_qty, p.backordered_qty, p.promised_ship_date)
        for p in db_session.scalars(select(LinePlan).order_by(LinePlan.order_line_id))
    ]
    before_allocs = [
        (a.order_line_id, a.location_id, a.source_type, a.qty)
        for a in db_session.scalars(select(Allocation).order_by(Allocation.order_line_id))
    ]

    lock_skus(db_session, [sku["id"]])
    recompute_skus(db_session, [sku["id"]])
    db_session.commit()

    after_plans = [
        (p.order_line_id, p.allocated_qty, p.backordered_qty, p.promised_ship_date)
        for p in db_session.scalars(select(LinePlan).order_by(LinePlan.order_line_id))
    ]
    after_allocs = [
        (a.order_line_id, a.location_id, a.source_type, a.qty)
        for a in db_session.scalars(select(Allocation).order_by(Allocation.order_line_id))
    ]
    assert before_plans == after_plans
    assert before_allocs == after_allocs


def test_multi_sku_order_cancel_and_confirm_in_parallel_no_deadlock(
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
            s1 = c.post(
                "/api/v1/skus",
                json={"sku_code": "MS-1", "name": "MS1"},
                headers={**PLANNER, "Idempotency-Key": "ms-1"},
            ).json()["id"]
            s2 = c.post(
                "/api/v1/skus",
                json={"sku_code": "MS-2", "name": "MS2"},
                headers={**PLANNER, "Idempotency-Key": "ms-2"},
            ).json()["id"]
            o1 = c.post(
                "/api/v1/orders",
                json={
                    "order_number": "MS-O1",
                    "customer_name": "C",
                    "priority": "HIGH",
                    "lines": [
                        {"sku_id": s1, "requested_qty": 2},
                        {"sku_id": s2, "requested_qty": 2},
                    ],
                },
                headers={**PLANNER, "Idempotency-Key": "ms-o1"},
            ).json()
            c.post(
                f"/api/v1/orders/{o1['id']}/confirm",
                json={"version": 1},
                headers={**PLANNER, "Idempotency-Key": "ms-c1"},
            )
            o2 = c.post(
                "/api/v1/orders",
                json={
                    "order_number": "MS-O2",
                    "customer_name": "C",
                    "priority": "MED",
                    "lines": [
                        {"sku_id": s2, "requested_qty": 2},
                        {"sku_id": s1, "requested_qty": 2},
                    ],
                },
                headers={**PLANNER, "Idempotency-Key": "ms-o2"},
            ).json()

            def do_cancel() -> int:
                with TestClient(app) as tc:
                    return int(
                        tc.post(
                            f"/api/v1/orders/{o1['id']}/cancel",
                            json={"version": 2, "reason": "Cancel"},
                            headers={**PLANNER, "Idempotency-Key": "ms-can"},
                        ).status_code
                    )

            def do_confirm() -> int:
                with TestClient(app) as tc:
                    return int(
                        tc.post(
                            f"/api/v1/orders/{o2['id']}/confirm",
                            json={"version": 1},
                            headers={**PLANNER, "Idempotency-Key": "ms-con"},
                        ).status_code
                    )

            with ThreadPoolExecutor(max_workers=2) as pool:
                f1 = pool.submit(do_cancel)
                f2 = pool.submit(do_confirm)
                assert [f1.result(timeout=30), f2.result(timeout=30)] == [200, 200]
    finally:
        app.dependency_overrides.clear()


def test_ledger_sum_equals_on_hand_for_every_balance(
    client: TestClient, db_session: Session
) -> None:
    sku = client.post(
        "/api/v1/skus",
        json={"sku_code": "INV-S1", "name": "Inv S1"},
        headers={**PLANNER, "Idempotency-Key": "inv-s1"},
    ).json()
    loc = client.post(
        "/api/v1/locations",
        json={"code": "INV-L1", "name": "Inv L1"},
        headers={**PLANNER, "Idempotency-Key": "inv-l1"},
    ).json()
    client.post(
        "/api/v1/inventory/adjust",
        json={
            "sku_id": sku["id"],
            "location_id": loc["id"],
            "delta_qty": 25,
            "reason": "init",
            "version": 0,
        },
        headers={**PLANNER, "Idempotency-Key": "inv-a1"},
    )
    client.post(
        "/api/v1/inventory/adjust",
        json={
            "sku_id": sku["id"],
            "location_id": loc["id"],
            "delta_qty": -5,
            "reason": "adj",
            "version": 1,
        },
        headers={**PLANNER, "Idempotency-Key": "inv-a2"},
    )

    for bal in db_session.scalars(select(InventoryBalance)):
        tx_sum = (
            db_session.scalar(
                select(func.sum(InventoryTransaction.delta_qty)).where(
                    InventoryTransaction.sku_id == bal.sku_id,
                    InventoryTransaction.location_id == bal.location_id,
                )
            )
            or 0
        )
        assert bal.on_hand_qty == tx_sum
