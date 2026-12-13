"""Database reads used by the dispatch queue, supervision, and shipment history."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session

from app.engine.types import SourceType
from app.models.audit import AuditLog
from app.models.catalog import Location, Sku
from app.models.orders import (
    Allocation,
    LinePlan,
    Order,
    OrderLine,
    OrderStatus,
    Priority,
    Shipment,
)
from app.models.supply import InventoryBalance
from app.schemas.outbound import OutboundProgress

_DISPATCH_ORDER_STATUSES = (
    OrderStatus.CONFIRMED,
    OrderStatus.FULFILLING,
    OrderStatus.PARTIALLY_SHIPPED,
    OrderStatus.SHIPPED,
)
_SHIP_AUDIT_ACTIONS = ("ORDER_SHIP", "ACTION_SPLIT_SHIPMENT")
ShipmentRow = tuple[Shipment, Order, OrderLine, Sku, Location]
DispatchLine = tuple[Order, OrderLine, Sku, LinePlan | None]
ShipmentAuditIndex = dict[tuple[int, datetime, str], list[AuditLog]]


def read_dispatchable_stock(
    db: Session,
) -> tuple[dict[int, list[Allocation]], dict[tuple[int, int], int]]:
    """Read persisted on-hand holds alongside physical inventory; never consider ETA stock."""
    allocations: dict[int, list[Allocation]] = defaultdict(list)
    physical: dict[tuple[int, int], int] = {}
    records = db.execute(
        select(Allocation, InventoryBalance.on_hand_qty)
        .join(OrderLine, OrderLine.id == Allocation.order_line_id)
        .join(Order, Order.id == Allocation.order_id)
        .outerjoin(
            InventoryBalance,
            and_(
                InventoryBalance.sku_id == Allocation.sku_id,
                InventoryBalance.location_id == Allocation.location_id,
            ),
        )
        .where(
            Allocation.source_type == SourceType.ON_HAND,
            Allocation.qty > 0,
            OrderLine.canceled_at.is_(None),
            Order.status.in_(_DISPATCH_ORDER_STATUSES[:-1]),
        )
        .order_by(Allocation.available_date, Allocation.id)
    )
    for allocation, on_hand in records:
        allocations[allocation.order_line_id].append(allocation)
        physical[(allocation.sku_id, allocation.location_id)] = max(0, on_hand or 0)
    return allocations, physical


def read_dispatchable_lines(db: Session) -> Sequence[DispatchLine]:
    """Return active demand and its persisted plans, including completed shipments."""
    return (
        db.execute(
            select(Order, OrderLine, Sku, LinePlan)
            .join(OrderLine, OrderLine.order_id == Order.id)
            .join(Sku, Sku.id == OrderLine.sku_id)
            .outerjoin(LinePlan, LinePlan.order_line_id == OrderLine.id)
            .where(Order.status.in_(_DISPATCH_ORDER_STATUSES), OrderLine.canceled_at.is_(None))
        )
        .tuples()
        .all()
    )


def read_dispatch_locations(db: Session) -> dict[int, Location]:
    """Index locations once for readable dispatch rows."""
    return {location.id: location for location in db.scalars(select(Location))}


def shipment_order_ids(db: Session, location_id: int) -> set[int]:
    """Find orders with actual recorded shipments from this warehouse."""
    return set(db.scalars(select(Shipment.order_id).where(Shipment.location_id == location_id)))


def shipment_rows_query(
    *,
    q: str | None,
    location_id: int | None,
    sku_id: int | None,
    priority: Priority | None,
    progress: OutboundProgress | None,
    order_id: int | None,
    from_utc: datetime | None,
    until_utc: datetime | None,
) -> Select[Shipment, Order, OrderLine, Sku, Location]:
    """Find recorded shipments and their joined order, SKU, and warehouse."""
    stmt = (
        select(Shipment, Order, OrderLine, Sku, Location)
        .join(Order, Order.id == Shipment.order_id)
        .join(OrderLine, OrderLine.id == Shipment.order_line_id)
        .join(Sku, Sku.id == OrderLine.sku_id)
        .join(Location, Location.id == Shipment.location_id)
    )
    if q and (term := q.strip()):
        stmt = stmt.where(
            or_(
                Order.order_number.icontains(term, autoescape=True),
                Order.customer_name.icontains(term, autoescape=True),
                Sku.sku_code.icontains(term, autoescape=True),
                Sku.name.icontains(term, autoescape=True),
            )
        )
    if location_id is not None:
        stmt = stmt.where(Shipment.location_id == location_id)
    if sku_id is not None:
        stmt = stmt.where(OrderLine.sku_id == sku_id)
    if priority is not None:
        stmt = stmt.where(Order.priority == priority)
    if order_id is not None:
        stmt = stmt.where(Shipment.order_id == order_id)
    if progress == OutboundProgress.SHIPPED:
        stmt = stmt.where(Order.status == OrderStatus.SHIPPED)
    elif progress == OutboundProgress.PARTIALLY_SHIPPED:
        stmt = stmt.where(Order.status != OrderStatus.SHIPPED)
    if from_utc is not None:
        stmt = stmt.where(Shipment.shipped_at >= from_utc)
    if until_utc is not None:
        stmt = stmt.where(Shipment.shipped_at < until_utc)
    return stmt


def read_shipment_rows(
    db: Session, stmt: Select[Shipment, Order, OrderLine, Sku, Location], page: int, page_size: int
) -> tuple[int, Sequence[ShipmentRow]]:
    """Count matching history and page it by timestamp and record ID."""
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = (
        db.execute(
            stmt.order_by(Shipment.shipped_at.desc(), Shipment.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .tuples()
        .all()
    )
    return total, rows


def read_shipment_audit(db: Session, rows: Sequence[ShipmentRow]) -> ShipmentAuditIndex:
    """Fetch audit candidates for this page; attribution stays in the service."""
    audit: dict[tuple[int, datetime, str], list[AuditLog]] = defaultdict(list)
    if rows:
        order_ids = {row[0].order_id for row in rows}
        instants = {row[0].shipped_at for row in rows}
        for event in db.scalars(
            select(AuditLog).where(
                AuditLog.entity_type == "order",
                AuditLog.entity_id.in_(order_ids),
                AuditLog.created_at.in_(instants),
                AuditLog.action.in_(_SHIP_AUDIT_ACTIONS),
            )
        ):
            audit[(event.entity_id, event.created_at, event.actor)].append(event)

    return audit
