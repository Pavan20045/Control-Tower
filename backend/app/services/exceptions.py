from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import BUSINESS_TIMEZONE, business_date, now_utc
from app.engine.types import SourceType
from app.models.catalog import Location
from app.models.exceptions import ExceptionType, OrderException, Severity
from app.models.orders import Allocation, LinePlan, Order, OrderLine, OrderStatus, Priority
from app.models.supply import Receipt

_ACTIVE_ORDER_STATUSES = frozenset(
    {OrderStatus.CONFIRMED, OrderStatus.FULFILLING, OrderStatus.PARTIALLY_SHIPPED}
)
_TYPE_BASE: dict[ExceptionType, int] = {
    ExceptionType.CANCELED_RECEIPT: 40,
    ExceptionType.BACKORDER: 30,
    ExceptionType.LATE_PROMISE: 25,
    ExceptionType.DELAYED_RECEIPT: 20,
    ExceptionType.HIGH_PRIORITY_SHORTAGE: 15,
}
_PRIORITY_BONUS: dict[Priority, int] = {
    Priority.HIGH: 30,
    Priority.MED: 15,
    Priority.LOW: 0,
}


def compute_severity(risk_score: int) -> Severity:
    if risk_score >= 70:
        return Severity.CRITICAL
    if risk_score >= 50:
        return Severity.HIGH
    if risk_score >= 30:
        return Severity.MEDIUM
    return Severity.LOW


def _compute_risk(
    exc_type: ExceptionType,
    priority: Priority,
    requested_date: date | None,
    effective_promise: date | None,
) -> int:
    score = _TYPE_BASE[exc_type] + _PRIORITY_BONUS[priority]
    if exc_type in (ExceptionType.LATE_PROMISE, ExceptionType.BACKORDER) and requested_date:
        if effective_promise is None:
            score += 30
        else:
            days_late = max(0, (effective_promise - requested_date).days)
            score += min(30, days_late)
    return score


def _build_message(exc_type: ExceptionType, backordered_qty: int = 0) -> str:
    if exc_type == ExceptionType.LATE_PROMISE:
        return "Promised ship date is later than requested ship date."
    if exc_type == ExceptionType.BACKORDER:
        return f"Line has {backordered_qty} units backordered."
    if exc_type == ExceptionType.DELAYED_RECEIPT:
        return "Line relies on a delayed or overdue inbound receipt."
    if exc_type == ExceptionType.CANCELED_RECEIPT:
        return "Line was impacted by a canceled inbound receipt."
    return "High-priority order has insufficient on-hand inventory."


def _upsert_exception(
    db: Session,
    existing: dict[tuple[int, ExceptionType], OrderException],
    order_id: int,
    line_id: int,
    sku_id: int,
    exc_type: ExceptionType,
    risk_score: int,
    message: str,
    now: datetime,
) -> None:
    key = (line_id, exc_type)
    rec = existing.get(key)
    sev = compute_severity(risk_score)
    if rec is None:
        rec = OrderException(
            order_id=order_id,
            order_line_id=line_id,
            sku_id=sku_id,
            exception_type=exc_type,
            severity=sev,
            risk_score=risk_score,
            message=message,
            first_detected_at=now,
            resolved_at=None,
        )
        db.add(rec)
        existing[key] = rec
    elif rec.resolved_at is not None:
        rec.resolved_at = None
        rec.first_detected_at = now
        rec.severity = sev
        rec.risk_score = risk_score
        rec.message = message
    else:
        rec.severity = sev
        rec.risk_score = risk_score
        rec.message = message


