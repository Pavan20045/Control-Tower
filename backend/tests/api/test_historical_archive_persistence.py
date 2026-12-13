from collections import defaultdict
from datetime import timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core.clock import today_business
from app.core.demo_history import HISTORICAL_ORDER_PREFIX as HISTORY_ORDER_PREFIX
from app.models.audit import AuditLog
from app.models.exceptions import OrderException
from app.models.orders import Allocation, LinePlan, Order, OrderLine, OrderStatus, Shipment
from app.models.supply import InventoryBalance, InventoryTransaction, Receipt, ReceiptEvent
from scripts.seed import seed_database
from scripts.seed_historical_demand import append_historical_demand
from scripts.seed_history_ledger import HISTORY_RECEIPT_PREFIX
from scripts.seed_history_orders import HISTORY_ACTOR


def _operational_snapshot(db: Session) -> tuple[list[tuple[object, ...]], ...]:
    def rows(
        model: type[InventoryBalance | Allocation | LinePlan | OrderException],
    ) -> list[tuple[object, ...]]:
        return [tuple(row) for row in db.execute(select(model.__table__).order_by(model.id))]

    return tuple(rows(model) for model in (InventoryBalance, Allocation, LinePlan, OrderException))


def _check_ledger(db: Session) -> None:
    entries = db.scalars(
        select(InventoryTransaction)
        .where(InventoryTransaction.actor == HISTORY_ACTOR.username)
        .order_by(InventoryTransaction.created_at, InventoryTransaction.id)
    ).all()
    assert entries
    balances: dict[tuple[int, int], int] = defaultdict(int)
    for entry in entries:
        pair = entry.sku_id, entry.location_id
        balances[pair] += entry.delta_qty
        assert 0 <= entry.balance_after == balances[pair]
    assert all(balance == 0 for balance in balances.values())


def test_history_archive_preserves_operational_seed(
    db_session: Session, test_engine: Engine
) -> None:
    seed_database(db_session, test_engine)
    as_of = today_business()
    before = _operational_snapshot(db_session)
    count_before = db_session.scalar(select(func.count(Order.id)))
    assert count_before == 28

    count = append_historical_demand(db_session, as_of=as_of)
    assert 3_000 <= count <= 5_000
    assert db_session.scalar(select(func.count(Order.id))) == count_before + count
    assert _operational_snapshot(db_session) == before
    _check_ledger(db_session)

    with pytest.raises(ValueError, match="already exists"):
        append_historical_demand(db_session, as_of=as_of - timedelta(days=1))
    assert db_session.scalar(select(func.count(Order.id))) == count_before + count
    assert _operational_snapshot(db_session) == before


def test_historical_lifecycle_and_physical_dispatch_agree(
    db_session: Session,
    test_engine: Engine,
) -> None:
    seed_database(db_session, test_engine)
    append_historical_demand(db_session, as_of=today_business(), days=45)
    shipments = db_session.execute(
        select(
            Order,
            OrderLine,
            Shipment,
            func.count(AuditLog.id).over(
                partition_by=Shipment.id,
            ),
        )
        .join(OrderLine, OrderLine.order_id == Order.id)
        .join(Shipment, Shipment.order_line_id == OrderLine.id)
        .join(
            AuditLog,
            (AuditLog.entity_id == Order.id)
            & (AuditLog.entity_type == "order")
            & (AuditLog.action == "ORDER_SHIP")
            & (AuditLog.created_at == Shipment.shipped_at),
        )
        .where(Order.order_number.startswith(HISTORY_ORDER_PREFIX))
    ).all()
    assert shipments
    assert any(order.status == OrderStatus.CANCELED for order, *_ in shipments)
    for order, line, shipment, audit_count in shipments:
        assert order.confirmed_at is not None
        assert order.created_at <= order.confirmed_at < shipment.shipped_at <= order.updated_at
        assert line.shipped_qty == shipment.qty > 0
        assert shipment.location_id == line.preferred_location_id == order.preferred_location_id
        assert audit_count == 1

    assert db_session.scalar(
        select(func.count(Receipt.id)).where(
            Receipt.receipt_code.startswith(HISTORY_RECEIPT_PREFIX),
        )
    ) == db_session.scalar(
        select(func.count(ReceiptEvent.id)).where(ReceiptEvent.actor == HISTORY_ACTOR.username)
    )
