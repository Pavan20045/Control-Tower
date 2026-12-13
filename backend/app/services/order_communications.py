from sqlalchemy.orm import Session

from app.core.auth import User
from app.core.errors import NotFoundError
from app.repositories import communications
from app.repositories.orders import OrderRepository
from app.schemas.ai import OrderCommunicationResponse
from app.services.audit import record_audit


def list_communications(db: Session, order_id: int) -> list[OrderCommunicationResponse]:
    """Return saved communications without modifying order or shipment state."""
    return [
        OrderCommunicationResponse.model_validate(row)
        for row in communications.list_for_order(db, order_id)
    ]


def save_communication(
    db: Session, order_id: int, message: str, user: User
) -> OrderCommunicationResponse:
    """Append a communication and its audit event in the caller's transaction."""
    if OrderRepository(db).get_by_id(order_id) is None:
        raise NotFoundError(f"Order {order_id} not found")

    row = communications.add_for_order(db, order_id, message.strip(), user.username)
    record_audit(
        db,
        user=user,
        action="ORDER_COMMUNICATION_SAVE",
        entity_type="order",
        entity_id=order_id,
        after_json={"communication_id": row.id},
    )
    return OrderCommunicationResponse.model_validate(row)
