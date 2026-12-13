from collections import Counter, defaultdict

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.engine.supervisor import assigned_warehouse
from app.models.exceptions import ExceptionType, OrderException
from app.models.orders import Allocation, Order, OrderLine
from app.schemas.actions import OpenExceptionCounts


def read_exception_assignments(
    db: Session, *, status: str = "open", sku_id: int | None = None
) -> dict[int, tuple[int, ExceptionType, int | None]]:
    """Use Supervisor's warehouse assignment rule, never a stock location proxy."""
    stmt = (
        select(
            OrderException.id,
            OrderException.sku_id,
            OrderException.exception_type,
            OrderLine.preferred_location_id,
            Order.preferred_location_id,
            Allocation.location_id,
        )
        .join(OrderLine, OrderLine.id == OrderException.order_line_id)
        .join(Order, Order.id == OrderException.order_id)
        .outerjoin(Allocation, and_(Allocation.order_line_id == OrderLine.id, Allocation.qty > 0))
    )
    if status == "open":
        stmt = stmt.where(OrderException.resolved_at.is_(None))
    elif status == "resolved":
        stmt = stmt.where(OrderException.resolved_at.is_not(None))
    if sku_id is not None:
        stmt = stmt.where(OrderException.sku_id == sku_id)

    locations: dict[int, set[int]] = defaultdict(set)
    identities = {}
    for exc_id, sku, kind, line_pref, order_pref, location in db.execute(stmt):
        identities[exc_id] = (sku, kind, line_pref, order_pref)
        if location is not None:
            locations[exc_id].add(location)
    return {
        key: (sku, kind, assigned_warehouse(locations[key], line_pref, order_pref))
        for key, (sku, kind, line_pref, order_pref) in identities.items()
    }


def count_open_exceptions(db: Session) -> OpenExceptionCounts:
    """Return complete catalog counters without transferring raw exception rows."""
    records = read_exception_assignments(db).values()
    return OpenExceptionCounts(
        by_sku=dict(Counter(sku for sku, _, _ in records)),
        by_location=dict(Counter(loc for _, _, loc in records if loc is not None)),
        backorder_sku_ids=sorted(
            {sku for sku, kind, _ in records if kind == ExceptionType.BACKORDER}
        ),
    )
