from collections.abc import Callable, Sequence
from dataclasses import dataclass
from statistics import fmean
from typing import Literal

from app.engine.forecast_methods import exponential_smoothing, intermittent, moving_average

ForecastMethod = Literal["moving_average", "exponential_smoothing", "intermittent"]
DemandTrend = Literal["increasing", "decreasing", "stable", "unknown"]
Predictor = Callable[[Sequence[int], int], list[float]]
HORIZONS = (7, 14, 30, 60, 90)
MIN_HISTORY_DAYS = 28
MIN_DEMAND_DAYS = 4
MIN_VALIDATION_BLOCKS = 3
MAX_VALIDATION_BLOCKS = 5

_METHODS: dict[ForecastMethod, Predictor] = {
    "moving_average": moving_average,
    "exponential_smoothing": exponential_smoothing,
    "intermittent": intermittent,
}


@dataclass(frozen=True)
class ForecastFit:
    method: ForecastMethod
    future: list[float]
    selection_blocks: int
    validation_points: int
    mae: float | None


def has_history(history: Sequence[int]) -> bool:
    """Require sufficient calendar coverage and observed demand, not just old records."""
    return len(history) >= MIN_HISTORY_DAYS and _demand_days(history) >= MIN_DEMAND_DAYS


def _demand_days(history: Sequence[int]) -> int:
    return sum(demand > 0 for demand in history)


def _is_sparse(history: Sequence[int]) -> bool:
    # At least half of calendar days have zero observed demand.
    return _demand_days(history) * 2 <= len(history)


def _validation_origins(history: Sequence[int], horizon: int) -> list[int]:
    """Use disjoint, full-horizon holdouts with expanding chronological training."""
    possible = (len(history) - horizon * blocks for blocks in range(MAX_VALIDATION_BLOCKS, 0, -1))
    origins = [origin for origin in possible if origin >= MIN_HISTORY_DAYS]
    return [origin for origin in origins if has_history(history[:origin])]


def _validation_mae(
    predict: Predictor, history: Sequence[int], horizon: int, origins: Sequence[int]
) -> float:
    errors: list[float] = []
    for origin in origins:
        forecast = predict(history[:origin], horizon)
        actual = history[origin : origin + horizon]
        errors.extend(abs(predicted - qty) for predicted, qty in zip(forecast, actual, strict=True))
    return fmean(errors)


def _select_method(history: Sequence[int], horizon: int, origins: Sequence[int]) -> ForecastMethod:
    candidates: list[ForecastMethod] = ["moving_average", "exponential_smoothing"]
    # Intermittent eligibility uses training demand only.
    if _is_sparse(history[: origins[0]]):
        candidates.append("intermittent")
    scores = {
        name: _validation_mae(_METHODS[name], history, horizon, origins) for name in candidates
    }
    return min(candidates, key=scores.__getitem__)


def _default_fit(history: Sequence[int], horizon: int) -> ForecastFit:
    method: ForecastMethod = "intermittent" if _is_sparse(history) else "moving_average"
    return ForecastFit(method, _METHODS[method](history, horizon), 0, 0, None)


def fit_demand(history: Sequence[int], horizon: int) -> ForecastFit | None:
    """Fit forecast models with separate chronological selection and error holdouts."""
    if not has_history(history) or len(history) < horizon:
        return None
    origins = _validation_origins(history, horizon)
    if len(origins) < MIN_VALIDATION_BLOCKS:
        return _default_fit(history, horizon)

    # Keep at least two full-horizon blocks for selection and never use the final
    # one or two blocks to choose the method that their reported error evaluates.
    evaluation_blocks = min(2, len(origins) - 2)
    selection, evaluation = origins[:-evaluation_blocks], origins[-evaluation_blocks:]
    if _demand_days(history[selection[0] : evaluation[0]]) < MIN_DEMAND_DAYS:
        return _default_fit(history, horizon)
    method = _select_method(history, horizon, selection)
    future = _METHODS[method](history, horizon)
    if _demand_days(history[evaluation[0] :]) < MIN_DEMAND_DAYS:
        return ForecastFit(method, future, len(selection), 0, None)
    error = _validation_mae(_METHODS[method], history, horizon, evaluation)
    return ForecastFit(method, future, len(selection), len(evaluation) * horizon, error)


def demand_trend(history: Sequence[int]) -> DemandTrend:
    """Compare the first and last halves of up to the most recent 56 days."""
    if not has_history(history):
        return "unknown"
    recent = history[-56:]
    half = len(recent) // 2
    older, latest = fmean(recent[:half]), fmean(recent[-half:])
    change = latest - older
    if abs(change) <= max(0.1, older * 0.1):
        return "stable"
    return "increasing" if change > 0 else "decreasing"
