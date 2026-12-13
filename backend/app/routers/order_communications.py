from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.auth import User, get_current_user, require_communication_writer
from app.core.database import get_db
from app.schemas.ai import OrderCommunicationCreate, OrderCommunicationResponse
from app.services.idempotency import run_idempotent, scope_idempotency_key
from app.services.order_communications import list_communications, save_communication

router = APIRouter(prefix="/orders", tags=["orders"])


@router.get("/{order_id}/communications", response_model=list[OrderCommunicationResponse])
def list_order_communications(
    order_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
) -> list[OrderCommunicationResponse]:
    return list_communications(db, order_id)


@router.post(
    "/{order_id}/communications", response_model=OrderCommunicationResponse, status_code=201
)
def save_order_communication(
    order_id: int,
    payload: OrderCommunicationCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_communication_writer)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", max_length=128)] = None,
) -> JSONResponse:
    def action() -> dict[str, Any]:
        return save_communication(db, order_id, payload.message, user).model_dump(mode="json")

    if idempotency_key is None:
        # Preserve the v1 contract for clients predating the browser's idempotent saves.
        body = action()
        db.commit()
        return JSONResponse(status_code=201, content=body)

    return run_idempotent(
        db,
        scope_idempotency_key(user.username, idempotency_key),
        f"POST /api/v1/orders/{order_id}/communications",
        payload,
        201,
        action,
        reserve_before_action=True,
    )
