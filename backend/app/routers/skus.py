from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.auth import User, get_current_user, require_planner
from app.core.database import get_db
from app.schemas.catalog import SkuCreate, SkuResponse, SkuUpdate
from app.services.catalog import SkuService
from app.services.idempotency import run_idempotent
from app.services.timeline import TimelineEvent, get_sku_timeline

router = APIRouter(prefix="/skus", tags=["skus"])


@router.get("", response_model=list[SkuResponse])
def list_skus(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
) -> list[SkuResponse]:
    return [SkuResponse.model_validate(s) for s in SkuService(db).list_skus()]


@router.post("", response_model=SkuResponse, status_code=201)
def create_sku(
    payload: SkuCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        sku = SkuService(db).create_sku(payload, user=user)
        db.flush()
        db.refresh(sku)
        return dict(jsonable_encoder(SkuResponse.model_validate(sku)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint="POST /api/v1/skus",
        payload=payload,
        status_code=201,
        action=_action,
    )


@router.get("/{sku_id}/timeline", response_model=list[TimelineEvent])
def get_timeline(
    sku_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
    location_ids: str | None = Query(default=None),
) -> list[TimelineEvent]:
    loc_list = [int(x) for x in location_ids.split(",") if x.strip()] if location_ids else None
    return get_sku_timeline(db, sku_id, loc_list)


@router.get("/{sku_id}", response_model=SkuResponse)
def get_sku(
    sku_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
) -> SkuResponse:
    return SkuResponse.model_validate(SkuService(db).get_sku(sku_id))


@router.patch("/{sku_id}", response_model=SkuResponse)
def update_sku(
    sku_id: int,
    payload: SkuUpdate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
) -> SkuResponse:
    return SkuResponse.model_validate(SkuService(db).update_sku(sku_id, payload, user=user))
