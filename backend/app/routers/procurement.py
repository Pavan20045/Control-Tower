from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.auth import User, get_current_user, require_planner
from app.core.database import get_db
from app.models.procurement import PurchaseOrderStatus
from app.schemas.procurement import (
    LegacyPurchaseOrderTransitionRequest,
    PurchaseOrderCreate,
    PurchaseOrderResponse,
    PurchaseOrderTransitionRequest,
    SupplierCreate,
    SupplierResponse,
    SupplierUpdate,
)
from app.services.idempotency import run_idempotent
from app.services.procurement import ProcurementService

router = APIRouter(tags=["procurement"])


@router.get("/suppliers", response_model=list[SupplierResponse])
def list_suppliers(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
    q: str | None = None,
) -> list[SupplierResponse]:
    return [SupplierResponse.model_validate(s) for s in ProcurementService(db).list_suppliers(q)]


@router.post("/suppliers", response_model=SupplierResponse, status_code=201)
def create_supplier(
    payload: SupplierCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        sup = ProcurementService(db).create_supplier(payload, user)
        db.flush()
        db.refresh(sup)
        return dict(jsonable_encoder(SupplierResponse.model_validate(sup)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint="POST /api/v1/suppliers",
        payload=payload,
        status_code=201,
        action=_action,
    )


@router.patch("/suppliers/{supplier_id}", response_model=SupplierResponse)
def update_supplier(
    supplier_id: int,
    payload: SupplierUpdate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
) -> SupplierResponse:
    sup = ProcurementService(db).update_supplier(supplier_id, payload, user)
    db.commit()
    db.refresh(sup)
    return SupplierResponse.model_validate(sup)


@router.get("/purchase-orders/next-number")
def get_next_po_number(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
) -> dict[str, str]:
    return {"po_number": ProcurementService(db).next_po_number()}


@router.get("/purchase-orders", response_model=list[PurchaseOrderResponse])
def list_purchase_orders(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
    status: PurchaseOrderStatus | None = None,
    q: str | None = None,
) -> list[PurchaseOrderResponse]:
    return [
        PurchaseOrderResponse.model_validate(p)
        for p in ProcurementService(db).list_purchase_orders(status=status, q=q)
    ]


@router.post("/purchase-orders", response_model=PurchaseOrderResponse, status_code=201)
def create_purchase_order(
    payload: PurchaseOrderCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        po = ProcurementService(db).create_po(payload, user)
        db.flush()
        db.refresh(po)
        return dict(jsonable_encoder(PurchaseOrderResponse.model_validate(po)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint="POST /api/v1/purchase-orders",
        payload=payload,
        status_code=201,
        action=_action,
    )


def _po_transition(
    po_id: int,
    target: PurchaseOrderStatus,
    payload: PurchaseOrderTransitionRequest,
    db: Session,
    user: User,
    idempotency_key: str | None,
    endpoint: str,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        po = ProcurementService(db).transition_po(po_id, target, payload, user)
        db.flush()
        db.refresh(po)
        return dict(jsonable_encoder(PurchaseOrderResponse.model_validate(po)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint=endpoint,
        payload=(
            payload
            if payload.lines is not None
            else LegacyPurchaseOrderTransitionRequest.model_validate(payload.model_dump())
        ),
        status_code=200,
        action=_action,
        reserve_before_action=True,
    )


@router.post("/purchase-orders/{po_id}/approve", response_model=PurchaseOrderResponse)
def approve_po(
    po_id: int,
    payload: PurchaseOrderTransitionRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    return _po_transition(
        po_id,
        PurchaseOrderStatus.APPROVED,
        payload,
        db,
        user,
        idempotency_key,
        f"POST /api/v1/purchase-orders/{po_id}/approve",
    )


@router.post("/purchase-orders/{po_id}/order", response_model=PurchaseOrderResponse)
def order_po(
    po_id: int,
    payload: PurchaseOrderTransitionRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    return _po_transition(
        po_id,
        PurchaseOrderStatus.ORDERED,
        payload,
        db,
        user,
        idempotency_key,
        f"POST /api/v1/purchase-orders/{po_id}/order",
    )


@router.post("/purchase-orders/{po_id}/confirm", response_model=PurchaseOrderResponse)
def confirm_po(
    po_id: int,
    payload: PurchaseOrderTransitionRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    return _po_transition(
        po_id,
        PurchaseOrderStatus.SUPPLIER_CONFIRMED,
        payload,
        db,
        user,
        idempotency_key,
        f"POST /api/v1/purchase-orders/{po_id}/confirm",
    )


@router.post("/purchase-orders/{po_id}/cancel", response_model=PurchaseOrderResponse)
def cancel_po(
    po_id: int,
    payload: PurchaseOrderTransitionRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    return _po_transition(
        po_id,
        PurchaseOrderStatus.CANCELED,
        payload,
        db,
        user,
        idempotency_key,
        f"POST /api/v1/purchase-orders/{po_id}/cancel",
    )
