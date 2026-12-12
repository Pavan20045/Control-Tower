from datetime import date

from app.engine.allocation import allocate_sku, build_sku_buckets
from app.engine.types import (
    LocationInput,
    OnHandInput,
    OrderLineInput,
    ReceiptInput,
)


def compute_atp_buckets(
    today: date,
    sku_id: int,
    location_id: int,
    locations: list[LocationInput],
    on_hand: list[OnHandInput],
    receipts: list[ReceiptInput],
    lines: list[OrderLineInput],
) -> list[tuple[date, int]]:
    """Return [(date, cumulative_atp)] for (sku_id, location_id) using confirmed-only demand."""
    confirmed_lines = [ln for ln in lines if not ln.is_draft]
    _, allocations = allocate_sku(today, sku_id, locations, on_hand, receipts, confirmed_lines)

    buckets = build_sku_buckets(today, sku_id, on_hand, receipts, locations)
    loc_buckets = buckets.get(location_id, [])
    if not loc_buckets:
        return []

    consumed_by_key: dict[tuple[str, int | None], int] = {}
    for alloc in allocations:
        if alloc.location_id == location_id:
            key = (alloc.source_type.value, alloc.receipt_id)
            consumed_by_key[key] = consumed_by_key.get(key, 0) + alloc.qty

    remaining_by_date: dict[date, int] = {}
    for b in loc_buckets:
        key = (b.source_type.value, b.receipt_id)
        rem = b.remaining_qty - consumed_by_key.get(key, 0)
        remaining_by_date[b.available_date] = remaining_by_date.get(b.available_date, 0) + rem

    result: list[tuple[date, int]] = []
    cumulative = 0
    for d in sorted(remaining_by_date):
        cumulative += remaining_by_date[d]
        result.append((d, cumulative))
    return result
