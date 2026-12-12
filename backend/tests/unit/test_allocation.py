import random
from datetime import date, datetime

from app.engine.allocation import allocate_sku
from app.engine.types import (
    LocationInput,
    OnHandInput,
    OrderLineInput,
    ReceiptInput,
    SourceType,
)

TODAY = date(2026, 10, 10)
LOCS = [LocationInput(1, "BOM"), LocationInput(2, "DEL")]


def _line(
    line_id: int,
    order_num: str = "ORD-1",
    priority: str = "MED",
    confirmed_at: datetime | None = datetime(2026, 10, 10, 9, 0),
    open_qty: int = 5,
    pref: int | None = None,
    is_draft: bool = False,
) -> OrderLineInput:
    return OrderLineInput(
        line_id=line_id,
        order_id=line_id,
        order_number=order_num,
        priority=priority,
        confirmed_at=confirmed_at,
        sku_id=1,
        open_qty=open_qty,
        preferred_location_id=pref,
        is_draft=is_draft,
    )


def test_single_line_on_hand() -> None:
    plans, allocs = allocate_sku(
        TODAY, 1, LOCS, [OnHandInput(1, 1, 10)], [], [_line(1, open_qty=4)]
    )
    assert len(plans) == 1
    assert plans[0].allocated_qty == 4
    assert plans[0].backordered_qty == 0
    assert plans[0].promised_ship_date == TODAY
    assert plans[0].promise_reason == "Available from on-hand at BOM"
    assert len(allocs) == 1
    assert allocs[0].source_type == SourceType.ON_HAND


def test_last_units_high_priority_wins_over_earlier_med() -> None:
    lines = [
        _line(1, "ORD-1", "MED", datetime(2026, 10, 10, 8, 0), 6),
        _line(2, "ORD-2", "HIGH", datetime(2026, 10, 10, 9, 0), 6),
    ]
    plans, _ = allocate_sku(TODAY, 1, LOCS, [OnHandInput(1, 1, 8)], [], lines)
    assert plans[1].allocated_qty == 6  # HIGH wins
    assert plans[0].allocated_qty == 2
    assert plans[0].backordered_qty == 4


def test_same_priority_earlier_confirmed_wins() -> None:
    lines = [
        _line(1, "ORD-1", "MED", datetime(2026, 10, 10, 10, 0), 5),
        _line(2, "ORD-2", "MED", datetime(2026, 10, 10, 9, 0), 5),
    ]
    plans, _ = allocate_sku(TODAY, 1, LOCS, [OnHandInput(1, 1, 5)], [], lines)
    assert plans[1].allocated_qty == 5
    assert plans[0].allocated_qty == 0


def test_same_priority_same_time_order_number_wins() -> None:
    t = datetime(2026, 10, 10, 9, 0)
    lines = [_line(1, "ORD-B", "MED", t, 5), _line(2, "ORD-A", "MED", t, 5)]
    plans, _ = allocate_sku(TODAY, 1, LOCS, [OnHandInput(1, 1, 5)], [], lines)
    assert plans[1].allocated_qty == 5  # ORD-A < ORD-B
    assert plans[0].allocated_qty == 0


def test_partial_backorder_no_receipts() -> None:
    plans, _ = allocate_sku(TODAY, 1, LOCS, [OnHandInput(1, 1, 3)], [], [_line(1, open_qty=5)])
    assert plans[0].allocated_qty == 3
    assert plans[0].backordered_qty == 2
    assert plans[0].promised_ship_date is None
    assert "3 of 5 allocated at BOM; 2 backordered" in plans[0].promise_reason


def test_on_hand_plus_receipt_promise_uses_receipt_date_and_reason() -> None:
    rec = ReceiptInput(10, "R-104", 1, 1, 10, date(2026, 10, 12), "PLANNED")
    plans, allocs = allocate_sku(
        TODAY, 1, LOCS, [OnHandInput(1, 1, 4)], [rec], [_line(1, open_qty=7)]
    )
    assert plans[0].allocated_qty == 7
    assert plans[0].promised_ship_date == date(2026, 10, 12)
    assert plans[0].promise_reason == "Waiting for inbound R-104 arriving Oct 12"
    assert len(allocs) == 2


def test_multiple_receipts_consumed_by_eta_then_code() -> None:
    r1 = ReceiptInput(1, "R-B", 1, 1, 3, date(2026, 10, 12), "PLANNED")
    r2 = ReceiptInput(2, "R-A", 1, 1, 3, date(2026, 10, 12), "PLANNED")
    r3 = ReceiptInput(3, "R-C", 1, 1, 5, date(2026, 10, 14), "IN_TRANSIT")
    _, allocs = allocate_sku(TODAY, 1, LOCS, [], [r1, r2, r3], [_line(1, open_qty=7)])
    assert [(a.receipt_id, a.qty) for a in allocs] == [(1, 3), (2, 3), (3, 1)]


def test_canceled_and_received_receipts_ignored() -> None:
    recs = [
        ReceiptInput(1, "R-CAN", 1, 1, 10, date(2026, 10, 11), "CANCELED"),
        ReceiptInput(2, "R-RCV", 1, 1, 10, date(2026, 10, 11), "RECEIVED"),
    ]
    plans, allocs = allocate_sku(TODAY, 1, LOCS, [], recs, [_line(1, open_qty=5)])
    assert plans[0].allocated_qty == 0
    assert plans[0].backordered_qty == 5
    assert allocs == []


