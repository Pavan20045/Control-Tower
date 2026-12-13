from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import User, get_current_user, get_demo_reader, require_planner
from app.core.database import get_db
from app.models.audit import AuditLog
from app.models.catalog import Sku
from app.models.exceptions import ExceptionType, OrderException
from app.models.orders import Order, Priority
from app.repositories.exception_scope import count_open_exceptions, read_exception_assignments
from app.schemas.actions import (
    AuditLogResponse,
    ExceptionItemResponse,
    ExpediteReceiptRequest,
    OpenExceptionCounts,
    OverridePromisedDateRequest,
    ReassignLocationRequest,
    SplitShipmentRequest,
)
from app.services.actions import PlannerActionService
from app.services.exceptions import exception_display_messages
from app.services.idempotency import run_idempotent

router = APIRouter(tags=["exceptions-and-actions"])


@router.get("/exceptions/open-counts")
def open_exception_counts(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_demo_reader)],
) -> OpenExceptionCounts:
    return count_open_exceptions(db)


@router.get("/exceptions", response_model=list[ExceptionItemResponse])
def list_exceptions(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_demo_reader)],
    status: str = Query(default="open", pattern="^(open|resolved|all)$"),
    type: ExceptionType | None = None,
    priority: Priority | None = None,
    exception_id: int | None = Query(default=None, ge=1),
    sku_id: int | None = Query(default=None, ge=1),
    location_id: int | None = Query(default=None, ge=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> list[ExceptionItemResponse]:
    stmt = (
        select(OrderException, Order, Sku)
        .join(Order, OrderException.order_id == Order.id)
        .join(Sku, OrderException.sku_id == Sku.id)
    )
    if status == "open":
        stmt = stmt.where(OrderException.resolved_at.is_(None))
    elif status == "resolved":
        stmt = stmt.where(OrderException.resolved_at.is_not(None))
    if type is not None:
        stmt = stmt.where(OrderException.exception_type == type)
    if priority is not None:
        stmt = stmt.where(Order.priority == priority)
    if exception_id is not None:
        stmt = stmt.where(OrderException.id == exception_id)
    if sku_id is not None:
        stmt = stmt.where(OrderException.sku_id == sku_id)
    if location_id is not None:
        assignments = read_exception_assignments(db, status=status, sku_id=sku_id)
        scoped_ids = [
            key for key, (_, _, assigned) in assignments.items() if assigned == location_id
        ]
        stmt = stmt.where(OrderException.id.in_(scoped_ids))

    stmt = (
        stmt.order_by(
            OrderException.risk_score.desc(),
            OrderException.first_detected_at.asc(),
            OrderException.id.asc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = [(exc, order, sku) for exc, order, sku in db.execute(stmt)]
    messages = exception_display_messages(db, rows)
    return [
        ExceptionItemResponse(
            id=exc.id,
            order_id=ord_obj.id,
            order_number=ord_obj.order_number,
            customer_name=ord_obj.customer_name,
            line_id=exc.order_line_id,
            sku_code=sku.sku_code,
            type=exc.exception_type,
            severity=exc.severity,
            risk_score=exc.risk_score,
            message=messages[exc.id],
            first_detected_at=exc.first_detected_at,
            resolved_at=exc.resolved_at,
        )
        for exc, ord_obj, sku in rows
    ]


@router.get("/audit-logs", response_model=list[AuditLogResponse])
def list_audit_logs(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
    entity_type: str | None = None,
    entity_id: int | None = None,
    action: str | None = None,
    actor: str | None = None,
    role: str | None = None,
    sort: str = "newest",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> list[AuditLogResponse]:
    from app.services.audit_enricher import enrich_audit_logs

    stmt = select(AuditLog)
    if entity_type is not None:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id is not None:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if action is not None:
        stmt = stmt.where(AuditLog.action == action)
    if actor is not None:
        stmt = stmt.where(AuditLog.actor == actor)
    if role is not None:
        stmt = stmt.where(AuditLog.role == role)
    order_clauses = (
        (AuditLog.created_at.asc(), AuditLog.id.asc())
        if sort == "oldest"
        else (AuditLog.created_at.desc(), AuditLog.id.desc())
    )
    stmt = stmt.order_by(*order_clauses).offset((page - 1) * page_size).limit(page_size)
    rows = list(db.scalars(stmt))
    return [AuditLogResponse.model_validate(item) for item in enrich_audit_logs(db, rows)]


@router.post("/actions/expedite-receipt")
def expedite_receipt(
    payload: ExpediteReceiptRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        return dict(jsonable_encoder(PlannerActionService(db).expedite_receipt(payload, user)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint="POST /api/v1/actions/expedite-receipt",
        payload=payload,
        status_code=200,
        action=_action,
    )


@router.post("/actions/reassign-location")
def reassign_location(
    payload: ReassignLocationRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        return dict(jsonable_encoder(PlannerActionService(db).reassign_location(payload, user)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint="POST /api/v1/actions/reassign-location",
        payload=payload,
        status_code=200,
        action=_action,
    )


@router.post("/actions/override-promised-date")
def override_promised_date(
    payload: OverridePromisedDateRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        return dict(
            jsonable_encoder(PlannerActionService(db).override_promised_date(payload, user))
        )

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint="POST /api/v1/actions/override-promised-date",
        payload=payload,
        status_code=200,
        action=_action,
    )


@router.post("/actions/split-shipment")
def split_shipment(
    payload: SplitShipmentRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        return dict(jsonable_encoder(PlannerActionService(db).split_shipment(payload, user)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint="POST /api/v1/actions/split-shipment",
        payload=payload,
        status_code=200,
        action=_action,
    )
