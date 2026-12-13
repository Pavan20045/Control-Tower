from datetime import date, datetime

from sqlalchemy import ColumnElement, and_, delete, or_, select
from sqlalchemy.orm import Session

from app.core.clock import BUSINESS_TIMEZONE, business_date, now_utc
from app.engine.allocation import allocate_sku
from app.engine.atp import compute_atp_buckets
from app.engine.types import (
    LinePlan as EngineLinePlan,
)
from app.engine.types import (
    LocationInput,
    OnHandInput,
    OrderLineInput,
    ReceiptInput,
)
from app.models.catalog import Location
from app.models.orders import (
    ACTIVE_ORDER_STATUSES,
    Allocation,
    LinePlan,
    Order,
    OrderLine,
    OrderStatus,
)
from app.models.supply import InventoryBalance, Receipt, ReceiptStatus
from app.services.exceptions import refresh_exceptions

_AVAILABLE_RECEIPT_STATUSES = (ReceiptStatus.PLANNED, ReceiptStatus.IN_TRANSIT)


def _load_sku_inputs(
    db: Session,
    sku_id: int,
    include_draft_order_id: int | None = None,
    for_update: bool = False,
    at: datetime | None = None,
) -> tuple[
    list[LocationInput],
    list[OnHandInput],
    list[ReceiptInput],
    list[OrderLineInput],
    dict[int, int],
]:
    at = at if at is not None else now_utc()
    locations = list(db.scalars(select(Location)))
    zones = {loc.id: loc.timezone for loc in locations}
    locs = [
        LocationInput(
            location_id=loc.id, code=loc.code, local_today=business_date(at, loc.timezone)
        )
        for loc in locations
    ]
    oh = [
        OnHandInput(sku_id=b.sku_id, location_id=b.location_id, qty=b.on_hand_qty)
        for b in db.scalars(select(InventoryBalance).where(InventoryBalance.sku_id == sku_id))
    ]
    recs = [
        ReceiptInput(
            receipt_id=r.id,
            receipt_code=r.receipt_code,
            sku_id=r.sku_id,
            location_id=r.location_id,
            qty=r.remaining_qty,
            eta_date=business_date(
                r.expected_arrival_time, zones.get(r.location_id, BUSINESS_TIMEZONE)
            ),
            status=r.status.value,
        )
        for r in db.scalars(
            select(Receipt).where(
                Receipt.sku_id == sku_id,
                Receipt.status.in_(_AVAILABLE_RECEIPT_STATUSES),
                Receipt.quantity > Receipt.received_qty,
            )
        )
    ]

    eligible_order: ColumnElement[bool] = Order.status.in_(ACTIVE_ORDER_STATUSES)
    if include_draft_order_id is not None:
        eligible_order = or_(
            eligible_order,
            and_(Order.id == include_draft_order_id, Order.status == OrderStatus.DRAFT),
        )
    stmt = (
        select(OrderLine, Order)
        .join(Order, OrderLine.order_id == Order.id)
        .where(OrderLine.sku_id == sku_id, OrderLine.canceled_at.is_(None), eligible_order)
    )
    if for_update:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    lines: list[OrderLineInput] = []
    line_to_order: dict[int, int] = {}
    for ln, ord_obj in db.execute(stmt).all():
        is_draft = ord_obj.id == include_draft_order_id and ord_obj.status == OrderStatus.DRAFT
        pref = (
            ln.preferred_location_id
            if ln.preferred_location_id is not None
            else ord_obj.preferred_location_id
        )
        lines.append(
            OrderLineInput(
                line_id=ln.id,
                order_id=ord_obj.id,
                order_number=ord_obj.order_number,
                priority=ord_obj.priority.value,
                confirmed_at=ord_obj.confirmed_at,
                sku_id=ln.sku_id,
                open_qty=ln.requested_qty - ln.shipped_qty,
                preferred_location_id=pref,
                is_draft=is_draft,
            )
        )
        line_to_order[ln.id] = ord_obj.id
    return locs, oh, recs, lines, line_to_order


def recompute_skus(db: Session, sku_ids: list[int]) -> None:
    """Recompute line_plans and allocations atomically for the given locked SKUs."""
    locked: set[int] = db.info.get("locked_skus", set())
    unique_skus = sorted(set(sku_ids))
    for sid in unique_skus:
        assert sid in locked, f"SKU {sid} must be locked via lock_skus before recompute_skus"

    db.flush()
    now = now_utc()
    today = business_date(now)
    for sku_id in unique_skus:
        locs, oh, recs, lines, line_to_order = _load_sku_inputs(db, sku_id, for_update=True, at=now)
        plans, allocs = allocate_sku(today, sku_id, locs, oh, recs, lines)

        db.execute(delete(Allocation).where(Allocation.sku_id == sku_id))
        db.execute(delete(LinePlan).where(LinePlan.sku_id == sku_id))

        for p in plans:
            db.add(
                LinePlan(
                    order_id=line_to_order[p.line_id],
                    order_line_id=p.line_id,
                    sku_id=sku_id,
                    planned_location_id=p.planned_location_id,
                    allocated_qty=p.allocated_qty,
                    backordered_qty=p.backordered_qty,
                    promised_ship_date=p.promised_ship_date,
                    promise_reason=p.promise_reason,
                    computed_at=now,
                )
            )
        for a in allocs:
            db.add(
                Allocation(
                    order_id=line_to_order[a.line_id],
                    order_line_id=a.line_id,
                    sku_id=sku_id,
                    location_id=a.location_id,
                    source_type=a.source_type,
                    receipt_id=a.receipt_id,
                    qty=a.qty,
                    available_date=a.available_date,
                )
            )
    db.flush()
    refresh_exceptions(db, unique_skus)


def preview_order(
    db: Session, order: Order, order_lines: list[OrderLine]
) -> dict[int, EngineLinePlan]:
    """Compute in-memory line plans for a DRAFT order without writing to the DB."""
    db.flush()
    now = now_utc()
    today = business_date(now)
    sku_ids = sorted({ln.sku_id for ln in order_lines if ln.canceled_at is None})
    result: dict[int, EngineLinePlan] = {}
    for sku_id in sku_ids:
        locs, oh, recs, lines, _ = _load_sku_inputs(
            db, sku_id, include_draft_order_id=order.id, at=now
        )
        plans, _ = allocate_sku(today, sku_id, locs, oh, recs, lines)
        order_line_ids = {ln.id for ln in order_lines if ln.sku_id == sku_id}
        for p in plans:
            if p.line_id in order_line_ids:
                result[p.line_id] = p
    return result


def get_atp(db: Session, sku_id: int, location_id: int) -> list[tuple[date, int]]:
    """Return time-phased cumulative ATP buckets for (sku_id, location_id)."""
    now = now_utc()
    locs, oh, recs, lines, _ = _load_sku_inputs(db, sku_id, at=now)
    return compute_atp_buckets(business_date(now), sku_id, location_id, locs, oh, recs, lines)
