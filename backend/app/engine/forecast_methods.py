from collections.abc import Sequence
from statistics import fmean

AVERAGE_WINDOW = 14
LEVEL_ALPHA = 0.35
TREND_BETA = 0.2
TREND_DAMPING = 0.9
INTERMITTENT_ALPHA = 0.2


def moving_average(history: Sequence[int], horizon: int) -> list[float]:
    """Forecast the mean of up to fourteen recent calendar days."""
    return [fmean(history[-AVERAGE_WINDOW:])] * horizon


def exponential_smoothing(history: Sequence[int], horizon: int) -> list[float]:
    """Forecast with damped Holt level and trend, constrained to nonnegative demand."""
    level, trend = float(history[0]), 0.0
    for demand in history[1:]:
        previous_level = level
        continuation = TREND_DAMPING * trend
        level = LEVEL_ALPHA * demand + (1 - LEVEL_ALPHA) * (level + continuation)
        trend = TREND_BETA * (level - previous_level) + (1 - TREND_BETA) * continuation
    damped_steps = 0.0
    result = []
    for step in range(1, horizon + 1):
        damped_steps += TREND_DAMPING**step
        result.append(max(0.0, level + trend * damped_steps))
    return result


def intermittent(history: Sequence[int], horizon: int) -> list[float]:
    """Estimate average daily demand using Croston's bias-adjusted SBA method."""
    size, interval, last = 0.0, 0.0, -1
    for index, demand in enumerate(history):
        if demand == 0:
            continue
        gap = index - last
        if last == -1:
            size, interval = float(demand), float(gap)
        else:
            size += INTERMITTENT_ALPHA * (demand - size)
            interval += INTERMITTENT_ALPHA * (gap - interval)
        last = index
    daily = (1 - INTERMITTENT_ALPHA / 2) * size / interval if interval else 0.0
    return [daily] * horizon
