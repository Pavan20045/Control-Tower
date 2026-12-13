from collections import Counter
from datetime import datetime

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.models.catalog import Location, Sku
from app.models.orders import Order, OrderLine, OrderStatus, Priority
from app.models.supply import Receipt, ReceiptStatus
from app.services.planning import _load_sku_inputs

STAMP = datetime(2026, 7, 1)


def _seed_orders(db: Session, sku_id: int) -> tuple[int, int]:
    statuses = [OrderStatus.SHIPPED] * 80 + [OrderStatus.CANCELED] * 40
    statuses += [OrderStatus.DRAFT, OrderStatus.DRAFT, OrderStatus.CONFIRMED]
    orders = [
        Order(
            order_number=f"PLAN-{i:03}",
            customer_name="Fixture",
            priority=Priority.MED,
            status=status,
            confirmed_at=STAMP,
        )
        for i, status in enumerate(statuses)
    ]
    db.add_all(orders)
    db.flush()
    db.add_all(OrderLine(order_id=order.id, sku_id=sku_id, requested_qty=3) for order in orders)
    return orders[-3].id, orders[-1].id


def _seed_receipts(db: Session, sku_id: int, location_id: int) -> None:
    statuses = [ReceiptStatus.RECEIVED] * 80 + [ReceiptStatus.CANCELED] * 40
    statuses += [ReceiptStatus.PLANNED, ReceiptStatus.IN_TRANSIT]
    db.add_all(
        Receipt(
            receipt_code=f"PLAN-R-{i:03}",
            sku_id=sku_id,
            location_id=location_id,
            quantity=4,
            status=status,
            expected_arrival_time=STAMP,
            original_expected_arrival_time=STAMP,
        )
        for i, status in enumerate(statuses)
    )


def test_planning_fetches_only_operational_inputs_and_explicit_preview(db_session: Session) -> None:
    sku = Sku(sku_code="PLAN-SKU", name="Fixture")
    site = Location(code="PLAN-LOC", name="Fixture")
    db_session.add_all([sku, site])
    db_session.flush()
    sku_id = sku.id
    draft, confirmed = _seed_orders(db_session, sku_id)
    _seed_receipts(db_session, sku_id, site.id)
    db_session.commit()
    db_session.expunge_all()

    loaded: Counter[type[object]] = Counter()

    def track_load(_session: Session, instance: object) -> None:
        loaded[type(instance)] += 1

    event.listen(db_session, "loaded_as_persistent", track_load)
    try:
        _, _, receipts, lines, _ = _load_sku_inputs(db_session, sku_id, for_update=True, at=STAMP)
        assert {receipt.status for receipt in receipts} == {"PLANNED", "IN_TRANSIT"}
        assert loaded[Receipt] == 2
        assert loaded[Order] == loaded[OrderLine] == 1
        assert [(line.order_id, line.is_draft) for line in lines] == [(confirmed, False)]
        _, _, _, preview, _ = _load_sku_inputs(
            db_session, sku_id, include_draft_order_id=draft, at=STAMP
        )
        assert {(line.order_id, line.is_draft) for line in preview} == {
            (confirmed, False),
            (draft, True),
        }
    finally:
        event.remove(db_session, "loaded_as_persistent", track_load)
