from sqlalchemy.orm import Session

from app.models.exceptions import ExceptionType, Severity
from app.models.orders import ACTIVE_ORDER_STATUSES, OrderStatus
from app.repositories.dashboard import count_open_exception_groups, count_order_statuses
from app.schemas.dashboard import DashboardCounts


def get_dashboard_counts(db: Session) -> DashboardCounts:
    """Return complete aggregates, independent of separately paginated display records."""
    order_counts = dict.fromkeys(OrderStatus, 0)
    order_counts.update(count_order_statuses(db))
    exception_counts = dict.fromkeys(ExceptionType, 0)
    high_critical = 0
    for (kind, severity), count in count_open_exception_groups(db).items():
        exception_counts[kind] += count
        if severity in (Severity.HIGH, Severity.CRITICAL):
            high_critical += count
    return DashboardCounts(
        total_orders=sum(order_counts.values()),
        active_orders=sum(order_counts[status] for status in ACTIVE_ORDER_STATUSES),
        order_status_counts=order_counts,
        open_exceptions=sum(exception_counts.values()),
        high_critical_exceptions=high_critical,
        exception_type_counts=exception_counts,
    )
