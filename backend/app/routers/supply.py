from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.auth import Role, User, get_demo_reader, require_planner
from app.core.database import get_db
from app.models.supply import Receipt, ReceiptStatus
from app.schemas.supply import (
    InventoryAdjustRequest,
    InventoryBalanceResponse,
    ReceiptBulkCreate,
    ReceiptCreate,
    ReceiptReceiveRequest,
    ReceiptResponse,
    ReceiptTransitionRequest,
    ReceiptUpdate,
)
from app.services.idempotency import run_idempotent
from app.services.inventory import InventoryService
from app.services.planning import get_atp
from app.services.supply import SupplyService

router = APIRouter(tags=["supply"])


@router.get("/atp")
def get_atp_buckets(
    sku_id: int,
    location_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_demo_reader)],
) -> list[dict[str, object]]:
    buckets = get_atp(db, sku_id, location_id)
    return [{"date": d.isoformat(), "cumulative_atp": qty} for d, qty in buckets]


@router.get("/inventory", response_model=list[InventoryBalanceResponse])
def list_inventory(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_demo_reader)],
    sku_id: int | None = None,
    location_id: int | None = None,
) -> list[InventoryBalanceResponse]:
    balances = InventoryService(db).list_balances(sku_id=sku_id, location_id=location_id)
    return [InventoryBalanceResponse.model_validate(b) for b in balances]


@router.post("/inventory/adjust", response_model=InventoryBalanceResponse)
def adjust_inventory(
    payload: InventoryAdjustRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        bal = InventoryService(db).adjust_inventory(payload, user=user)
        db.flush()
        db.refresh(bal)
        return dict(jsonable_encoder(InventoryBalanceResponse.model_validate(bal)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint="POST /api/v1/inventory/adjust",
        payload=payload,
        status_code=200,
        action=_action,
        reserve_before_action=True,
    )


@router.get("/receipts", response_model=list[ReceiptResponse])
def list_receipts(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_demo_reader)],
    sku_id: int | None = None,
    status: ReceiptStatus | None = None,
) -> list[ReceiptResponse]:
    receipts = SupplyService(db).list_receipts(sku_id=sku_id, status=status)
    return [_receipt_response(r, user) for r in receipts]


@router.post("/receipts", response_model=ReceiptResponse, status_code=201)
def create_receipt(
    payload: ReceiptCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        rec = SupplyService(db).create_receipt(payload, user=user)
        db.flush()
        db.refresh(rec)
        return dict(jsonable_encoder(ReceiptResponse.model_validate(rec)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint="POST /api/v1/receipts",
        payload=payload,
        status_code=201,
        action=_action,
    )


@router.post("/receipts/bulk", status_code=201)
def bulk_create_receipts(
    payload: ReceiptBulkCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        ids = SupplyService(db).bulk_create_receipts(payload, user=user)
        return {"created_ids": ids}

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint="POST /api/v1/receipts/bulk",
        payload=payload,
        status_code=201,
        action=_action,
    )


@router.get("/receipts/{receipt_id}", response_model=ReceiptResponse)
def get_receipt(
    receipt_id: int,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_demo_reader)],
) -> ReceiptResponse:
    return _receipt_response(SupplyService(db).get_receipt(receipt_id), user)


def _receipt_response(receipt: Receipt, user: User) -> ReceiptResponse:
    response = ReceiptResponse.model_validate(receipt)
    # Procurement remains sign-in-only even for read-only synthetic demos.
    if user.role == Role.GUEST:
        response.purchase_order_id = None
    return response


@router.patch("/receipts/{receipt_id}", response_model=ReceiptResponse)
def update_receipt(
    receipt_id: int,
    payload: ReceiptUpdate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
) -> ReceiptResponse:
    rec = SupplyService(db).update_receipt(receipt_id, payload, user=user)
    db.commit()
    db.refresh(rec)
    return ReceiptResponse.model_validate(rec)


@router.post("/receipts/{receipt_id}/ship-in-transit", response_model=ReceiptResponse)
def ship_in_transit(
    receipt_id: int,
    payload: ReceiptTransitionRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        rec = SupplyService(db).ship_in_transit(receipt_id, payload, user=user)
        db.flush()
        db.refresh(rec)
        return dict(jsonable_encoder(ReceiptResponse.model_validate(rec)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint=f"POST /api/v1/receipts/{receipt_id}/ship-in-transit",
        payload=payload,
        status_code=200,
        action=_action,
    )


@router.post("/receipts/{receipt_id}/receive", response_model=ReceiptResponse)
def receive_receipt(
    receipt_id: int,
    payload: ReceiptReceiveRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        rec = SupplyService(db).receive_receipt(receipt_id, payload, user=user)
        db.flush()
        db.refresh(rec)
        return dict(jsonable_encoder(ReceiptResponse.model_validate(rec)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint=f"POST /api/v1/receipts/{receipt_id}/receive",
        payload=(
            payload
            if payload.quantity is not None
            else ReceiptTransitionRequest(version=payload.version, reason=payload.reason)
        ),
        status_code=200,
        action=_action,
        reserve_before_action=True,
    )


@router.post("/receipts/{receipt_id}/cancel", response_model=ReceiptResponse)
def cancel_receipt(
    receipt_id: int,
    payload: ReceiptTransitionRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        rec = SupplyService(db).cancel_receipt(receipt_id, payload, user=user)
        db.flush()
        db.refresh(rec)
        return dict(jsonable_encoder(ReceiptResponse.model_validate(rec)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint=f"POST /api/v1/receipts/{receipt_id}/cancel",
        payload=payload,
        status_code=200,
        action=_action,
    )
