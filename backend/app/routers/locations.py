from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.auth import User, get_current_user, require_planner
from app.core.database import get_db
from app.schemas.catalog import LocationCreate, LocationResponse, LocationUpdate
from app.services.catalog import LocationService
from app.services.idempotency import run_idempotent

router = APIRouter(prefix="/locations", tags=["locations"])


@router.get("", response_model=list[LocationResponse])
def list_locations(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
) -> list[LocationResponse]:
    return [LocationResponse.model_validate(loc) for loc in LocationService(db).list_locations()]


@router.post("", response_model=LocationResponse, status_code=201)
def create_location(
    payload: LocationCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        loc = LocationService(db).create_location(payload, user=user)
        db.flush()
        db.refresh(loc)
        return dict(jsonable_encoder(LocationResponse.model_validate(loc)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint="POST /api/v1/locations",
        payload=payload,
        status_code=201,
        action=_action,
    )


@router.get("/{location_id}", response_model=LocationResponse)
def get_location(
    location_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
) -> LocationResponse:
    return LocationResponse.model_validate(LocationService(db).get_location(location_id))


@router.patch("/{location_id}", response_model=LocationResponse)
def update_location(
    location_id: int,
    payload: LocationUpdate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
) -> LocationResponse:
    return LocationResponse.model_validate(
        LocationService(db).update_location(location_id, payload, user=user)
    )
