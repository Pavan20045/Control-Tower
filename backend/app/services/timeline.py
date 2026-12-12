from datetime import date
from enum import Enum

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import BUSINESS_TIMEZONE, business_date, now_utc
from app.core.errors import NotFoundError
from app.models.catalog import Location, Sku
from app.models.orders import Allocation, LinePlan, Order, OrderLine, OrderStatus
from app.models.supply import InventoryBalance, Receipt, ReceiptStatus


class TimelineKind(str, Enum):
    ON_HAND = "ON_HAND"
    RECEIPT = "RECEIPT"
    ALLOCATION = "ALLOCATION"
    BACKORDER = "BACKORDER"


class TimelineEvent(BaseModel):
    date: date | None
    kind: TimelineKind
    location_id: int | None
    qty: int
    reference: str
    status: str
    running_balance: int


def get_sku_timeline(
    db: Session, sku_id: int, location_ids: list[int] | None = None
) -> list[TimelineEvent]:
    """Build read-only chronological supply/demand timeline for a SKU."""
    if not db.get(Sku, sku_id):
        raise NotFoundError(f"SKU {sku_id} not found")

    now = now_utc()
    zones = {loc.id: loc.timezone for loc in db.scalars(select(Location))}
    loc_filter = set(location_ids) if location_ids else None
    raw_events: list[tuple[int, date | None, int, int, TimelineEvent]] = []

    # 1. On-hand
    for bal in db.scalars(select(InventoryBalance).where(InventoryBalance.sku_id == sku_id)):
        today = business_date(now, zones.get(bal.location_id, BUSINESS_TIMEZONE))
        if loc_filter is not None and bal.location_id not in loc_filter:
            continue
        raw_events.append(
            (
                0,
                today,
                0,
                bal.id,
                TimelineEvent(
                    date=today,
                    kind=TimelineKind.ON_HAND,
                    location_id=bal.location_id,
                    qty=bal.on_hand_qty,
                    reference="ON_HAND",
                    status="AVAILABLE",
                    running_balance=0,
                ),
            )
        )

    # 2. Receipts (PLANNED, IN_TRANSIT, CANCELED)
    for rec in db.scalars(select(Receipt).where(Receipt.sku_id == sku_id)):
        if loc_filter is not None and rec.location_id not in loc_filter:
            continue
        if rec.status == ReceiptStatus.RECEIVED:
            continue
        zone = zones.get(rec.location_id, BUSINESS_TIMEZONE)
        ev_date = max(business_date(rec.expected_arrival_time, zone), business_date(now, zone))
        counted_qty = 0 if rec.status == ReceiptStatus.CANCELED else rec.quantity
        raw_events.append(
            (
                0,
                ev_date,
                1,
                rec.id,
                TimelineEvent(
                    date=ev_date,
                    kind=TimelineKind.RECEIPT,
                    location_id=rec.location_id,
                    qty=counted_qty,
                    reference=rec.receipt_code,
                    status=rec.status.value,
                    running_balance=0,
                ),
            )
        )

    # 3. Allocations
    alloc_rows = db.execute(
        select(Allocation, Order)
        .join(Order, Allocation.order_id == Order.id)
        .where(Allocation.sku_id == sku_id)
    ).all()
    for alloc, ord_obj in alloc_rows:
        if loc_filter is not None and alloc.location_id not in loc_filter:
            continue
        raw_events.append(
            (
                0,
                alloc.available_date,
                2,
                alloc.id,
                TimelineEvent(
                    date=alloc.available_date,
                    kind=TimelineKind.ALLOCATION,
                    location_id=alloc.location_id,
                    qty=-alloc.qty,
                    reference=ord_obj.order_number,
                    status=ord_obj.status.value,
                    running_balance=0,
                ),
            )
        )

    # 4. Backorders (no date, come last, do not change running_balance)
    bo_rows = db.execute(
        select(LinePlan, Order, OrderLine)
        .join(Order, LinePlan.order_id == Order.id)
        .join(OrderLine, LinePlan.order_line_id == OrderLine.id)
        .where(
            LinePlan.sku_id == sku_id,
            LinePlan.backordered_qty > 0,
            Order.status.in_(
                [OrderStatus.CONFIRMED, OrderStatus.FULFILLING, OrderStatus.PARTIALLY_SHIPPED]
            ),
        )
    ).all()
    for lp, ord_obj, _ in bo_rows:
        if loc_filter is not None and lp.planned_location_id not in loc_filter:
            continue
        raw_events.append(
            (
                1,
                None,
                3,
                lp.id,
                TimelineEvent(
                    date=None,
                    kind=TimelineKind.BACKORDER,
                    location_id=lp.planned_location_id,
                    qty=-lp.backordered_qty,
                    reference=ord_obj.order_number,
                    status=ord_obj.status.value,
                    running_balance=0,
                ),
            )
        )

    raw_events.sort(key=lambda x: (x[0], x[1] or date.max, x[2], x[3]))

    balances: dict[int | None, int] = {}
    result: list[TimelineEvent] = []
    for _, _, _, _, ev in raw_events:
        if ev.kind != TimelineKind.BACKORDER:
            balances[ev.location_id] = balances.get(ev.location_id, 0) + ev.qty
        ev.running_balance = balances.get(ev.location_id, 0)
        result.append(ev)
    return result
