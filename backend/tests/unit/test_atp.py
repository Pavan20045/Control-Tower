from datetime import date, datetime

from app.engine.atp import compute_atp_buckets
from app.engine.types import LocationInput, OnHandInput, OrderLineInput, ReceiptInput

TODAY = date(2026, 10, 10)
LOCS = [LocationInput(1, "BOM")]


def test_atp_buckets_after_allocation() -> None:
    recs = [ReceiptInput(1, "R-1", 1, 1, 10, date(2026, 10, 15), "PLANNED")]
    lines = [OrderLineInput(1, 1, "ORD-1", "HIGH", datetime(2026, 10, 10, 9, 0), 1, 6, 1, False)]
    atp = compute_atp_buckets(TODAY, 1, 1, LOCS, [OnHandInput(1, 1, 10)], recs, lines)
    assert atp == [(TODAY, 4), (date(2026, 10, 15), 14)]


def test_atp_ignores_drafts() -> None:
    lines = [OrderLineInput(1, 1, "ORD-D", "HIGH", None, 1, 8, 1, True)]
    atp = compute_atp_buckets(TODAY, 1, 1, LOCS, [OnHandInput(1, 1, 10)], [], lines)
    assert atp == [(TODAY, 10)]
