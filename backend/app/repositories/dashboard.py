from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.exceptions import ExceptionType, OrderException, Severity
from app.models.orders import Order, OrderStatus


def count_order_statuses(db: Session) -> dict[OrderStatus, int]:
    """Count all orders without transferring individual records."""
    stmt = select(Order.status, func.count(Order.id)).group_by(Order.status)
    return {status: count for status, count in db.execute(stmt)}


def count_open_exception_groups(db: Session) -> dict[tuple[ExceptionType, Severity], int]:
    """Count board-visible unresolved exceptions by type and severity."""
    stmt = (
        select(
            OrderException.exception_type, OrderException.severity, func.count(OrderException.id)
        )
        .where(OrderException.resolved_at.is_(None))
        .group_by(OrderException.exception_type, OrderException.severity)
    )
    return {(kind, severity): count for kind, severity, count in db.execute(stmt)}
