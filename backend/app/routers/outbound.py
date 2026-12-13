from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.auth import User, get_current_user, get_demo_reader
from app.core.database import get_db
from app.models.orders import Priority
from app.schemas.outbound import (
    OutboundProgress,
    OutboundQueue,
    OutboundReadiness,
    OutboundShipmentHistory,
)
from app.services.outbound import get_outbound_queue
from app.services.outbound_history import get_outbound_shipments

router = APIRouter(prefix="/outbound", tags=["outbound"])


@router.get("", response_model=OutboundQueue)
def outbound_queue(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_demo_reader)],
    q: Annotated[str | None, Query(max_length=128)] = None,
    location_id: Annotated[int | None, Query(ge=1)] = None,
    sku_id: Annotated[int | None, Query(ge=1)] = None,
    priority: Priority | None = None,
    readiness: OutboundReadiness | None = None,
    progress: OutboundProgress | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
) -> OutboundQueue:
    return get_outbound_queue(
        db,
        q=q,
        location_id=location_id,
        sku_id=sku_id,
        priority=priority,
        readiness=readiness,
        progress=progress,
        page=page,
        page_size=page_size,
    )


@router.get("/shipments", response_model=OutboundShipmentHistory)
def outbound_shipments(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
    q: Annotated[str | None, Query(max_length=128)] = None,
    location_id: Annotated[int | None, Query(ge=1)] = None,
    sku_id: Annotated[int | None, Query(ge=1)] = None,
    priority: Priority | None = None,
    progress: OutboundProgress | None = None,
    order_id: Annotated[int | None, Query(ge=1)] = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
) -> OutboundShipmentHistory:
    return get_outbound_shipments(
        db,
        q=q,
        location_id=location_id,
        sku_id=sku_id,
        priority=priority,
        progress=progress,
        order_id=order_id,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )
