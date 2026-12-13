from datetime import datetime

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.models.orders import Order, OrderLine, OrderStatus


class DemandHistoryRepository:
    """Read scoped booked demand only; never use allocations or shipment events as inputs."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def booked_quantities(
        self, sku_id: int, location_id: int, start: datetime, end: datetime
    ) -> list[tuple[datetime, int]]:
        """Return eligible booking timestamps and booked quantities from the current snapshot."""
        booking_time = case(
            (OrderLine.created_at > Order.confirmed_at, OrderLine.created_at),
            else_=Order.confirmed_at,
        )
        effective_location = func.coalesce(
            OrderLine.preferred_location_id, Order.preferred_location_id
        )
        canceled = or_(
            Order.status == OrderStatus.CANCELED,
            Order.canceled_at.is_not(None),
            OrderLine.canceled_at.is_not(None),
        )
        quantity = case((canceled, OrderLine.shipped_qty), else_=OrderLine.requested_qty)
        stmt = (
            select(booking_time, func.sum(quantity))
            .select_from(OrderLine)
            .join(Order, Order.id == OrderLine.order_id)
            .where(
                OrderLine.sku_id == sku_id,
                effective_location == location_id,
                Order.status != OrderStatus.DRAFT,
                Order.confirmed_at < end,
                OrderLine.created_at < end,
                booking_time >= start,
                quantity > 0,
            )
            .group_by(booking_time)
            .order_by(booking_time)
        )
        return [
            (stamp, int(qty)) for stamp, qty in self.db.execute(stmt).tuples() if stamp is not None
        ]
