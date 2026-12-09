from app.core.errors import ConflictError
from app.models.orders import OrderStatus

ALLOWED_TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.DRAFT: frozenset({OrderStatus.CONFIRMED, OrderStatus.CANCELED}),
    OrderStatus.CONFIRMED: frozenset({OrderStatus.FULFILLING, OrderStatus.CANCELED}),
    OrderStatus.FULFILLING: frozenset(
        {OrderStatus.PARTIALLY_SHIPPED, OrderStatus.SHIPPED, OrderStatus.CANCELED}
    ),
    OrderStatus.PARTIALLY_SHIPPED: frozenset({OrderStatus.SHIPPED, OrderStatus.CANCELED}),
    OrderStatus.SHIPPED: frozenset(),
    OrderStatus.CANCELED: frozenset(),
}


def assert_transition(current: OrderStatus, target: OrderStatus) -> None:
    """Raise 409 Conflict if transitioning from current to target is illegal."""
    if target not in ALLOWED_TRANSITIONS[current]:
        raise ConflictError(f"Illegal order transition from {current.value} to {target.value}")
