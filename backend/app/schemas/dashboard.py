from pydantic import BaseModel

from app.models.exceptions import ExceptionType
from app.models.orders import OrderStatus


class DashboardCounts(BaseModel):
    """Pageless aggregate counts for the Control Tower dashboard."""

    total_orders: int
    active_orders: int
    order_status_counts: dict[OrderStatus, int]
    open_exceptions: int
    high_critical_exceptions: int
    exception_type_counts: dict[ExceptionType, int]
