from collections import defaultdict
from datetime import date, timedelta
from itertools import pairwise
from statistics import fmean

import pytest

from app.engine.forecasting import demand_trend, fit_demand
from scripts.historical_demand import HISTORICAL_ORDER_PREFIX, generate_historical_orders
from scripts.historical_demand_patterns import PROFILES, SPARSE_SCOPES, WAREHOUSES

AS_OF = date(2026, 12, 13)


def _evidence() -> dict[tuple[str, str], list[int]]:
    demand: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0] * 360)
    for order in generate_historical_orders(AS_OF):
        for line in order.lines:
            if line.shipped_qty:
                index = 360 - (AS_OF - order.day).days
                demand[line.sku_code, order.warehouse_code][index] += line.shipped_qty
    return dict(demand)


def test_reproducible_positive_lifecycle_plans() -> None:
    orders = generate_historical_orders(AS_OF)
    assert orders == generate_historical_orders(AS_OF, days=360, seed=2045)
    assert orders != generate_historical_orders(AS_OF, seed=1024)
    assert 3000 <= len(orders) <= 5000
    assert len({order.number for order in orders}) == len(orders)
    assert [order.day for order in orders] == sorted(order.day for order in orders)
    assert orders[0].day == AS_OF - timedelta(days=360)
    assert orders[-1].day == AS_OF - timedelta(days=1)
    assert all(order.customer.startswith("Synthetic Demo / ") for order in orders)
    assert all(order.number.startswith(HISTORICAL_ORDER_PREFIX) for order in orders)
    assert {order.priority for order in orders} == {"HIGH", "MED", "LOW"}
    assert sum(order.status == "SHIPPED" for order in orders) > len(orders) * 0.8
    assert any(len(order.lines) > 1 for order in orders)
    assert any(order.status == "DRAFT" for order in orders)
    assert any(
        order.status == "CANCELED" and any(line.shipped_qty > 0 for line in order.lines)
        for order in orders
    )
    for order in orders:
        assert len({line.sku_code for line in order.lines}) == len(order.lines)
        for line in order.lines:
            assert 0 <= line.shipped_qty <= line.requested_qty
            assert line.requested_qty > 0
            assert isinstance(line.requested_qty, int) and isinstance(line.shipped_qty, int)
            if order.status == "DRAFT":
                assert line.shipped_qty == 0
            elif order.status == "SHIPPED":
                assert line.shipped_qty == line.requested_qty
            else:
                assert line.shipped_qty < line.requested_qty


def test_calendar_means_and_explicit_coverage() -> None:
    demand = _evidence()
    expected = set(SPARSE_SCOPES)
    for sku, (_, rates, full) in PROFILES.items():
        for warehouse in full:
            expected.add((sku, warehouse))
            assert fmean(demand[sku, warehouse]) == rates[WAREHOUSES.index(warehouse)]
    assert set(demand) == expected
    assert ("SKU-1015", "BLR") not in demand
    for scope in SPARSE_SCOPES:
        history = demand[scope]
        assert 1 <= sum(qty > 0 for qty in history) <= 3
        assert fit_demand(history, 7) is None


def test_shape_is_visible_without_forcing_model_selection() -> None:
    demand = _evidence()
    for (sku, warehouse), daily in demand.items():
        pattern, _, full = PROFILES[sku]
        if warehouse not in full:
            continue
        if pattern in {"increasing", "decreasing"}:
            expansion = fmean(daily[-28:]) / fmean(daily[:28])
            low, high = (1.45, 1.72) if pattern == "increasing" else (0.48, 0.69)
            assert low <= expansion <= high
            assert demand_trend(daily) == pattern
        if pattern == "stable":
            assert demand_trend(daily) == "stable"
        if pattern == "intermittent":
            active = [index for index, qty in enumerate(daily) if qty]
            assert len(active) < len(daily) // 3
            assert min(right - left for left, right in pairwise(active)) >= 3
        if pattern == "seasonal":
            assert max(daily) > fmean(daily) * 1.35
            assert max(daily) - min(daily) > fmean(daily) * 0.6


@pytest.mark.parametrize("horizon", [7, 14, 30, 60, 90])
def test_fixture_supports_all_forecast_horizons(horizon: int) -> None:
    fit = fit_demand(_evidence()["SKU-1001", "BOM"], horizon)
    assert fit is not None
    assert len(fit.future) == horizon
    assert fit.mae is not None
    assert fit.selection_blocks >= 2 and fit.validation_points >= horizon


def test_completed_days_are_configurable_and_bounded() -> None:
    orders = generate_historical_orders(AS_OF, days=10, seed=23)
    assert {order.day for order in orders} == {
        AS_OF - timedelta(days=offset) for offset in range(1, 11)
    }
    for invalid in [0, 366]:
        with pytest.raises(ValueError, match="between 1 and 365"):
            generate_historical_orders(AS_OF, days=invalid)
