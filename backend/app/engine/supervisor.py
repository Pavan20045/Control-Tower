"""Pure Supervisor dashboard rules over quantities and persisted risk inputs."""

from collections.abc import Set
from datetime import date, datetime


def assigned_warehouse(
    allocated_locations: Set[int],
    line_preference: int | None,
    order_preference: int | None,
) -> int | None:
    """Never turn the allocation planner's zero-supply fallback into an assignment."""
    if len(allocated_locations) == 1:
        return next(iter(allocated_locations))
    if not allocated_locations:
        return line_preference or order_preference
    return None


def issue_sort_key(
    risk_score: int,
    priority_rank: int,
    requested_date: date | None,
    detected_at: datetime,
    stable_id: int,
) -> tuple[int, int, date, datetime, int]:
    return -risk_score, priority_rank, requested_date or date.max, detected_at, stable_id


def outstanding_quantity(requested: int, shipped: int) -> int:
    return max(0, requested - shipped)


def reserved_quantity(on_hand: int, allocated: int) -> int:
    return min(on_hand, allocated)
