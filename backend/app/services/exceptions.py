from datetime import date, datetime, timedelta
from re import fullmatch

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import BUSINESS_TIMEZONE, business_date, now_utc
from app.engine.types import SourceType
from app.models.catalog import Location, Sku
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


_LEGACY_COPY = {
    ExceptionType.LATE_PROMISE: (
        "Promised ship date is later than requested ship date.",
        "The ship promise did not meet the requested date.",
    ),
    ExceptionType.DELAYED_RECEIPT: (
        "Line relies on a delayed or overdue inbound receipt.",
        "Fulfillment relied on a delayed or overdue inbound receipt.",
    ),
    ExceptionType.CANCELED_RECEIPT: (
        "Line was impacted by a canceled inbound receipt.",
        "An inbound receipt cancellation put fulfillment at risk.",
    ),
    ExceptionType.HIGH_PRIORITY_SHORTAGE: (
        "High-priority order has insufficient on-hand inventory.",
        "On-hand stock did not cover this high-priority demand.",
    ),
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


def _prefix(order: Order, sku: Sku) -> str:
    name = sku.name if len(sku.name) <= 150 else sku.name[:147] + "..."
    return f"Order {order.order_number} — {name} ({sku.sku_code}): "


def _units(qty: int) -> str:
    return f"{qty} unit" if qty == 1 else f"{qty} units"


def _date_label(value: date) -> str:
    return f"{value:%b} {value.day}, {value.year}"


def _warehouse(location: Location | None) -> str:
    return f" at {location.name} ({location.code})" if location else ""


def _receipt_context(receipt: Receipt, locations: dict[int, Location]) -> tuple[str, date, date]:
    location = locations.get(receipt.location_id)
    zone = location.timezone if location else BUSINESS_TIMEZONE
    return (
        receipt.receipt_code + _warehouse(location),
        business_date(receipt.original_expected_arrival_time, zone),
        business_date(receipt.expected_arrival_time, zone),
    )


def _is_delayed(receipt: Receipt, locations: dict[int, Location], now: datetime) -> bool:
    _, original, eta = _receipt_context(receipt, locations)
    loc = locations.get(receipt.location_id)
    return eta > original or eta < business_date(now, loc.timezone if loc else BUSINESS_TIMEZONE)


def _bounded(prefix: str, detail: str) -> str:
    message = prefix + detail
    return message if len(message) <= 500 else message[:497].rstrip() + "..."


def _build_message(
    kind: ExceptionType,
    order: Order,
    sku: Sku,
    line: OrderLine,
    plan: LinePlan,
    locations: dict[int, Location],
    allocations: list[tuple[Allocation, Receipt | None]],
    now: datetime,
    canceled_receipt: Receipt | None = None,
) -> str:
    prefix = _prefix(order, sku)
    open_qty = line.requested_qty - line.shipped_qty
    open_units = _units(open_qty)
    promise = line.manual_promised_date or plan.promised_ship_date
    requested = order.requested_ship_date
    backorder = _units(plan.backordered_qty)
    location_id = (
        plan.planned_location_id or line.preferred_location_id or order.preferred_location_id
    )
    warehouse = _warehouse(locations.get(location_id) if location_id else None)
    receipt_allocs = sorted(
        ((alloc, rec) for alloc, rec in allocations if rec is not None),
        key=lambda pair: (pair[1].expected_arrival_time, pair[1].receipt_code),
    )

    def receipt_eta(receipt: Receipt) -> str:
        label, _, eta = _receipt_context(receipt, locations)
        return f"{label} (ETA {_date_label(eta)})"

    if kind == ExceptionType.BACKORDER:
        detail = f"{backorder} backordered."
    elif kind == ExceptionType.LATE_PROMISE:
        due = f"{open_units} requested by {_date_label(requested)}" if requested else open_units
        estimated = (
            f"promised {_date_label(promise)}{warehouse}" if promise else "no ship date promised"
        )
        detail = f"{due}; {estimated}."
        if receipt_allocs:
            detail += f" Inbound: {receipt_eta(receipt_allocs[0][1])}."
    elif kind == ExceptionType.DELAYED_RECEIPT:
        delays: list[str] = []
        for alloc, rec in receipt_allocs:
            if not _is_delayed(rec, locations, now):
                continue
            label, old, new = _receipt_context(rec, locations)
            change = (
                f"ETA moved from {_date_label(old)} to {_date_label(new)}"
                if new > old
                else f"overdue since {_date_label(new)}"
            )
            delays.append(f"{_units(alloc.qty)} from {label} ({change})")
        if delays:
            detail = "; ".join(delays[:2])
            if len(delays) > 2:
                detail += f"; {len(delays) - 2} more receipts"
            detail += "."
        else:
            detail = f"{open_units} affected by a delayed inbound receipt."
    elif kind == ExceptionType.CANCELED_RECEIPT:
        receipt = (
            f"Receipt {receipt_eta(canceled_receipt)}" if canceled_receipt else "Inbound receipt"
        )
        revised = (
            f"revised ship promise: {_date_label(promise)}{warehouse}"
            if promise
            else "no revised ship date available"
        )
        impact = f"{backorder} now backordered" if plan.backordered_qty else revised
        detail = f"{receipt} was canceled; {impact}."
    else:
        on_hand = sum(a.qty for a, _ in allocations if a.source_type == SourceType.ON_HAND)
        detail = (
            f"High priority: {open_units} still to fulfill; {_units(on_hand)} allocated on hand"
            f"{warehouse} ({_units(max(0, open_qty - on_hand))} short of on-hand supply)."
        )
        if receipt_allocs:
            detail += f" Inbound: {receipt_eta(receipt_allocs[0][1])}."
    return _bounded(prefix, detail)


def exception_display_messages(
    db: Session, rows: list[tuple[OrderException, Order, Sku]]
) -> dict[int, str]:
    """Enrich old messages on read without rewriting the stored history."""
    messages = {exc.id: exc.message for exc, _, _ in rows}
    legacy = [
        row for row in rows if not row[0].message.startswith(f"Order {row[1].order_number} — ")
    ]
    if not legacy:
        return messages
    active_ids = {exc.order_line_id for exc, _, _ in legacy if exc.resolved_at is None}
    plans: dict[int, tuple[OrderLine, LinePlan]] = {}
    allocations: dict[int, list[tuple[Allocation, Receipt | None]]] = {}
    if active_ids:
        for line, plan in db.execute(
            select(OrderLine, LinePlan)
            .join(LinePlan, LinePlan.order_line_id == OrderLine.id)
            .where(OrderLine.id.in_(active_ids))
        ):
            plans[line.id] = (line, plan)
        for alloc, rec in db.execute(
            select(Allocation, Receipt)
            .outerjoin(Receipt, Allocation.receipt_id == Receipt.id)
            .where(Allocation.order_line_id.in_(active_ids))
        ):
            allocations.setdefault(alloc.order_line_id, []).append((alloc, rec))
    cancellations = [
        exc for exc, _, _ in legacy if exc.exception_type == ExceptionType.CANCELED_RECEIPT
    ]
    window = timedelta(seconds=5)
    candidates = (
        list(
            db.scalars(
                select(Receipt).where(
                    Receipt.sku_id.in_({e.sku_id for e in cancellations}),
                    Receipt.canceled_at >= min(e.first_detected_at for e in cancellations) - window,
                    Receipt.canceled_at <= max(e.first_detected_at for e in cancellations),
                )
            )
        )
        if cancellations
        else []
    )
    locations = (
        {loc.id: loc for loc in db.scalars(select(Location))} if active_ids or candidates else {}
    )
    now = now_utc()
    for exc, order, sku in legacy:
        prefix = _prefix(order, sku)
        kind = exc.exception_type
        old = exc.message
        historical_copy = _LEGACY_COPY.get(kind)
        if historical_copy and old == historical_copy[0]:
            old = historical_copy[1]
        backorder = fullmatch(r"Line has (\d+) units backordered\.", old)
        if backorder:
            old = f"{_units(int(backorder[1]))} backordered."
        message = _bounded(prefix, old)
        if kind == ExceptionType.CANCELED_RECEIPT:
            # Old records had no receipt ID. State nearby evidence without asserting causation.
            nearby = [
                rec
                for rec in candidates
                if rec.sku_id == exc.sku_id
                and rec.canceled_at is not None
                and exc.first_detected_at - window <= rec.canceled_at <= exc.first_detected_at
            ]
            if len(nearby) == 1:
                label, _, eta = _receipt_context(nearby[0], locations)
                message = _bounded(
                    prefix, f"{old} Nearby cancellation: {label} (ETA {_date_label(eta)})."
                )
        elif (
            exc.resolved_at is None
            and kind != ExceptionType.BACKORDER
            and exc.order_line_id in plans
        ):
            line, plan = plans[exc.order_line_id]
            message = _build_message(
                kind,
                order,
                sku,
                line,
                plan,
                locations,
                allocations.get(line.id, []),
                now,
            )
        messages[exc.id] = message
    return messages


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
    locations = {loc.id: loc for loc in db.scalars(select(Location))}

    existing_rows = db.scalars(
        select(OrderException).where(OrderException.sku_id.in_(unique_skus))
    ).all()
    existing: dict[tuple[int, ExceptionType], OrderException] = {
        (r.order_line_id, r.exception_type): r for r in existing_rows
    }

    lines_stmt = (
        select(OrderLine, Order, LinePlan, Sku)
        .join(Order, OrderLine.order_id == Order.id)
        .join(Sku, OrderLine.sku_id == Sku.id)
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

    for ln, ord_obj, plan, sku in rows:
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
        delayed = any(
            rec is not None and _is_delayed(rec, locations, now) for _, rec in line_allocs
        )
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
                    _build_message(exc_type, ord_obj, sku, ln, plan, locations, line_allocs, now),
                    now,
                )

        # CANCELED_RECEIPT stays open until backordered_qty == 0 and not late
        canceled_rec = existing.get((ln.id, ExceptionType.CANCELED_RECEIPT))
        if canceled_rec is not None and canceled_rec.resolved_at is None and (backordered or late):
            active_conditions.add((ln.id, ExceptionType.CANCELED_RECEIPT))

    for key, exception in existing.items():
        if key not in active_conditions and exception.resolved_at is None:
            exception.resolved_at = now
    db.flush()


def flag_canceled_receipt_exceptions(
    db: Session,
    before_plans: dict[int, tuple[int, date | None]],
    receipt: Receipt,
) -> None:
    """Raise CANCELED_RECEIPT on lines whose plan got worse after a receipt was canceled."""
    if not before_plans:
        return
    now = now_utc()
    sku_id = receipt.sku_id
    locations = {loc.id: loc for loc in db.scalars(select(Location))}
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
        select(OrderLine, Order, LinePlan, Sku)
        .join(Order, OrderLine.order_id == Order.id)
        .join(Sku, OrderLine.sku_id == Sku.id)
        .join(LinePlan, LinePlan.order_line_id == OrderLine.id)
        .where(OrderLine.id.in_(list(before_plans.keys())))
    )
    for ln, ord_obj, plan, sku in db.execute(stmt).all():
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
                _build_message(
                    ExceptionType.CANCELED_RECEIPT,
                    ord_obj,
                    sku,
                    ln,
                    plan,
                    locations,
                    [],
                    now,
                    canceled_receipt=receipt,
                ),
                now,
            )
    db.flush()
