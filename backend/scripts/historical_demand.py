"""Pure, reproducible order plans for the optional synthetic demand fixture."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from random import Random

from app.core.demo_history import HISTORICAL_ORDER_PREFIX as HISTORICAL_ORDER_PREFIX
from scripts.historical_demand_patterns import PROFILES, SPARSE_SCOPES, WAREHOUSES, daily_quantities

DEFAULT_HISTORY_DAYS = 360
DEFAULT_HISTORY_SEED = 2045
_CUSTOMERS = (
    "Asterfield Office Goods",
    "Bellriver Retail Studio",
    "Cedarcurve Trading",
    "Driftwell Marketplace",
    "Evercanopy Devices",
    "Foxbramble Supplies",
    "Goldfen Workspace",
    "Hollowbridge Retail",
    "Morrowstrand Wholesale",
    "Northquill Distributors",
    "Ridgepebble Industries",
    "Sparrowmere Business Supply",
)


@dataclass(frozen=True)
class HistoricalLine:
    sku_code: str
    requested_qty: int
    shipped_qty: int


@dataclass(frozen=True)
class HistoricalOrder:
    number: str
    customer: str
    priority: str
    warehouse_code: str
    day: date
    status: str
    lines: tuple[HistoricalLine, ...]


def _warehouse_demands(
    calendar: Sequence[date], warehouse: str, rng: Random
) -> list[list[HistoricalLine]]:
    positions: list[list[HistoricalLine]] = [[] for _ in calendar]
    warehouse_index = WAREHOUSES.index(warehouse)
    for sku, (pattern, rates, full_warehouses) in PROFILES.items():
        if warehouse in full_warehouses:
            demand = daily_quantities(pattern, rates[warehouse_index], calendar, rng)
            for index, quantity in enumerate(demand):
                if quantity > 0:
                    positions[index].append(HistoricalLine(sku, quantity, quantity))
        elif (sku, warehouse) in SPARSE_SCOPES:
            # Fewer than four demand days preserves a useful insufficient-data fixture.
            for index in rng.sample(range(len(calendar)), min(3, len(calendar))):
                quantity = rng.randint(1, max(2, round(rates[warehouse_index] * 2)))
                positions[index].append(HistoricalLine(sku, quantity, quantity))
    return positions


def _order_payloads(
    pool: list[HistoricalLine], rng: Random
) -> Iterator[tuple[str, tuple[HistoricalLine, ...]]]:
    rng.shuffle(pool)
    offset = 0
    while offset < len(pool):
        size = rng.choices((1, 2, 3), weights=(0.58, 0.34, 0.08))[0]
        lines = tuple(pool[offset : offset + size])
        offset += size
        if rng.random() < 0.048:
            yield (
                "CANCELED",
                tuple(
                    HistoricalLine(
                        line.sku_code, line.requested_qty + rng.randint(1, 6), line.shipped_qty
                    )
                    for line in lines
                ),
            )
        else:
            yield "SHIPPED", lines
        if rng.random() < 0.036:
            status = rng.choice(("CANCELED", "DRAFT"))
            yield status, (HistoricalLine(lines[0].sku_code, rng.randint(1, 11), 0),)


def generate_historical_orders(
    as_of: date, *, days: int = DEFAULT_HISTORY_DAYS, seed: int = DEFAULT_HISTORY_SEED
) -> list[HistoricalOrder]:
    """Plan synthetic orders on completed local calendar days, excluding as_of."""
    if not 1 <= days <= 365:
        raise ValueError("Historical demand days must be between 1 and 365.")
    calendar = [as_of - timedelta(days=days - offset) for offset in range(days)]
    rng = Random(seed)
    by_warehouse = {
        warehouse: _warehouse_demands(calendar, warehouse, rng) for warehouse in WAREHOUSES
    }
    orders: list[HistoricalOrder] = []
    for index, day in enumerate(calendar):
        for warehouse in WAREHOUSES:
            for status, lines in _order_payloads(by_warehouse[warehouse][index], rng):
                orders.append(
                    HistoricalOrder(
                        number=f"{HISTORICAL_ORDER_PREFIX}{day:%Y%m}-{len(orders) + 1:05d}",
                        customer=f"Synthetic Demo / {rng.choice(_CUSTOMERS)}",
                        priority=rng.choices(("HIGH", "MED", "LOW"), (0.14, 0.63, 0.23))[0],
                        warehouse_code=warehouse,
                        day=day,
                        status=status,
                        lines=lines,
                    )
                )
    return orders
