from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.core.demo_history import HISTORICAL_ORDER_PREFIX
from app.models.orders import Order, OrderLine, OrderStatus


@dataclass(frozen=True)
class BookedDemand:
    stamp: datetime
    quantity: int
    synthetic_demo: bool


class DemandHistoryRepository:
    """Read scoped booked demand only; never use allocations or shipment events as inputs."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def booked_quantities(
        self, sku_id: int, location_id: int, start: datetime, end: datetime
    ) -> list[BookedDemand]:
        """Return eligible positive bookings and their provenance from the current snapshot."""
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
            select(booking_time, func.sum(quantity), Order.order_number)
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
            # Keep per-order identities separate under case-insensitive database collations.
            .group_by(booking_time, Order.id, Order.order_number)
            .order_by(booking_time)
        )
        return [
            BookedDemand(stamp, int(qty), order_number.startswith(HISTORICAL_ORDER_PREFIX))
            for stamp, qty, order_number in self.db.execute(stmt).tuples()
            if stamp is not None
        ]
