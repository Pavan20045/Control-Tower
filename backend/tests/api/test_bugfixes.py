import threading
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.clock import today_business
from app.core.database import get_db
from app.main import app
from app.models.audit import AuditLog
from app.models.catalog import SkuLock

PLANNER = {"Authorization": "Bearer planner-token"}


def _seed(client: TestClient, code: str, qty: int = 0) -> tuple[int, int]:
    sku = client.post(
        "/api/v1/skus",
        json={"sku_code": f"BF-{code}", "name": code},
        headers={**PLANNER, "Idempotency-Key": f"bf-s-{code}"},
    ).json()
    loc = client.post(
        "/api/v1/locations",
        json={"code": f"BF-L-{code}", "name": code},
        headers={**PLANNER, "Idempotency-Key": f"bf-l-{code}"},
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
            headers={**PLANNER, "Idempotency-Key": f"bf-oh-{code}"},
        )
    return int(sku["id"]), int(loc["id"])


def test_concurrent_receive_and_adjust_preserves_stock(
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
            sku_id, loc_id = _seed(c, "1", 100)
            rec = c.post(
                "/api/v1/receipts",
                json={
                    "receipt_code": "R-BF1",
                    "sku_id": sku_id,
                    "location_id": loc_id,
                    "quantity": 50,
                    "expected_arrival_time": "2026-12-20T10:00:00",
                },
                headers={**PLANNER, "Idempotency-Key": "r-bf1"},
            ).json()

            # Hold sku_locks from a separate connection so both requests queue
            lock_conn = test_engine.connect()
            lock_tx = lock_conn.begin()
            lock_conn.execute(select(SkuLock).where(SkuLock.sku_id == sku_id).with_for_update())

            def do_adjust() -> int:
                with TestClient(app) as tc:
                    r = tc.post(
                        "/api/v1/inventory/adjust",
                        json={
                            "sku_id": sku_id,
                            "location_id": loc_id,
                            "delta_qty": 10,
                            "reason": "+10",
                            "version": 1,
                        },
                        headers={**PLANNER, "Idempotency-Key": "bf1-adj"},
                    )
                    if r.status_code == 409:
                        ver = r.json()["error"]["details"]["current_version"]
                        r = tc.post(
                            "/api/v1/inventory/adjust",
                            json={
                                "sku_id": sku_id,
                                "location_id": loc_id,
                                "delta_qty": 10,
                                "reason": "+10",
                                "version": ver,
                            },
                            headers={**PLANNER, "Idempotency-Key": "bf1-adj-r"},
                        )
                    return int(r.status_code)

            def do_receive() -> int:
                with TestClient(app) as tc:
                    return int(
                        tc.post(
                            f"/api/v1/receipts/{rec['id']}/receive",
                            json={"version": 1},
                            headers={**PLANNER, "Idempotency-Key": "bf1-rcv"},
                        ).status_code
                    )

            with ThreadPoolExecutor(max_workers=2) as pool:
                f1 = pool.submit(do_adjust)
                f2 = pool.submit(do_receive)
                threading.Event().wait(0.3)
                lock_tx.commit()
                lock_conn.close()
                assert [f1.result(), f2.result()] == [200, 200]

            inv = c.get(f"/api/v1/inventory?sku_id={sku_id}", headers=PLANNER).json()
            assert inv[0]["on_hand_qty"] == 160
    finally:
        app.dependency_overrides.clear()


def test_concurrent_confirm_and_stock_removal_no_overallocation(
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
            sku_id, loc_id = _seed(c, "2", 10)
            ord_d = c.post(
                "/api/v1/orders",
                json={
                    "order_number": "ORD-BF2",
                    "customer_name": "C",
                    "priority": "HIGH",
                    "lines": [{"sku_id": sku_id, "requested_qty": 10}],
                },
                headers={**PLANNER, "Idempotency-Key": "o-bf2"},
            ).json()

            lock_conn = test_engine.connect()
            lock_tx = lock_conn.begin()
            lock_conn.execute(select(SkuLock).where(SkuLock.sku_id == sku_id).with_for_update())

            def do_remove() -> int:
                with TestClient(app) as tc:
                    return int(
                        tc.post(
                            "/api/v1/inventory/adjust",
                            json={
                                "sku_id": sku_id,
                                "location_id": loc_id,
                                "delta_qty": -10,
                                "reason": "Remove",
                                "version": 1,
                            },
                            headers={**PLANNER, "Idempotency-Key": "bf2-rem"},
                        ).status_code
                    )

            def do_confirm() -> int:
                with TestClient(app) as tc:
                    return int(
                        tc.post(
                            f"/api/v1/orders/{ord_d['id']}/confirm",
                            json={"version": 1},
                            headers={**PLANNER, "Idempotency-Key": "bf2-conf"},
                        ).status_code
                    )

            with ThreadPoolExecutor(max_workers=2) as pool:
                f1 = pool.submit(do_remove)
                f2 = pool.submit(do_confirm)
                threading.Event().wait(0.3)
                lock_tx.commit()
                lock_conn.close()
                assert [f1.result(), f2.result()] == [200, 200]

            inv = c.get(f"/api/v1/inventory?sku_id={sku_id}", headers=PLANNER).json()
            assert inv[0]["on_hand_qty"] == 0
            detail = c.get(f"/api/v1/orders/{ord_d['id']}", headers=PLANNER).json()
            assert detail["lines"][0]["plan"]["allocated_qty"] == 0
            assert detail["lines"][0]["plan"]["backordered_qty"] == 10
    finally:
        app.dependency_overrides.clear()


def test_unreceived_overdue_receipt_cannot_be_shipped(client: TestClient) -> None:
    sku_id, loc_id = _seed(client, "3", 0)
    eta = today_business() - timedelta(days=2)
    client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "R-OVD-SHIP",
            "sku_id": sku_id,
            "location_id": loc_id,
            "quantity": 5,
            "expected_arrival_time": datetime.combine(eta, datetime.min.time()).isoformat(),
        },
        headers={**PLANNER, "Idempotency-Key": "r-bf3"},
    )
    o = client.post(
        "/api/v1/orders",
        json={
            "order_number": "ORD-BF3",
            "customer_name": "C",
            "priority": "HIGH",
            "lines": [{"sku_id": sku_id, "requested_qty": 5}],
        },
        headers={**PLANNER, "Idempotency-Key": "o-bf3"},
    ).json()
    c = client.post(
        f"/api/v1/orders/{o['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "c-bf3"},
    ).json()
    rel = client.post(
        f"/api/v1/orders/{o['id']}/release",
        json={"version": c["version"]},
        headers={**PLANNER, "Idempotency-Key": "rel-bf3"},
    ).json()
    res = client.post(
        f"/api/v1/orders/{o['id']}/ship",
        json={"version": rel["version"]},
        headers={**PLANNER, "Idempotency-Key": "ship-bf3"},
    )
    assert res.status_code == 422


