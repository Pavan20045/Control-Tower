from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.auth import (
    User,
    get_current_user,
    get_demo_reader,
    require_communication_writer,
    require_planner,
)
from app.core.database import get_db
from app.core.errors import NotFoundError
from app.models.exceptions import ExceptionType
from app.models.orders import OrderStatus, Priority
from app.repositories.order_search import DateField, OrderSort, search_orders
from app.repositories.orders import OrderRepository
from app.schemas.ai import OrderCommunicationCreate
from app.schemas.orders import (
    OrderBulkCreate,
    OrderCancelRequest,
    OrderCreate,
    OrderDetailResponse,
    OrderLineAdd,
    OrderLineUpdate,
    OrderListResponse,
    OrderShipRequest,
    OrderUpdate,
    OrderVersionRequest,
)
from app.services.idempotency import run_idempotent
from app.services.orders import OrderService

router = APIRouter(prefix="/orders", tags=["orders"])


@router.get("", response_model=OrderListResponse)
def list_orders(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_demo_reader)],
    q: str | None = None,
    status: OrderStatus | None = None,
    priority: Priority | None = None,
    exception_type: ExceptionType | None = None,
    date_field: DateField = DateField.CREATED,
    date_from: date | None = None,
    date_to: date | None = None,
    sort: OrderSort = OrderSort.NEWEST,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> OrderListResponse:
    return search_orders(
        db=db,
        q=q,
        status=status,
        priority=priority,
        exception_type=exception_type,
        date_field=date_field,
        date_from=date_from,
        date_to=date_to,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=OrderDetailResponse, status_code=201)
def create_order(
    payload: OrderCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        svc = OrderService(db)
        order = svc.create_order(payload, user=user)
        return dict(jsonable_encoder(svc.get_order_detail(order.id)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint="POST /api/v1/orders",
        payload=payload,
        status_code=201,
        action=_action,
    )


@router.post("/bulk", status_code=201)
def bulk_create_orders(
    payload: OrderBulkCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        ids = OrderService(db).bulk_create_orders(payload, user=user)
        return {"created_ids": ids}

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint="POST /api/v1/orders/bulk",
        payload=payload,
        status_code=201,
        action=_action,
    )


@router.get("/by-number", response_model=OrderDetailResponse)
def get_order_by_number(
    number: Annotated[str, Query(min_length=1, max_length=64)],
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_demo_reader)],
) -> OrderDetailResponse:
    return _get_order_by_number(number, db)


def _get_order_by_number(number: str, db: Session) -> OrderDetailResponse:
    order = OrderRepository(db).get_by_number(number)
    if order is None:
        raise NotFoundError("Order not found")
    return OrderService(db).get_order_detail(order.id)


@router.get("/{order_reference}", response_model=OrderDetailResponse)
def get_order(
    order_reference: str,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_demo_reader)],
) -> OrderDetailResponse:
    if len(order_reference) > 64:
        raise NotFoundError("Order not found")
    if order_reference.isascii() and order_reference.isdecimal():
        order_id = int(order_reference)
        if 0 < order_id <= 2_147_483_647:
            return OrderService(db).get_order_detail(order_id)
        raise NotFoundError("Order not found")
    return _get_order_by_number(order_reference, db)


@router.patch("/{order_id}", response_model=OrderDetailResponse)
def update_order(
    order_id: int,
    payload: OrderUpdate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
) -> OrderDetailResponse:
    svc = OrderService(db)
    svc.update_order(order_id, payload, user=user)
    return svc.get_order_detail(order_id)


@router.post("/{order_id}/confirm", response_model=OrderDetailResponse)
def confirm_order(
    order_id: int,
    payload: OrderVersionRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        svc = OrderService(db)
        svc.confirm_order(order_id, payload.version, user=user)
        return dict(jsonable_encoder(svc.get_order_detail(order_id)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint=f"POST /api/v1/orders/{order_id}/confirm",
        payload=payload,
        status_code=200,
        action=_action,
    )


@router.post("/{order_id}/release", response_model=OrderDetailResponse)
def release_order(
    order_id: int,
    payload: OrderVersionRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        svc = OrderService(db)
        svc.release_order(order_id, payload.version, user=user)
        return dict(jsonable_encoder(svc.get_order_detail(order_id)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint=f"POST /api/v1/orders/{order_id}/release",
        payload=payload,
        status_code=200,
        action=_action,
    )


@router.post("/{order_id}/ship", response_model=OrderDetailResponse)
def ship_order(
    order_id: int,
    payload: OrderShipRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        svc = OrderService(db)
        svc.ship_order(order_id, payload, user=user)
        return dict(jsonable_encoder(svc.get_order_detail(order_id)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint=f"POST /api/v1/orders/{order_id}/ship",
        payload=payload,
        status_code=200,
        action=_action,
    )


@router.post("/{order_id}/cancel", response_model=OrderDetailResponse)
def cancel_order(
    order_id: int,
    payload: OrderCancelRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        svc = OrderService(db)
        svc.cancel_order(order_id, payload, user=user)
        return dict(jsonable_encoder(svc.get_order_detail(order_id)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint=f"POST /api/v1/orders/{order_id}/cancel",
        payload=payload,
        status_code=200,
        action=_action,
    )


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


@router.get("/{order_id}/communications")
def list_order_communications(
    order_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
) -> list[dict[str, object]]:
    from sqlalchemy import select

    from app.models.orders import OrderCommunication
    from app.schemas.ai import OrderCommunicationResponse

    rows = list(
        db.scalars(
            select(OrderCommunication)
            .where(OrderCommunication.order_id == order_id)
            .order_by(OrderCommunication.id.desc())
        )
    )
    return [OrderCommunicationResponse.model_validate(r).model_dump(mode="json") for r in rows]


@router.post("/{order_id}/communications", status_code=201)
def save_order_communication(
    order_id: int,
    payload: "OrderCommunicationCreate",
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_communication_writer)],
) -> dict[str, object]:
    from app.core.errors import NotFoundError
    from app.models.orders import Order, OrderCommunication
    from app.schemas.ai import OrderCommunicationResponse
    from app.services.audit import record_audit

    order = db.get(Order, order_id)
    if not order:
        raise NotFoundError(f"Order {order_id} not found")
    comm = OrderCommunication(
        order_id=order_id,
        message=payload.message.strip(),
        created_by=user.username,
    )
    db.add(comm)
    db.flush()
    record_audit(
        db,
        user=user,
        action="ORDER_COMMUNICATION_SAVE",
        entity_type="order",
        entity_id=order_id,
        after_json={"communication_id": comm.id},
    )
    db.commit()
    db.refresh(comm)
    return OrderCommunicationResponse.model_validate(comm).model_dump(mode="json")
