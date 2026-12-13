from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.engine.forecasting import DemandTrend, ForecastMethod

HistoryProvenance = Literal["synthetic_demo", "mixed", "operational", "none"]


class DemandPoint(BaseModel):
    date: date
    quantity: float


class ForecastReliability(BaseModel):
    message: str
    validation_points: int = 0
    mae: float | None = None


class DemandForecastResponse(BaseModel):
    sku_id: int
    location_id: int
    horizon_days: int
    as_of: date
    timezone: str
    uom: str | None
    status: Literal["ready", "insufficient_data"] = "insufficient_data"
    history_provenance: HistoryProvenance = "none"
    history: list[DemandPoint]
    forecast: list[DemandPoint]
    forecast_total: float | None = None
    average_daily_demand: float | None = None
    trend: DemandTrend = "unknown"
    method: ForecastMethod | None = None
    methodology: str
    reliability: ForecastReliability
    notes: list[str]
