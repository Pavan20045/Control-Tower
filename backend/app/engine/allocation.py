from datetime import date, datetime

from app.engine.reasons import build_promise_reason
from app.engine.types import (
    Allocation,
    LinePlan,
    LocationInput,
    OnHandInput,
    OrderLineInput,
    ReceiptInput,
    SourceType,
    SupplyBucket,
)

_PRIORITY_RANK: dict[str, int] = {"HIGH": 0, "MED": 1, "LOW": 2}
_ACTIVE_RECEIPT_STATUSES = frozenset({"PLANNED", "IN_TRANSIT"})


def build_sku_buckets(
    today: date,
    sku_id: int,
    on_hand: list[OnHandInput],
    receipts: list[ReceiptInput],
    locations: list[LocationInput] | None = None,
) -> dict[int, list[SupplyBucket]]:
    """Build sorted supply buckets per location_id for a single SKU."""
    dates = {loc.location_id: loc.local_today for loc in locations or []}
    buckets: dict[int, list[SupplyBucket]] = {}
    for item in on_hand:
        if item.sku_id == sku_id and item.qty > 0:
            buckets.setdefault(item.location_id, []).append(
                SupplyBucket(
                    location_id=item.location_id,
                    source_type=SourceType.ON_HAND,
                    receipt_id=None,
                    receipt_code=None,
                    available_date=dates.get(item.location_id) or today,
                    remaining_qty=item.qty,
                )
            )
    for rec in receipts:
        if rec.sku_id == sku_id and rec.status in _ACTIVE_RECEIPT_STATUSES and rec.qty > 0:
            buckets.setdefault(rec.location_id, []).append(
                SupplyBucket(
                    location_id=rec.location_id,
                    source_type=SourceType.RECEIPT,
                    receipt_id=rec.receipt_id,
                    receipt_code=rec.receipt_code,
                    available_date=max(rec.eta_date, dates.get(rec.location_id) or today),
                    remaining_qty=rec.qty,
                )
            )
    for loc_buckets in buckets.values():
        loc_buckets.sort(
            key=lambda b: (
                b.available_date,
                0 if b.source_type == SourceType.ON_HAND else 1,
                b.receipt_code or "",
            )
        )
    return buckets


def active_demand_sort_key(
    priority: str, confirmed_at: datetime | None, order_number: str, line_id: int
) -> tuple[int, int, datetime, str, int]:
    """Order active demand consistently for allocation and physical readiness."""
    return (
        _PRIORITY_RANK.get(priority, 99),
        1 if confirmed_at is None else 0,
        confirmed_at or datetime.max,
        order_number,
        line_id,
    )


def _demand_sort_key(line: OrderLineInput) -> tuple[int, int, int, datetime, str, int]:
    return (
        1 if line.is_draft else 0,
        *active_demand_sort_key(line.priority, line.confirmed_at, line.order_number, line.line_id),
    )


def _simulate_location(need: int, loc_buckets: list[SupplyBucket]) -> tuple[int, date | None]:
    """Simulate consuming buckets at one location without mutating them."""
    taken = 0
    last_date: date | None = None
    for b in loc_buckets:
        if b.remaining_qty <= 0:
            continue
        take = min(need - taken, b.remaining_qty)
        taken += take
        last_date = b.available_date
        if taken == need:
            return taken, last_date
    return taken, last_date


def _choose_location(
    need: int,
    preferred_location_id: int | None,
    locations_by_code: list[LocationInput],
    buckets: dict[int, list[SupplyBucket]],
) -> int | None:
    """Select the single fulfillment location for a line."""
    if preferred_location_id is not None:
        return preferred_location_id

    complete: list[tuple[date, str, int]] = []
    partial: list[tuple[int, date, str, int]] = []
    for loc in locations_by_code:
        allocatable, last_date = _simulate_location(need, buckets.get(loc.location_id, []))
        if allocatable == need and last_date is not None:
            complete.append((last_date, loc.code, loc.location_id))
        elif allocatable > 0 and last_date is not None:
            partial.append((-allocatable, last_date, loc.code, loc.location_id))

    if complete:
        complete.sort()
        return complete[0][2]
    if partial:
        partial.sort()
        return partial[0][3]
    if not locations_by_code:
        return None
    return locations_by_code[0].location_id


