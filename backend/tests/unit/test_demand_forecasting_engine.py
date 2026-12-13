import math
from collections.abc import Callable, Sequence

import pytest

from app.engine.forecast_methods import exponential_smoothing, intermittent, moving_average
from app.engine.forecasting import HORIZONS, demand_trend, fit_demand


@pytest.mark.parametrize(
    ("history", "trend"),
    [(list(range(1, 121)), "increasing"), (list(range(120, 0, -1)), "decreasing")],
)
def test_linear_demand_is_detected_and_forecast_with_damped_smoothing(
    history: list[int], trend: str
) -> None:
    fit = fit_demand(history, 7)
    assert fit is not None
    assert fit.method == "exponential_smoothing"
    assert fit.mae is not None and fit.mae >= 0
    assert fit.validation_points == 14
    assert demand_trend(history) == trend
    delta = fit.future[-1] - fit.future[0]
    assert (delta > 0) if trend == "increasing" else (delta < 0)
    assert all(qty >= 0 for qty in fit.future)


@pytest.mark.parametrize("horizon", HORIZONS)
def test_stable_demand_all_horizons(horizon: int) -> None:
    history = [12] * 365
    fit = fit_demand(history, horizon)
    assert fit is not None
    assert fit.method == "moving_average"
    assert fit.future == [12] * horizon
    assert fit.mae == 0
    assert demand_trend(history) == "stable"


def test_intermittent_default_never_claims_accuracy_without_holdouts() -> None:
    history = [8 if index % 5 == 0 else 0 for index in range(35)]
    fit = fit_demand(history, 30)
    assert fit is not None
    assert fit.method == "intermittent"
    assert 0 < fit.future[0] < 8
    assert fit.future == intermittent(history, 30)
    assert (fit.selection_blocks, fit.validation_points, fit.mae) == (0, 0, None)


@pytest.mark.parametrize("history", [[], [4] * 27, [2] * 3 + [0] * 90, [0] * 365])
def test_insufficient_history_produces_no_points_and_no_trend(history: list[int]) -> None:
    assert fit_demand(history, 7) is None
    assert demand_trend(history) == "unknown"


def test_horizon_longer_than_evidence_has_no_forecast() -> None:
    assert fit_demand([10] * 89, 90) is None


def test_held_out_blocks_do_not_change_the_selected_method() -> None:
    base = list(range(1, 121))
    changed = base[:-14] + [1] * 14
    baseline, adjusted = fit_demand(base, 7), fit_demand(changed, 7)
    assert baseline is not None and adjusted is not None
    assert baseline.method == adjusted.method == "exponential_smoothing"
    assert adjusted.mae is not None and baseline.mae is not None
    assert adjusted.mae > baseline.mae
    assert adjusted.future != baseline.future  # Final model refits using all available history.


@pytest.mark.parametrize("predict", [moving_average, exponential_smoothing, intermittent])
def test_methods_return_finite_nonnegative_values(
    predict: Callable[[Sequence[int], int], list[float]],
) -> None:

    assert all(math.isfinite(qty) and qty >= 0 for qty in predict([20, 10, 0, 0], 90))
