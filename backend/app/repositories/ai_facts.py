from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engine.types import SourceType
from app.models.catalog import Location, Sku
from app.models.exceptions import OrderException
from app.models.orders import Allocation, LinePlan, Order, OrderLine, OrderStatus, Shipment
from app.models.supply import InventoryBalance, Receipt, ReceiptStatus

ACTIVE_STATUSES = (
    OrderStatus.CONFIRMED,
    OrderStatus.FULFILLING,
    OrderStatus.PARTIALLY_SHIPPED,
)


def summary_lines(db: Session, order_id: int) -> list[OrderLine]:
    return list(
        db.scalars(
            select(OrderLine).where(OrderLine.order_id == order_id, OrderLine.canceled_at.is_(None))
        )
    )


def find_order(db: Session, order_id: int) -> Order | None:
    return db.get(Order, order_id)


def find_sku(db: Session, sku_id: int) -> Sku | None:
    return db.get(Sku, sku_id)


def find_location(db: Session, location_id: int) -> Location | None:
    return db.get(Location, location_id)


def find_receipt(db: Session, receipt_id: int) -> Receipt | None:
    return db.get(Receipt, receipt_id)


def summary_catalog(db: Session, sku_ids: set[int]) -> tuple[dict[int, Sku], dict[int, Location]]:
    skus = {s.id: s for s in db.scalars(select(Sku).where(Sku.id.in_(sku_ids)))} if sku_ids else {}
    locs = {loc.id: loc for loc in db.scalars(select(Location))}
    return skus, locs


def summary_plans(db: Session, order_id: int) -> dict[int, LinePlan]:
    return {
        p.order_line_id: p
        for p in db.scalars(select(LinePlan).where(LinePlan.order_id == order_id))
    }


def summary_allocations(db: Session, order_id: int) -> list[Allocation]:
    return list(db.scalars(select(Allocation).where(Allocation.order_id == order_id)))


def summary_receipts(db: Session, sku_ids: set[int]) -> list[Receipt]:
    return (
        list(
            db.scalars(
                select(Receipt).where(
                    Receipt.sku_id.in_(sku_ids),
                    Receipt.status.in_(
                        [ReceiptStatus.PLANNED, ReceiptStatus.IN_TRANSIT, ReceiptStatus.CANCELED]
                    ),
                )
            )
        )
        if sku_ids
        else []
    )


def competing_records(
    db: Session, order_id: int, sku_ids: set[int]
) -> list[tuple[OrderLine, Order, LinePlan | None]]:
    if not sku_ids:
        return []
    rows = db.execute(
        select(OrderLine, Order, LinePlan)
        .join(Order, Order.id == OrderLine.order_id)
        .outerjoin(LinePlan, LinePlan.order_line_id == OrderLine.id)
        .where(
            OrderLine.sku_id.in_(sku_ids),
            OrderLine.order_id != order_id,
            OrderLine.canceled_at.is_(None),
            Order.status.in_(ACTIVE_STATUSES),
        )
        .order_by(Order.priority, Order.confirmed_at, Order.order_number)
        .limit(15)
    )
    return [(line, order, plan) for line, order, plan in rows]


def balances_for(db: Session, sku_ids: Iterable[int]) -> list[InventoryBalance]:
    return list(db.scalars(select(InventoryBalance).where(InventoryBalance.sku_id.in_(sku_ids))))


def on_hand_allocations(db: Session, sku_ids: set[int]) -> list[Allocation]:
    return list(
        db.scalars(
            select(Allocation).where(
                Allocation.sku_id.in_(sku_ids),
                Allocation.source_type == SourceType.ON_HAND,
            )
        )
    )


def open_exceptions(db: Session, order_id: int, *, ordered: bool = False) -> list[OrderException]:
    stmt = select(OrderException).where(
        OrderException.order_id == order_id, OrderException.resolved_at.is_(None)
    )
    if ordered:
        stmt = stmt.order_by(OrderException.id)
    return list(db.scalars(stmt))


def all_order_lines(db: Session, order_id: int) -> list[OrderLine]:
    return list(
        db.scalars(select(OrderLine).where(OrderLine.order_id == order_id).order_by(OrderLine.id))
    )


def order_shipments(db: Session, order_id: int) -> list[Shipment]:
    return list(
        db.scalars(
            select(Shipment)
            .where(Shipment.order_id == order_id)
            .order_by(Shipment.shipped_at, Shipment.id)
        )
    )


def line_plan(db: Session, line_id: int) -> LinePlan | None:
    return db.scalar(select(LinePlan).where(LinePlan.order_line_id == line_id))


def line_allocations(db: Session, line_id: int) -> list[Allocation]:
    return list(
        db.scalars(
            select(Allocation)
            .where(Allocation.order_line_id == line_id)
            .order_by(Allocation.available_date, Allocation.id)
        )
    )


def shortage_lines(db: Session, sku_id: int | None) -> list[tuple[LinePlan, OrderLine, Order, Sku]]:
    stmt = (
        select(LinePlan, OrderLine, Order, Sku)
        .join(OrderLine, LinePlan.order_line_id == OrderLine.id)
        .join(Order, OrderLine.order_id == Order.id)
        .join(Sku, OrderLine.sku_id == Sku.id)
        .where(LinePlan.backordered_qty > 0, Order.status.in_(ACTIVE_STATUSES))
    )
    if sku_id is not None:
        stmt = stmt.where(Sku.id == sku_id)
    return [(plan, line, order, sku) for plan, line, order, sku in db.execute(stmt)]


def line_exception_types(db: Session, line_ids: set[int]) -> list[str]:
    stmt = select(OrderException).where(
        OrderException.resolved_at.is_(None), OrderException.order_line_id.in_(line_ids)
    )
    return sorted({exc.exception_type.value for exc in db.scalars(stmt)})


def open_receipts(db: Session, sku_id: int) -> list[Receipt]:
    stmt = select(Receipt).where(
        Receipt.sku_id == sku_id,
        Receipt.status.in_([ReceiptStatus.PLANNED, ReceiptStatus.IN_TRANSIT]),
    )
    return list(db.scalars(stmt))


def sku_allocations_at(db: Session, sku_id: int, location_id: int) -> list[Allocation]:
    stmt = (
        select(Allocation)
        .join(OrderLine, Allocation.order_line_id == OrderLine.id)
        .where(OrderLine.sku_id == sku_id, Allocation.location_id == location_id)
    )
    return list(db.scalars(stmt))


def lower_priority_allocation(db: Session, sku_id: int) -> Allocation | None:
    return db.scalar(
        select(Allocation)
        .join(OrderLine, Allocation.order_line_id == OrderLine.id)
        .join(Order, OrderLine.order_id == Order.id)
        .where(OrderLine.sku_id == sku_id, Order.priority != "HIGH")
    )