def refresh_exceptions(db: Session, sku_ids: list[int]) -> None:
    """Derive and upsert/resolve exceptions for all lines of the given SKUs."""
    unique_skus = sorted(set(sku_ids))
    if not unique_skus:
        return

    now = now_utc()
    zones = {loc.id: loc.timezone for loc in db.scalars(select(Location))}

    existing_rows = db.scalars(
        select(OrderException).where(OrderException.sku_id.in_(unique_skus))
    ).all()
    existing: dict[tuple[int, ExceptionType], OrderException] = {
        (r.order_line_id, r.exception_type): r for r in existing_rows
    }

    lines_stmt = (
        select(OrderLine, Order, LinePlan)
        .join(Order, OrderLine.order_id == Order.id)
        .outerjoin(LinePlan, LinePlan.order_line_id == OrderLine.id)
        .where(OrderLine.sku_id.in_(unique_skus))
    )
    rows = db.execute(lines_stmt).all()

    alloc_rows = db.execute(
        select(Allocation, Receipt)
        .outerjoin(Receipt, Allocation.receipt_id == Receipt.id)
        .where(Allocation.sku_id.in_(unique_skus))
    ).all()
    allocs_by_line: dict[int, list[tuple[Allocation, Receipt | None]]] = {}
    for alloc, rec in alloc_rows:
        allocs_by_line.setdefault(alloc.order_line_id, []).append((alloc, rec))

    active_conditions: set[tuple[int, ExceptionType]] = set()

    for ln, ord_obj, plan in rows:
        open_qty = ln.requested_qty - ln.shipped_qty
        is_active = (
            ord_obj.status in _ACTIVE_ORDER_STATUSES
            and ln.canceled_at is None
            and open_qty > 0
            and plan is not None
        )
        if not is_active or plan is None:
            continue

        eff_promise = ln.manual_promised_date or plan.promised_ship_date
        req_date = ord_obj.requested_ship_date
        late = req_date is not None and (eff_promise is None or eff_promise > req_date)
        backordered = plan.backordered_qty > 0

        line_allocs = allocs_by_line.get(ln.id, [])
        delayed = False
        for _, rec in line_allocs:
            if rec is None:
                continue
            zone = zones.get(rec.location_id, BUSINESS_TIMEZONE)
            eta = business_date(rec.expected_arrival_time, zone)
            if eta > business_date(rec.original_expected_arrival_time, zone) or eta < business_date(
                now, zone
            ):
                delayed = True
                break
        on_hand_qty = sum(a.qty for a, _ in line_allocs if a.source_type == SourceType.ON_HAND)
        hp_short = ord_obj.priority == Priority.HIGH and on_hand_qty < open_qty

        checks: list[tuple[ExceptionType, bool]] = [
            (ExceptionType.LATE_PROMISE, late),
            (ExceptionType.BACKORDER, backordered),
            (ExceptionType.DELAYED_RECEIPT, delayed),
            (ExceptionType.HIGH_PRIORITY_SHORTAGE, hp_short),
        ]
        for exc_type, is_true in checks:
            if is_true:
                active_conditions.add((ln.id, exc_type))
                risk = _compute_risk(exc_type, ord_obj.priority, req_date, eff_promise)
                _upsert_exception(
                    db,
                    existing,
                    ord_obj.id,
                    ln.id,
                    ln.sku_id,
                    exc_type,
                    risk,
                    _build_message(exc_type, plan.backordered_qty),
                    now,
                )

        # CANCELED_RECEIPT stays open until backordered_qty == 0 and not late
        canceled_rec = existing.get((ln.id, ExceptionType.CANCELED_RECEIPT))
        if canceled_rec is not None and canceled_rec.resolved_at is None and (backordered or late):
            active_conditions.add((ln.id, ExceptionType.CANCELED_RECEIPT))

    for key, rec in existing.items():
        if key not in active_conditions and rec.resolved_at is None:
            rec.resolved_at = now
    db.flush()


def flag_canceled_receipt_exceptions(
    db: Session,
    before_plans: dict[int, tuple[int, date | None]],
    sku_id: int,
) -> None:
    """Raise CANCELED_RECEIPT on lines whose plan got worse after a receipt was canceled."""
    if not before_plans:
        return
    now = now_utc()
    existing_rows = db.scalars(
        select(OrderException).where(
            OrderException.sku_id == sku_id,
            OrderException.exception_type == ExceptionType.CANCELED_RECEIPT,
        )
    ).all()
    existing: dict[tuple[int, ExceptionType], OrderException] = {
        (r.order_line_id, r.exception_type): r for r in existing_rows
    }

    stmt = (
        select(OrderLine, Order, LinePlan)
        .join(Order, OrderLine.order_id == Order.id)
        .join(LinePlan, LinePlan.order_line_id == OrderLine.id)
        .where(OrderLine.id.in_(list(before_plans.keys())))
    )
    for ln, ord_obj, plan in db.execute(stmt).all():
        old_bo, old_promise = before_plans[ln.id]
        worse = plan.backordered_qty > old_bo or (
            old_promise is not None
            and (plan.promised_ship_date is None or plan.promised_ship_date > old_promise)
        )
        if worse:
            eff_promise = ln.manual_promised_date or plan.promised_ship_date
            risk = _compute_risk(
                ExceptionType.CANCELED_RECEIPT,
                ord_obj.priority,
                ord_obj.requested_ship_date,
                eff_promise,
            )
            _upsert_exception(
                db,
                existing,
                ord_obj.id,
                ln.id,
                ln.sku_id,
                ExceptionType.CANCELED_RECEIPT,
                risk,
                _build_message(ExceptionType.CANCELED_RECEIPT),
                now,
            )
    db.flush()
