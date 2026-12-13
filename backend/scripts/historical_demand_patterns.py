"""Profiles and calendar demand patterns for the synthetic history fixture."""

from collections.abc import Sequence
from datetime import date
from math import pi, sin
from random import Random
from typing import Literal

DemandPattern = Literal["stable", "increasing", "decreasing", "seasonal", "intermittent"]
WAREHOUSES = ("BOM", "DEL", "BLR")
PROFILES: dict[str, tuple[DemandPattern, tuple[float, float, float], tuple[str, ...]]] = {
    "SKU-1001": ("increasing", (12, 8, 10), WAREHOUSES),
    "SKU-1002": ("increasing", (5, 7, 9), ("BLR",)),
    "SKU-1003": ("increasing", (8, 6, 12), ("BOM", "BLR")),
    "SKU-1004": ("stable", (3, 2, 4), ("BOM",)),
    "SKU-1005": ("stable", (4, 8, 6), ("DEL",)),
    "SKU-1006": ("decreasing", (6, 4, 5), ("BOM",)),
    "SKU-1007": ("increasing", (8, 5, 10), ("BOM", "BLR")),
    "SKU-1008": ("intermittent", (2, 3, 5), ("DEL",)),
    "SKU-1009": ("stable", (18, 15, 12), ("BOM",)),
    "SKU-1010": ("seasonal", (10, 7, 8), ("BLR",)),
    "SKU-1011": ("intermittent", (1, 1, 0.5), ("BOM",)),
    "SKU-1012": ("stable", (25, 20, 15), ("DEL",)),
    "SKU-1013": ("intermittent", (1, 3, 2), ("DEL",)),
    "SKU-1014": ("seasonal", (35, 25, 20), ("BOM",)),
    "SKU-1015": ("stable", (8, 5, 6), ()),
}
SPARSE_SCOPES = (
    ("SKU-1004", "DEL"),
    ("SKU-1008", "BLR"),
    ("SKU-1011", "BLR"),
    ("SKU-1013", "BOM"),
    ("SKU-1015", "BOM"),
)


def _trend(index: int, length: int, amplitude: float) -> float:
    end = max(1, length - 1)
    ramp_days = min(14, max(2, length // 5))
    pivot = end - min(34, length // 3)
    late_ramp = min(1.0, max(0.0, (index - pivot) / ramp_days))
    return 1 + amplitude * (0.52 * index / end + 0.48 * late_ramp)


def _seasonal(day: date, rng: Random) -> float:
    monthly = 0.21 * sin(2 * pi * (day.day - 1) / 30.44)
    weekly = 0.13 * sin(2 * pi * (day.weekday() - 1) / 7)
    promotion = rng.uniform(0.26, 0.62) if rng.random() < 0.035 else 0
    return 1 + monthly + weekly + promotion


def _regular_weights(pattern: DemandPattern, calendar: Sequence[date], rng: Random) -> list[float]:
    weights = []
    for index, day in enumerate(calendar):
        shape = _seasonal(day, rng) if pattern == "seasonal" else 1.0
        if pattern in {"increasing", "decreasing"}:
            shape *= _trend(index, len(calendar), 0.6 if pattern == "increasing" else -0.4)
        variation = rng.uniform(0.92, 1.08)
        if rng.random() < 0.024:
            # Occasional small departures, not systematic baseline inflation.
            variation *= rng.choice((0.78, 1.25))
        weekend = 0.92 if day.weekday() >= 5 else 1
        weights.append(shape * variation * weekend)
    return weights


def _intermittent_weights(calendar: Sequence[date], rng: Random) -> list[float]:
    weights = []
    last_order = -4
    for index, day in enumerate(calendar):
        chance = 0.24 if day.weekday() >= 5 else 0.38
        if index == 0 or (index - last_order >= 3 and rng.random() < chance):
            weights.append(rng.uniform(0.62, 1.42))
            last_order = index
        else:
            weights.append(0.0)
    return weights


def _allocate(weights: Sequence[float], target: float) -> list[int]:
    """Round cumulative share, retaining the requested period total and zero days."""
    scaled = target / sum(weights)
    allocated, quantities, previous = 0.0, [], 0
    for weight in weights:
        allocated += weight * scaled
        total = round(allocated)
        quantities.append(total - previous)
        previous = total
    return quantities


def daily_quantities(
    pattern: DemandPattern, rate: float, calendar: Sequence[date], rng: Random
) -> list[int]:
    """Produce integral demand with the target average across all calendar days."""
    weights = (
        _intermittent_weights(calendar, rng)
        if pattern == "intermittent"
        else _regular_weights(pattern, calendar, rng)
    )
    return _allocate(weights, rate * len(calendar))