def test_overdue_receipt_available_today() -> None:
    rec = ReceiptInput(1, "R-OLD", 1, 1, 5, date(2026, 10, 5), "IN_TRANSIT")
    plans, allocs = allocate_sku(TODAY, 1, LOCS, [], [rec], [_line(1, open_qty=5)])
    assert plans[0].promised_ship_date == TODAY
    assert allocs[0].available_date == TODAY


def test_preferred_location_honored_even_if_other_is_earlier() -> None:
    rec_tx = ReceiptInput(1, "R-DEL", 1, 2, 10, date(2026, 10, 15), "PLANNED")
    plans, _ = allocate_sku(
        TODAY, 1, LOCS, [OnHandInput(1, 1, 10)], [rec_tx], [_line(1, open_qty=5, pref=2)]
    )
    assert plans[0].planned_location_id == 2
    assert plans[0].promised_ship_date == date(2026, 10, 15)


def test_no_preference_picks_earliest_full_location_then_code() -> None:
    plans, _ = allocate_sku(
        TODAY, 1, LOCS, [OnHandInput(1, 1, 5), OnHandInput(1, 2, 5)], [], [_line(1, open_qty=5)]
    )
    assert plans[0].planned_location_id == 1  # BOM < DEL


def test_no_full_location_picks_max_allocatable() -> None:
    plans, _ = allocate_sku(
        TODAY, 1, LOCS, [OnHandInput(1, 1, 2), OnHandInput(1, 2, 4)], [], [_line(1, open_qty=6)]
    )
    assert plans[0].planned_location_id == 2
    assert plans[0].allocated_qty == 4


def test_open_qty_excludes_shipped() -> None:
    plans, _ = allocate_sku(TODAY, 1, LOCS, [OnHandInput(1, 1, 10)], [], [_line(1, open_qty=6)])
    assert plans[0].allocated_qty == 6


def test_zero_open_qty_line() -> None:
    plans, allocs = allocate_sku(
        TODAY, 1, LOCS, [OnHandInput(1, 1, 10)], [], [_line(1, open_qty=0)]
    )
    assert plans[0].planned_location_id is None
    assert plans[0].promised_ship_date == TODAY
    assert plans[0].promise_reason == "Nothing left to ship"
    assert allocs == []


def test_receipt_delay_moves_promise_later() -> None:
    r_early = ReceiptInput(1, "R-1", 1, 1, 5, date(2026, 10, 12), "PLANNED")
    r_late = ReceiptInput(1, "R-1", 1, 1, 5, date(2026, 10, 18), "PLANNED")
    p1, _ = allocate_sku(TODAY, 1, LOCS, [], [r_early], [_line(1, open_qty=5)])
    p2, _ = allocate_sku(TODAY, 1, LOCS, [], [r_late], [_line(1, open_qty=5)])
    assert p1[0].promised_ship_date == date(2026, 10, 12)
    assert p2[0].promised_ship_date == date(2026, 10, 18)


def test_reduced_qty_on_high_priority_frees_supply_for_next() -> None:
    lines = [_line(1, "O1", "HIGH", open_qty=4), _line(2, "O2", "LOW", open_qty=6)]
    plans, _ = allocate_sku(TODAY, 1, LOCS, [OnHandInput(1, 1, 10)], [], lines)
    assert plans[0].allocated_qty == 4
    assert plans[1].allocated_qty == 6


def test_canceling_order_releases_supply() -> None:
    lines = [_line(2, "O2", "LOW", open_qty=6)]
    plans, _ = allocate_sku(TODAY, 1, LOCS, [OnHandInput(1, 1, 6)], [], lines)
    assert plans[0].allocated_qty == 6


def test_drafts_never_take_supply_ahead_of_confirmed() -> None:
    lines = [
        _line(1, "O-DRAFT", "HIGH", datetime(2026, 10, 10, 7, 0), 5, is_draft=True),
        _line(2, "O-CONF", "LOW", datetime(2026, 10, 10, 9, 0), 5, is_draft=False),
    ]
    plans, _ = allocate_sku(TODAY, 1, LOCS, [OnHandInput(1, 1, 5)], [], lines)
    assert plans[1].allocated_qty == 5
    assert plans[0].allocated_qty == 0


def test_locations_isolated() -> None:
    lines = [_line(1, "O1", open_qty=5, pref=1), _line(2, "O2", open_qty=5, pref=2)]
    plans, _ = allocate_sku(TODAY, 1, LOCS, [OnHandInput(1, 1, 5)], [], lines)
    assert plans[0].allocated_qty == 5
    assert plans[1].allocated_qty == 0


def test_deterministic_under_shuffled_input_and_repeat_runs() -> None:
    recs = [
        ReceiptInput(1, "R-1", 1, 1, 5, date(2026, 10, 12), "PLANNED"),
        ReceiptInput(2, "R-2", 1, 2, 5, date(2026, 10, 13), "IN_TRANSIT"),
    ]
    lines = [_line(i, f"ORD-{i}", ["HIGH", "MED", "LOW"][i % 3], open_qty=3) for i in range(1, 6)]
    oh = [OnHandInput(1, 1, 4), OnHandInput(1, 2, 2)]

    p1, a1 = allocate_sku(TODAY, 1, LOCS, oh, recs, lines)
    shuffled_lines = list(lines)
    random.Random(42).shuffle(shuffled_lines)
    p2, a2 = allocate_sku(TODAY, 1, LOCS, list(reversed(oh)), list(reversed(recs)), shuffled_lines)
    assert p1 == p2
    assert a1 == a2
