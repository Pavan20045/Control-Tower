"""Persist dated synthetic order lifecycles without touching active allocations."""

from dataclasses import dataclass
from datetime import date, datetime, time

from sqlalchemy.orm import Session

from app.core.auth import Role, User
from app.core.clock import as_utc_naive, warehouse_zone
from app.models.catalog import Location, Sku
from app.models.orders import Order, OrderLine, OrderStatus, Priority, Shipment
from app.services.audit import record_audit
from app.services.order_state import assert_transition
from scripts.historical_demand import HistoricalOrder

HISTORY_ACTOR = User(username="synthetic-demand-seed", role=Role.PLANNER)
HISTORY_REASON = "Synthetic demonstration data"


@dataclass(frozen=True)
class Dispatch:
    line: OrderLine
    sku: Sku
    location: Location
    qty: int


def history_time(day: date, hour: int, minute: int = 0) -> datetime:
    """Return the UTC timestamp of a historical IST calendar event."""
    return as_utc_naive(datetime.combine(day, time(hour, minute), warehouse_zone()))


def _transition(
    db: Session, order: Order, target: OrderStatus, stamp: datetime, action: str
) -> None:
    assert_transition(order.status, target)
    record_audit(
        db,
        HISTORY_ACTOR,
        action,
        "order",
        order.id,
        before_json={"status": order.status.value},
        after_json={"status": target.value},
        reason=HISTORY_REASON,
        occurred_at=stamp,
    )
    order.status = target
    order.updated_at = stamp
    order.version += 1


def _dispatch(
    db: Session,
    order: Order,
    allocations: list[Dispatch],
    stamp: datetime,
    total: int,
) -> None:
    shipped = sum(item.qty for item in allocations)
    status = OrderStatus.SHIPPED if shipped == total else OrderStatus.PARTIALLY_SHIPPED
    assert_transition(order.status, status)
    details = []
    for item in allocations:
        item.line.shipped_qty = item.qty
        item.line.updated_at = stamp
        db.add(
            Shipment(
                order_id=order.id,
                order_line_id=item.line.id,
                location_id=item.location.id,
                qty=item.qty,
                actor=HISTORY_ACTOR.username,
                shipped_at=stamp,
            )
        )
        details.append(
            {
                "sku_code": item.sku.sku_code,
                "product_name": item.sku.name,
                "warehouse_code": item.location.code,
                "warehouse_name": item.location.name,
                "shipped_qty": item.qty,
                "previous_shipped_qty": 0,
                "new_shipped_qty": item.qty,
                "remaining_qty": item.line.requested_qty - item.qty,
            }
        )
    record_audit(
        db,
        HISTORY_ACTOR,
        "ORDER_SHIP",
        "order",
        order.id,
        before_json={
            "order_number": order.order_number,
            "status": order.status.value,
            "shipped_total": 0,
            "remaining_total": total,
        },
        after_json={
            "order_number": order.order_number,
            "status": status.value,
            "shipped_total": shipped,
            "remaining_total": total - shipped,
            "shipment_lines": details,
        },
        reason=HISTORY_REASON,
        occurred_at=stamp,
    )
    order.status = status
    order.updated_at = stamp
    order.version += 1


def _create_order(
    db: Session,
    spec: HistoricalOrder,
    location: Location,
) -> Order:
    created = history_time(spec.day, 9)
    order = Order(
        order_number=spec.number,
        customer_name=spec.customer,
        priority=Priority(spec.priority),
        status=OrderStatus.DRAFT,
        preferred_location_id=location.id,
        requested_ship_date=spec.day,
        created_at=created,
        updated_at=created,
        version=1,
    )
    db.add(order)
    db.flush()
    record_audit(
        db,
        HISTORY_ACTOR,
        "ORDER_CREATE",
        "order",
        order.id,
        after_json={"order_number": order.order_number, "status": OrderStatus.DRAFT.value},
        reason=HISTORY_REASON,
        occurred_at=created,
    )
    return order


def persist_history_order(
    db: Session,
    spec: HistoricalOrder,
    skus: dict[str, Sku],
    location: Location,
) -> tuple[Order, list[Dispatch]]:
    """Persist an archive order and return its actual inventory dispatches."""
    order = _create_order(db, spec, location)
    lines = [
        OrderLine(
            order_id=order.id,
            sku_id=skus[line.sku_code].id,
            preferred_location_id=location.id,
            requested_qty=line.requested_qty,
            shipped_qty=0,
            created_at=order.created_at,
            updated_at=order.created_at,
        )
        for line in spec.lines
    ]
    db.add_all(lines)
    if OrderStatus(spec.status) == OrderStatus.DRAFT:
        return order, []
    db.flush()
    confirmed = history_time(spec.day, 9, 15)
    _transition(db, order, OrderStatus.CONFIRMED, confirmed, "ORDER_CONFIRM")
    order.confirmed_at = confirmed
    dispatches = [
        Dispatch(line, skus[entry.sku_code], location, entry.shipped_qty)
        for line, entry in zip(lines, spec.lines, strict=True)
        if entry.shipped_qty
    ]
    if dispatches:
        _transition(db, order, OrderStatus.FULFILLING, history_time(spec.day, 10), "ORDER_RELEASE")
        _dispatch(
            db,
            order,
            dispatches,
            history_time(spec.day, 15),
            sum(line.requested_qty for line in lines),
        )
    if OrderStatus(spec.status) == OrderStatus.CANCELED:
        canceled = history_time(spec.day, 17)
        _transition(db, order, OrderStatus.CANCELED, canceled, "ORDER_CANCEL")
        order.canceled_at = canceled
        order.cancel_reason = HISTORY_REASON
    return order, dispatches
