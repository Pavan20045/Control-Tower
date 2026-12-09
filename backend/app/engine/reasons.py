from datetime import date


def format_short_date(d: date) -> str:
    """Format date as 'Oct 12' (no leading zero on day)."""
    return f"{d.strftime('%b')} {d.day}"


def build_promise_reason(
    need: int,
    allocated_qty: int,
    backordered_qty: int,
    location_code: str | None,
    latest_receipt: tuple[str, date] | None,
) -> str:
    """Build deterministic human-readable promise reason for a line plan."""
    if need == 0:
        return "Nothing left to ship"
    loc = location_code or "UNKNOWN"
    if allocated_qty == 0:
        return f"Backordered: no supply available at {loc}"
    if backordered_qty > 0:
        return (
            f"{allocated_qty} of {need} allocated at {loc}; "
            f"{backordered_qty} backordered (no supply scheduled)"
        )
    if latest_receipt is not None:
        receipt_code, arrival_date = latest_receipt
        return f"Waiting for inbound {receipt_code} arriving {format_short_date(arrival_date)}"
    return f"Available from on-hand at {loc}"
