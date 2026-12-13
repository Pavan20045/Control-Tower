from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.clock import business_midnight_utc
from app.models.catalog import Location, Sku
from app.models.exceptions import OrderException
from app.models.orders import Allocation, LinePlan, Order, OrderLine, Shipment
from app.models.supply import InventoryBalance, InventoryTransaction, Receipt, ReceiptEvent
from app.repositories.receipt_evidence import is_receiving_event


def read_catalog(db: Session) -> tuple[dict[int, Location], dict[int, Sku]]:
    return (
        {loc.id: loc for loc in db.scalars(select(Location).order_by(Location.code))},
        {sku.id: sku for sku in db.scalars(select(Sku).order_by(Sku.sku_code))},
    )


def read_line_records(db: Session) -> list[tuple[Order, OrderLine, LinePlan | None]]:
    stmt = (
        select(Order, OrderLine, LinePlan)
        .join(OrderLine, OrderLine.order_id == Order.id)
        .outerjoin(LinePlan, LinePlan.order_line_id == OrderLine.id)
    )
    return [(order, line, plan) for order, line, plan in db.execute(stmt)]


def read_allocation_locations(db: Session) -> list[tuple[int, int]]:
    stmt = select(Allocation.order_line_id, Allocation.location_id).where(Allocation.qty > 0)
    return [(line_id, location) for line_id, location in db.execute(stmt)]


def read_open_issues(db: Session) -> list[OrderException]:
    return list(db.scalars(select(OrderException).where(OrderException.resolved_at.is_(None))))


def read_balances(db: Session) -> list[InventoryBalance]:
    return list(db.scalars(select(InventoryBalance)))


def read_receipts(db: Session) -> list[Receipt]:
    return list(db.scalars(select(Receipt).order_by(Receipt.expected_arrival_time, Receipt.id)))


def read_movements(db: Session) -> tuple[list[Shipment], list[InventoryTransaction]]:
    return list(db.scalars(select(Shipment))), list(db.scalars(select(InventoryTransaction)))


def read_receipt_records(
    db: Session, location_id: int | None
) -> list[tuple[Receipt, Location, Sku]]:
    stmt = (
        select(Receipt, Location, Sku)
        .join(Location, Location.id == Receipt.location_id)
        .join(Sku, Sku.id == Receipt.sku_id)
    )
    if location_id is not None:
        stmt = stmt.where(Receipt.location_id == location_id)
    return [
        (receipt, location, sku) for receipt, location, sku in db.execute(stmt.order_by(Receipt.id))
    ]


def location_exists(db: Session, location_id: int) -> bool:
    return db.get(Location, location_id) is not None


def read_period_receiving(
    db: Session, location_id: int | None, start: date, end: date
) -> dict[int, tuple[int, datetime]]:
    """Aggregate only the receipt credits posted in the selected reporting window."""
    stmt = (
        select(
            ReceiptEvent.receipt_id,
            func.sum(ReceiptEvent.quantity_received),
            func.max(ReceiptEvent.created_at),
        )
        .join(Receipt, Receipt.id == ReceiptEvent.receipt_id)
        .where(
            is_receiving_event(),
            ReceiptEvent.created_at >= business_midnight_utc(start),
            ReceiptEvent.created_at < business_midnight_utc(end + timedelta(days=1)),
        )
        .group_by(ReceiptEvent.receipt_id)
    )
    if location_id is not None:
        stmt = stmt.where(Receipt.location_id == location_id)
    return {receipt_id: (int(qty), happened) for receipt_id, qty, happened in db.execute(stmt)}
