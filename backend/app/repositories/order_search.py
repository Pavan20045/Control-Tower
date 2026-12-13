from datetime import date, datetime, timedelta
from enum import Enum

from sqlalchemy import Date, case, func, select
from sqlalchemy.orm import Session

from app.core.clock import business_midnight_utc
from app.core.errors import UnprocessableError
from app.models.exceptions import ExceptionType, OrderException
from app.models.orders import LinePlan, Order, OrderLine, OrderStatus, Priority
from app.schemas.orders import OrderListItemResponse, OrderListResponse


class DateField(str, Enum):
    CREATED = "created"
    REQUESTED = "requested"
    PROMISED = "promised"


class OrderSort(str, Enum):
    OLDEST = "oldest"
    NEWEST = "newest"
    PROMISED_DATE = "promised_date"
    RISK = "risk"


def _escape_like(q: str) -> str:
    return q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _creation_bounds(
    start: date | None, end: date | None
) -> tuple[datetime | None, datetime | None]:
    try:
        return (
            business_midnight_utc(start) if start is not None else None,
            business_midnight_utc(end + timedelta(days=1))
            if end is not None and end < date.max
            else None,
        )
    except (OverflowError, ValueError) as error:
        raise UnprocessableError("Created date is outside the supported range") from error


def search_orders(
    db: Session,
    q: str | None = None,
    status: OrderStatus | None = None,
    priority: Priority | None = None,
    exception_type: ExceptionType | None = None,
    date_field: DateField = DateField.CREATED,
    date_from: date | None = None,
    date_to: date | None = None,
    sort: OrderSort = OrderSort.NEWEST,
    page: int = 1,
    page_size: int = 20,
) -> OrderListResponse:
    """Filter, sort, and paginate orders in MySQL."""
    if date_from is not None and date_to is not None and date_from > date_to:
        raise UnprocessableError("date_from cannot be after date_to")

    # Subquery: per-order promised_date (NULL if any open line has NULL)
    eff_date = func.coalesce(OrderLine.manual_promised_date, LinePlan.promised_ship_date)
    promise_sub = (
        select(
            OrderLine.order_id.label("order_id"),
            func.sum(case((eff_date.is_(None), 1), else_=0)).label("null_count"),
            func.max(eff_date).label("max_date"),
        )
        .outerjoin(LinePlan, LinePlan.order_line_id == OrderLine.id)
        .where(
            OrderLine.canceled_at.is_(None),
            OrderLine.requested_qty > OrderLine.shipped_qty,
        )
        .group_by(OrderLine.order_id)
        .subquery()
    )

    # Subquery: per-order max open risk_score
    risk_sub = (
        select(
            OrderException.order_id.label("order_id"),
            func.max(OrderException.risk_score).label("max_risk"),
        )
        .where(OrderException.resolved_at.is_(None))
        .group_by(OrderException.order_id)
        .subquery()
    )

    promised_expr = case(
        (
            Order.status.in_([OrderStatus.DRAFT, OrderStatus.SHIPPED, OrderStatus.CANCELED]),
            None,
        ),
        (promise_sub.c.null_count > 0, None),
        else_=promise_sub.c.max_date,
    ).cast(Date)

    risk_expr = func.coalesce(risk_sub.c.max_risk, 0)

    base = (
        select(Order, promised_expr.label("promised_date"), risk_expr.label("risk_score"))
        .outerjoin(promise_sub, promise_sub.c.order_id == Order.id)
        .outerjoin(risk_sub, risk_sub.c.order_id == Order.id)
    )

    if q:
        pattern = f"%{_escape_like(q.strip().lower())}%"
        base = base.where(
            func.lower(Order.order_number).like(pattern, escape="\\")
            | func.lower(Order.customer_name).like(pattern, escape="\\")
        )
    if status is not None:
        base = base.where(Order.status == status)
    if priority is not None:
        base = base.where(Order.priority == priority)
    if exception_type is not None:
        exc_exists = (
            select(OrderException.id)
            .where(
                OrderException.order_id == Order.id,
                OrderException.resolved_at.is_(None),
                OrderException.exception_type == exception_type,
            )
            .exists()
        )
        base = base.where(exc_exists)

    if date_from is not None or date_to is not None:
        if date_field == DateField.CREATED:
            from_utc, until_utc = _creation_bounds(date_from, date_to)
            if from_utc is not None:
                base = base.where(Order.created_at >= from_utc)
            if until_utc is not None:
                base = base.where(Order.created_at < until_utc)
        else:
            col = Order.requested_ship_date if date_field == DateField.REQUESTED else promised_expr
            if date_from is not None:
                base = base.where(col >= date_from)
            if date_to is not None:
                base = base.where(col <= date_to)

    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0

    if sort == OrderSort.OLDEST:
        base = base.order_by(Order.created_at.asc(), Order.id.asc())
    elif sort == OrderSort.NEWEST:
        base = base.order_by(Order.created_at.desc(), Order.id.desc())
    elif sort == OrderSort.PROMISED_DATE:
        base = base.order_by(promised_expr.is_(None), promised_expr.asc(), Order.id.asc())
    else:
        base = base.order_by(risk_expr.desc(), Order.created_at.asc(), Order.id.asc())

    rows = db.execute(base.offset((page - 1) * page_size).limit(page_size)).all()
    order_ids = [o.id for o, _, _ in rows]
    exc_types_by_order: dict[int, list[ExceptionType]] = {}
    if order_ids:
        exc_rows = db.execute(
            select(OrderException.order_id, OrderException.exception_type)
            .where(OrderException.order_id.in_(order_ids), OrderException.resolved_at.is_(None))
            .distinct()
        ).all()
        for oid, etype in exc_rows:
            exc_types_by_order.setdefault(oid, []).append(etype)

    items = [
        OrderListItemResponse(
            id=o.id,
            order_number=o.order_number,
            customer_name=o.customer_name,
            priority=o.priority,
            status=o.status,
            requested_ship_date=o.requested_ship_date,
            promised_date=p_date,
            risk_score=int(r_score),
            open_exception_types=sorted(exc_types_by_order.get(o.id, []), key=lambda e: e.value),
            version=o.version,
            created_at=o.created_at,
        )
        for o, p_date, r_score in rows
    ]
    return OrderListResponse(items=items, total=total, page=page, page_size=page_size)