def test_repeated_line_id_in_ship_request_returns_422(client: TestClient) -> None:
    sku_id, _ = _seed(client, "4", 10)
    o = client.post(
        "/api/v1/orders",
        json={
            "order_number": "ORD-BF4",
            "customer_name": "C",
            "priority": "HIGH",
            "lines": [{"sku_id": sku_id, "requested_qty": 6}],
        },
        headers={**PLANNER, "Idempotency-Key": "o-bf4"},
    ).json()
    c = client.post(
        f"/api/v1/orders/{o['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "c-bf4"},
    ).json()
    rel = client.post(
        f"/api/v1/orders/{o['id']}/release",
        json={"version": c["version"]},
        headers={**PLANNER, "Idempotency-Key": "rel-bf4"},
    ).json()
    lid = rel["lines"][0]["id"]
    res = client.post(
        f"/api/v1/orders/{o['id']}/ship",
        json={
            "version": rel["version"],
            "lines": [{"line_id": lid, "qty": 2}, {"line_id": lid, "qty": 2}],
        },
        headers={**PLANNER, "Idempotency-Key": "ship-bf4"},
    )
    assert res.status_code == 422


def test_partially_shipped_transitions_to_shipped_on_line_reduce(
    client: TestClient, db_session: Session
) -> None:
    sku_id, _ = _seed(client, "5", 10)
    o = client.post(
        "/api/v1/orders",
        json={
            "order_number": "ORD-BF5",
            "customer_name": "C",
            "priority": "HIGH",
            "lines": [{"sku_id": sku_id, "requested_qty": 6}],
        },
        headers={**PLANNER, "Idempotency-Key": "o-bf5"},
    ).json()
    c = client.post(
        f"/api/v1/orders/{o['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "c-bf5"},
    ).json()
    rel = client.post(
        f"/api/v1/orders/{o['id']}/release",
        json={"version": c["version"]},
        headers={**PLANNER, "Idempotency-Key": "rel-bf5"},
    ).json()
    lid = rel["lines"][0]["id"]
    p1 = client.post(
        f"/api/v1/orders/{o['id']}/ship",
        json={"version": rel["version"], "lines": [{"line_id": lid, "qty": 4}]},
        headers={**PLANNER, "Idempotency-Key": "ship-bf5"},
    ).json()
    assert p1["status"] == "PARTIALLY_SHIPPED"
    upd = client.patch(
        f"/api/v1/orders/{o['id']}/lines/{lid}",
        json={"version": p1["version"], "requested_qty": 4},
        headers=PLANNER,
    ).json()
    assert upd["status"] == "SHIPPED"
    assert client.get("/api/v1/exceptions", headers=PLANNER).json() == []
    actions = [a.action for a in db_session.scalars(select(AuditLog))]
    assert "ORDER_STATUS_CHANGE" in actions
