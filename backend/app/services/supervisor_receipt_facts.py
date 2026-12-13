"""Separate current inbound quantities from dated receiving and cancellation facts."""

from collections import Counter
from datetime import date, datetime
from typing import Any

from app.core.clock import business_date
from app.models.catalog import Location, Sku
from app.models.supply import Receipt, ReceiptStatus
from app.services.supervisor_state import quantities, unit_for, utc_display

RECEIPT_REPORT_LIMIT = 30


def _receipt_entry(
    receipt: Receipt, warehouse: Location, sku: Sku, qty: int, happened: datetime | None
) -> dict[str, Any]:
    return {
        "receipt_id": receipt.id,
        "receipt_code": receipt.receipt_code,
        "warehouse_id": warehouse.id,
        "warehouse_name": warehouse.name,
        "status": receipt.status,
        "qty": qty,
        "uom": unit_for(sku),
        "expected_at": utc_display(receipt.expected_arrival_time),
        "happened_at": utc_display(happened) if happened is not None else None,
        "link": f"/supply?tab=receipts&receipt_id={receipt.id}",
    }


def receipt_report(
    records: list[tuple[Receipt, Location, Sku]],
    period_receiving: dict[int, tuple[int, datetime]],
    start: date,
    end: date,
) -> tuple[dict[str, Any], dict[tuple[int, int], list[dict[str, Any]]]]:
    """Use posting dates for received quantities and cancellation dates for canceled remainders."""
    received: Counter[str] = Counter()
    canceled: Counter[str] = Counter()
    rows: list[dict[str, Any]] = []
    sources: dict[tuple[int, int], list[dict[str, Any]]] = {}
    canceled_count = 0

    for receipt, warehouse, sku in records:
        unit = unit_for(sku)
        open_qty = (
            receipt.unreceived_qty
            if receipt.status == ReceiptStatus.CANCELED
            else receipt.remaining_qty
        )
        sources.setdefault((warehouse.id, sku.id), []).append(
            _receipt_entry(receipt, warehouse, sku, open_qty, receipt.canceled_at)
        )
        posting = period_receiving.get(receipt.id)
        if posting is not None:
            qty, happened = posting
            received[unit] += qty
            entry = _receipt_entry(receipt, warehouse, sku, qty, happened)
            entry["status"] = (
                "RECEIVED" if receipt.status == ReceiptStatus.RECEIVED else "PARTIAL_RECEIVE"
            )
            rows.append(entry)
        if receipt.canceled_at is not None and start <= business_date(receipt.canceled_at) <= end:
            canceled[unit] += receipt.unreceived_qty
            canceled_count += 1
            rows.append(
                _receipt_entry(receipt, warehouse, sku, receipt.unreceived_qty, receipt.canceled_at)
            )

    return {
        "received_count": len(period_receiving),
        "canceled_count": canceled_count,
        "received_by_uom": quantities(received),
        "canceled_by_uom": quantities(canceled),
        "receipts": sorted(
            rows, key=lambda row: (row["happened_at"], row["receipt_id"]), reverse=True
        )[:RECEIPT_REPORT_LIMIT],
    }, sources
