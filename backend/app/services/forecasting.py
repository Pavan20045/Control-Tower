from collections import defaultdict
from collections.abc import Sequence
from datetime import date, timedelta
from statistics import fmean

from sqlalchemy.orm import Session

from app.core.clock import business_date, business_midnight_utc, now_utc, warehouse_zone
from app.core.errors import NotFoundError
from app.engine.forecasting import (
    MIN_DEMAND_DAYS,
    MIN_HISTORY_DAYS,
    ForecastFit,
    ForecastMethod,
    demand_trend,
    fit_demand,
)
from app.repositories.catalog import LocationRepository, SkuRepository
from app.repositories.forecasting import BookedDemand, DemandHistoryRepository
from app.schemas.forecasting import (
    DemandForecastResponse,
    DemandPoint,
    ForecastReliability,
    HistoryProvenance,
)

LOOKBACK_DAYS = 365
DAY = timedelta(days=1)
_METHOD_NAMES: dict[ForecastMethod, str] = {
    "moving_average": "Trailing 14-day moving average",
    "exponential_smoothing": "Damped Holt exponential smoothing",
    "intermittent": "Croston-SBA intermittent demand",
}
_NOTES = (
    "Booked demand is dated by confirmation or, for a line added later, its creation date. "
    "Today's incomplete warehouse-local day is excluded from history.",
    "Each active line contributes its latest requested quantity once, including open or partial "
    "orders. Canceled orders and removed lines contribute only quantities already shipped.",
    "Warehouse attribution uses the line's recorded preference, then the order's recorded "
    "preference. Unassigned demand, drafts, and orders without a confirmation timestamp "
    "are excluded; allocations and shipment events do not assign demand.",
    "This is a retrospective view of current order quantities, cancellations and warehouse "
    "preferences, not a reconstructed audit snapshot. Zero days reflect no qualifying "
    "recorded demand after the first positive observation within the last 365 completed days.",
    "Advisory only. The forecast is not added to backlog and does not change allocation, "
    "available-to-promise, or inventory. No confidence intervals are estimated.",
)


def _daily_history(rows: Sequence[BookedDemand], end: date, timezone: str) -> list[DemandPoint]:
    by_day: dict[date, int] = defaultdict(int)
    for row in rows:
        by_day[business_date(row.stamp, timezone)] += row.quantity
    if not by_day:
        return []
    first = min(by_day)
    days = (end - first).days + 1
    return [
        DemandPoint(date=first + DAY * offset, quantity=by_day[first + DAY * offset])
        for offset in range(days)
    ]


def _history_provenance(rows: Sequence[BookedDemand]) -> HistoryProvenance:
    if not rows:
        return "none"
    kinds = {row.synthetic_demo for row in rows}
    if len(kinds) == 2:
        return "mixed"
    return "synthetic_demo" if True in kinds else "operational"


def _insufficient(horizon: int) -> str:
    return (
        f"This horizon requires at least {max(MIN_HISTORY_DAYS, horizon)} completed calendar days "
        f"from the first qualifying demand observation and {MIN_DEMAND_DAYS} distinct demand days. "
        "No prediction or accuracy estimate is available."
    )


def _reliability(fit: ForecastFit, provenance: HistoryProvenance) -> ForecastReliability:
    if fit.mae is None:
        choice = (
            "The method was selected with chronological validation."
            if fit.selection_blocks
            else "A history-based default was used."
        )
        return ForecastReliability(
            message=f"{choice} Independent full-horizon holdouts lack enough demand "
            "observations to report forecast error."
        )
    scope = (
        "This score uses qualifying history that includes synthetic demo orders; it is not a "
        "measure of real-world forecast accuracy."
        if provenance in {"synthetic_demo", "mixed"}
        else "Past error does not guarantee future accuracy."
    )
    return ForecastReliability(
        message="Historical mean absolute error in units per day from later, disjoint, "
        f"full-horizon blocks not used to choose the method. {scope}",
        validation_points=fit.validation_points,
        mae=round(fit.mae, 2),
    )


def _apply_fit(
    response: DemandForecastResponse, fit: ForecastFit, history: Sequence[int]
) -> DemandForecastResponse:
    response.status = "ready"
    response.forecast = [
        DemandPoint(date=response.as_of + DAY * offset, quantity=round(qty, 2))
        for offset, qty in enumerate(fit.future, start=1)
    ]
    response.forecast_total = round(sum(day.quantity for day in response.forecast), 2)
    response.trend = demand_trend(history)
    response.method = fit.method
    response.methodology = _METHOD_NAMES[fit.method]
    response.reliability = _reliability(fit, response.history_provenance)
    return response


def forecast_demand(
    db: Session, sku_id: int, location_id: int, horizon: int
) -> DemandForecastResponse:
    """Calculate an advisory demand forecast from documented order history."""
    sku = SkuRepository(db).get_by_id(sku_id)
    if sku is None:
        raise NotFoundError(f"SKU {sku_id} not found")
    location = LocationRepository(db).get_by_id(location_id)
    if location is None:
        raise NotFoundError(f"Location {location_id} not found")
    timezone = warehouse_zone(location.timezone).key
    today = business_date(now_utc(), timezone)
    start_utc = business_midnight_utc(today - DAY * LOOKBACK_DAYS, timezone)
    end_utc = business_midnight_utc(today, timezone)
    rows = DemandHistoryRepository(db).booked_quantities(sku_id, location_id, start_utc, end_utc)
    history = _daily_history(rows, today - DAY, timezone)
    demand = [int(point.quantity) for point in history]
    response = DemandForecastResponse(
        sku_id=sku.id,
        location_id=location.id,
        horizon_days=horizon,
        as_of=today - DAY,
        timezone=timezone,
        uom=sku.unit_of_measure,
        history_provenance=_history_provenance(rows),
        history=history,
        forecast=[],
        average_daily_demand=round(fmean(demand), 2) if demand else None,
        methodology="Insufficient recorded demand",
        reliability=ForecastReliability(message=_insufficient(horizon)),
        notes=list(_NOTES),
    )
    fit = fit_demand(demand, horizon)
    return _apply_fit(response, fit, demand) if fit else response
