from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.auth import User, require_planner
from app.core.database import get_db
from app.core.errors import UnprocessableError
from app.engine.forecasting import HORIZONS
from app.schemas.forecasting import DemandForecastResponse
from app.services.forecasting import forecast_demand

router = APIRouter(prefix="/forecasting", tags=["forecasting"])


@router.get("/demand")
def get_demand_forecast(
    response: Response,
    _user: Annotated[User, Depends(require_planner)],
    db: Annotated[Session, Depends(get_db)],
    sku_id: Annotated[int, Query(ge=1)],
    location_id: Annotated[int, Query(ge=1)],
    horizon_days: Annotated[int, Query(ge=7, le=90)] = 30,
) -> DemandForecastResponse:
    """Read a warehouse's historical order demand and advisory projection for one SKU."""
    if horizon_days not in HORIZONS:
        options = ", ".join(map(str, HORIZONS))
        raise UnprocessableError(f"horizon_days must be one of {options}")
    response.headers["Cache-Control"] = "private, no-store"
    return forecast_demand(db, sku_id, location_id, horizon_days)
