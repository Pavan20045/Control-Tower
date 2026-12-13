from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.orders import OrderCommunication


def list_for_order(db: Session, order_id: int) -> Sequence[OrderCommunication]:
    """Read saved communications in newest-first order."""
    return db.scalars(
        select(OrderCommunication)
        .where(OrderCommunication.order_id == order_id)
        .order_by(OrderCommunication.id.desc())
    ).all()


def add_for_order(db: Session, order_id: int, message: str, actor: str) -> OrderCommunication:
    """Append one communication within the caller's transaction."""
    row = OrderCommunication(order_id=order_id, message=message, created_by=actor)
    db.add(row)
    db.flush()
    db.refresh(row)
    return row