def _consume_buckets(
    line_id: int,
    location_id: int,
    need: int,
    loc_buckets: list[SupplyBucket],
) -> tuple[list[Allocation], int, date | None, tuple[str, date] | None]:
    """Consume buckets at the chosen location and emit Allocation records."""
    allocations: list[Allocation] = []
    taken = 0
    last_date: date | None = None
    latest_receipt: tuple[str, date] | None = None

    for b in loc_buckets:
        if b.remaining_qty <= 0 or taken >= need:
            continue
        take = min(need - taken, b.remaining_qty)
        b.remaining_qty -= take
        taken += take
        last_date = b.available_date
        if b.source_type == SourceType.RECEIPT and b.receipt_code is not None:
            latest_receipt = (b.receipt_code, b.available_date)
        allocations.append(
            Allocation(
                line_id=line_id,
                location_id=location_id,
                source_type=b.source_type,
                receipt_id=b.receipt_id,
                qty=take,
                available_date=b.available_date,
            )
        )
    return allocations, taken, last_date, latest_receipt


def allocate_sku(
    today: date,
    sku_id: int,
    locations: list[LocationInput],
    on_hand: list[OnHandInput],
    receipts: list[ReceiptInput],
    lines: list[OrderLineInput],
) -> tuple[list[LinePlan], list[Allocation]]:
    """Deterministically allocate supply to order lines for a single SKU."""
    locations_by_code = sorted(locations, key=lambda loc: loc.code)
    loc_code_map = {loc.location_id: loc.code for loc in locations_by_code}
    buckets = build_sku_buckets(today, sku_id, on_hand, receipts, locations)
    sku_lines = sorted((ln for ln in lines if ln.sku_id == sku_id), key=_demand_sort_key)

    plans: list[LinePlan] = []
    all_allocations: list[Allocation] = []

    for line in sku_lines:
        need = line.open_qty
        if need == 0:
            plans.append(
                LinePlan(
                    line_id=line.line_id,
                    planned_location_id=None,
                    allocated_qty=0,
                    backordered_qty=0,
                    promised_ship_date=today,
                    promise_reason=build_promise_reason(0, 0, 0, None, None),
                )
            )
            continue

        chosen_loc = _choose_location(need, line.preferred_location_id, locations_by_code, buckets)
        if chosen_loc is None:
            plans.append(
                LinePlan(
                    line_id=line.line_id,
                    planned_location_id=None,
                    allocated_qty=0,
                    backordered_qty=need,
                    promised_ship_date=None,
                    promise_reason=build_promise_reason(need, 0, need, None, None),
                )
            )
            continue
        allocs, allocated_qty, last_date, latest_receipt = _consume_buckets(
            line.line_id, chosen_loc, need, buckets.get(chosen_loc, [])
        )
        all_allocations.extend(allocs)
        backordered_qty = need - allocated_qty
        promised_date = last_date if backordered_qty == 0 else None
        plans.append(
            LinePlan(
                line_id=line.line_id,
                planned_location_id=chosen_loc,
                allocated_qty=allocated_qty,
                backordered_qty=backordered_qty,
                promised_ship_date=promised_date,
                promise_reason=build_promise_reason(
                    need,
                    allocated_qty,
                    backordered_qty,
                    loc_code_map.get(chosen_loc),
                    latest_receipt,
                ),
            )
        )

    plans.sort(key=lambda p: p.line_id)
    all_allocations.sort(
        key=lambda a: (a.line_id, a.available_date, a.source_type.value, a.receipt_id or 0)
    )
    return plans, all_allocations
