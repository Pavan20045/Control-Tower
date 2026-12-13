from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.main import app
from app.models.audit import AuditLog
from app.models.idempotency import IdempotencyKey
from app.models.orders import Shipment
from app.models.supply import InventoryBalance, InventoryTransaction
from app.repositories.idempotency import IdempotencyRepository

PLANNER = {"Authorization": "Bearer planner-token"}
KEY = "same-operational-request"


def _post(client: TestClient, path: str, payload: dict[str, Any], key: str) -> dict[str, Any]:
    result = client.post(
        "/api/v1" + path, json=payload, headers={**PLANNER, "Idempotency-Key": key}
    )
    assert result.status_code in (200, 201), result.text
    return dict(result.json())


def _catalog(client: TestClient) -> tuple[int, int]:
    sku = _post(client, "/skus", {"sku_code": "IDEM-S", "name": "Replay test"}, "new-sku")
    loc = _post(client, "/locations", {"code": "IDEM-L", "name": "Replay test"}, "new-loc")
    return sku["id"], loc["id"]


def _receipt(client: TestClient, sku: int, loc: int) -> tuple[int, int]:
    rec = _post(
        client,
        "/receipts",
        {
            "receipt_code": "IDEM-R",
            "sku_id": sku,
            "location_id": loc,
            "quantity": 7,
            "expected_arrival_time": "2026-12-10T10:00:00Z",
        },
        "new-receipt",
    )
    return rec["id"], rec["version"]


def _shipment(client: TestClient, sku: int, loc: int) -> tuple[int, int]:
    _post(
        client,
        "/inventory/adjust",
        {"sku_id": sku, "location_id": loc, "delta_qty": 10, "reason": "test", "version": 0},
        "opening-stock",
    )
    order = _post(
        client,
        "/orders",
        {
            "order_number": "IDEM-O",
            "customer_name": "Replay test",
            "priority": "MED",
            "lines": [{"sku_id": sku, "requested_qty": 4}],
        },
        "new-order",
    )
    root = f"/orders/{order['id']}"
    order = _post(client, root + "/confirm", {"version": order["version"]}, "confirm")
    order = _post(client, root + "/release", {"version": order["version"]}, "release")
    return order["id"], order["version"]


def _operation(
    client: TestClient, sku: int, loc: int, kind: str
) -> tuple[str, dict[str, Any], int]:
    if kind == "adjustment":
        return (
            "/inventory/adjust",
            {"sku_id": sku, "location_id": loc, "delta_qty": 7, "reason": "test", "version": 0},
            0,
        )
    if kind == "receipt":
        entity, version = _receipt(client, sku, loc)
        return f"/receipts/{entity}/receive", {"version": version}, entity
    entity, version = _shipment(client, sku, loc)
    return f"/orders/{entity}/ship", {"version": version}, entity


def _sync_lookup_misses(monkeypatch: pytest.MonkeyPatch, path: str) -> None:
    gate = Barrier(2)
    original = IdempotencyRepository.get

    def get(repo: IdempotencyRepository, key: str, endpoint: str) -> IdempotencyKey | None:
        existing = original(repo, key, endpoint)
        if key == KEY and endpoint == "POST " + path and existing is None:
            gate.wait(timeout=15)
        return existing

    monkeypatch.setattr(IdempotencyRepository, "get", get)


def _verify_rows(db: Session, path: str, sku: int, loc: int, entity: int, kind: str) -> None:
    balance = db.scalar(
        select(InventoryBalance.on_hand_qty).where(
            InventoryBalance.sku_id == sku, InventoryBalance.location_id == loc
        )
    )
    movements = db.scalars(
        select(InventoryTransaction.delta_qty)
        .where(InventoryTransaction.sku_id == sku, InventoryTransaction.location_id == loc)
        .order_by(InventoryTransaction.id)
    ).all()
    ids = (
        select(func.count())
        .select_from(IdempotencyKey)
        .where(IdempotencyKey.endpoint == "POST " + path)
    )
    assert db.scalar(ids) == 1
    action = {
        "receipt": "RECEIPT_RECEIVE",
        "shipment": "ORDER_SHIP",
        "adjustment": "INVENTORY_ADJUST",
    }[kind]
    audit_entity = entity
    if kind == "adjustment":
        balance_id = db.scalar(
            select(InventoryBalance.id).where(
                InventoryBalance.sku_id == sku, InventoryBalance.location_id == loc
            )
        )
        assert balance_id is not None
        audit_entity = balance_id
    audit = (
        select(func.count())
        .select_from(AuditLog)
        .where(AuditLog.entity_id == audit_entity, AuditLog.action == action)
    )
    assert db.scalar(audit) == 1
    if kind in ("receipt", "adjustment"):
        assert balance == 7
        assert movements == [7]
    else:
        assert balance == 6
        assert movements == [10, -4]
        assert db.scalars(select(Shipment.qty).where(Shipment.order_id == entity)).all() == [4]


@pytest.mark.parametrize("kind", ["receipt", "shipment", "adjustment"])
def test_identical_concurrent_operational_posts_replay(
    test_engine: Engine, db_session: Session, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    def session() -> Generator[Session, None, None]:
        with Session(test_engine) as db:
            yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, session)
    with TestClient(app) as client:
        sku, loc = _catalog(client)
        route, body, entity = _operation(client, sku, loc, kind)
        path = "/api/v1" + route
        if kind == "receipt":
            # A previously received receipt intentionally replays even with a new key.
            # Verify version conflict while the receipt is still in its planned state.
            stale = client.post(
                path,
                json={**body, "version": body["version"] + 1},
                headers={**PLANNER, "Idempotency-Key": "planned-stale"},
            )
            assert stale.status_code == 409
    _sync_lookup_misses(monkeypatch, path)

    def send() -> dict[str, Any]:
        with TestClient(app) as caller:
            return _post(caller, route, body, KEY)

    with ThreadPoolExecutor(max_workers=2) as workers:
        a, b = workers.submit(send), workers.submit(send)
        assert a.result(timeout=22) == b.result(timeout=22)

    with TestClient(app) as client:
        conflicting = client.post(
            path,
            json={**body, "version": body["version"] + 1},
            headers={**PLANNER, "Idempotency-Key": KEY},
        )
        assert conflicting.status_code == 422
        if kind != "receipt":
            stale = client.post(
                path, json=body, headers={**PLANNER, "Idempotency-Key": "fresh-key"}
            )
            assert stale.status_code == 409
    _verify_rows(db_session, path, sku, loc, entity, kind)
