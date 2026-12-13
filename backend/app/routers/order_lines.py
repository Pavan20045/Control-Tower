from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.auth import User, get_current_user, require_planner
from app.core.database import get_db
from app.schemas.orders import OrderDetailResponse, OrderLineAdd, OrderLineUpdate
from app.services.idempotency import run_idempotent
from app.services.orders import OrderService

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("/{order_id}/lines", response_model=OrderDetailResponse, status_code=201)
def add_order_line(
    order_id: int,
    payload: OrderLineAdd,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        svc = OrderService(db)
        svc.add_line(order_id, payload, user=user)
        return dict(jsonable_encoder(svc.get_order_detail(order_id)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint=f"POST /api/v1/orders/{order_id}/lines",
        payload=payload,
        status_code=201,
        action=_action,
    )


@router.patch("/{order_id}/lines/{line_id}", response_model=OrderDetailResponse)
def update_order_line(
    order_id: int,
    line_id: int,
    payload: OrderLineUpdate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
) -> OrderDetailResponse:
    svc = OrderService(db)
    svc.update_line(order_id, line_id, payload, user=user)
    return svc.get_order_detail(order_id)


@router.delete("/{order_id}/lines/{line_id}", response_model=OrderDetailResponse)
def delete_order_line(
    order_id: int,
    line_id: int,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    version: int = Query(ge=1),
) -> OrderDetailResponse:
    svc = OrderService(db)
    svc.delete_line(order_id, line_id, version=version, user=user)
    return svc.get_order_detail(order_id)


@router.get("/{order_id}/lines/{line_id}/reassign-preview")
def preview_reassign_location(
    order_id: int,
    line_id: int,
    location_id: int,
    db: Annotated[Session, Depends(get_db)],
    _user: Annotated[User, Depends(get_current_user)],
) -> dict[str, Any]:
    from app.services.actions import PlannerActionService

    return PlannerActionService(db).preview_reassign_location(order_id, line_id, location_id)
