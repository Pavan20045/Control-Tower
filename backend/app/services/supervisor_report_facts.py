from collections import Counter
from datetime import date, datetime, timedelta
from typing import Any

from app.core.clock import business_date
from app.core.errors import UnprocessableError
from app.models.catalog import Location, Sku
from app.models.exceptions import ExceptionType
from app.models.supply import Receipt, ReceiptStatus
from app.schemas.supervisor_report import SupervisorReportRequest
from app.services.supervisor_state import quantities, unit_for, utc_display

_ISSUE_LIMIT = 25
_RECEIPT_LIMIT = 30
_CAUSES = {
    ExceptionType.BACKORDER: (
        "The current line plan records a quantity without assigned supply.",
        "Without more eligible supply, the uncovered quantity remains outstanding.",
    ),
    ExceptionType.HIGH_PRIORITY_SHORTAGE: (
        "A high-priority line has insufficient dispatch-ready inventory.",
        "If competing demands or stock change, check the new plan before promising dispatch.",
    ),
    ExceptionType.LATE_PROMISE: (
        "The planned promise misses the requested ship date.",
        "Communicate the timing risk; an unverified ETA change can create another late promise.",
    ),
    ExceptionType.DELAYED_RECEIPT: (
        "The exception records an inbound timing risk; "
        "the underlying reason for the delay is not recorded here.",
        "Check the receipt with the supplier before relying on it for fulfillment.",
    ),
    ExceptionType.CANCELED_RECEIPT: (
        "The exception records loss of inbound supply from a canceled receipt.",
        "Canceled receipts cannot satisfy demand; a Planner should assess replacement supply.",
    ),
}
_EMPHASIS = {
    "risk": "Focus first on the unresolved issues ranked by stored operational risk.",
    "dispatch": "Check dispatch readiness before relying on any future inbound stock.",
    "inbound": "Review inbound milestones before relying on expected supply.",
    "balanced": "Review the current operating position separately from the period activity.",
}


def report_window(body: SupervisorReportRequest, today: date) -> tuple[date, date]:
    if body.period == "custom":
        if body.date_from is None or body.date_to is None:
            raise UnprocessableError("Custom periods require both dates")
        if body.date_from > body.date_to:
            raise UnprocessableError("The start date must be on or before the end date")
        if (body.date_to - body.date_from).days >= 366:
            raise UnprocessableError("Choose a date range of at most 366 days")
        return body.date_from, body.date_to
    if body.date_from is not None or body.date_to is not None:
        raise UnprocessableError("Dates may be supplied only for a custom period")
    start = today
    if body.period == "weekly":
        start -= timedelta(days=today.weekday())
    elif body.period == "monthly":
        start = today.replace(day=1)
    return start, today


def _receipt_entry(
    receipt: Receipt, warehouse: Location, sku: Sku, happened: datetime | None
) -> dict[str, Any]:
    current_eta = receipt.expected_arrival_time
    return {
        "receipt_id": receipt.id,
        "receipt_code": receipt.receipt_code,
        "warehouse_id": warehouse.id,
        "warehouse_name": warehouse.name,
        "status": receipt.status,
        "qty": receipt.quantity,
        "uom": unit_for(sku),
        "expected_at": utc_display(current_eta),
        "happened_at": utc_display(happened) if happened else None,
        "link": f"/supply?tab=receipts&receipt_id={receipt.id}",
    }


def receipt_report(
    records: list[tuple[Receipt, Location, Sku]], start: date, end: date
) -> tuple[dict[str, Any], dict[tuple[int, int], list[dict[str, Any]]]]:
    received: Counter[str] = Counter()
    canceled: Counter[str] = Counter()
    rows: list[dict[str, Any]] = []
    sources: dict[tuple[int, int], list[dict[str, Any]]] = {}
    counts: Counter[ReceiptStatus] = Counter()

    for receipt, warehouse, sku in records:
        happened = receipt.received_at or receipt.canceled_at
        entry = _receipt_entry(receipt, warehouse, sku, happened)
        sources.setdefault((warehouse.id, sku.id), []).append(entry)
        if happened is None or not start <= business_date(happened) <= end:
            continue
        if receipt.status == ReceiptStatus.RECEIVED:
            received[unit_for(sku)] += receipt.quantity
        elif receipt.status == ReceiptStatus.CANCELED:
            canceled[unit_for(sku)] += receipt.quantity
        else:
            continue
        counts[receipt.status] += 1
        rows.append(entry)
    return {
        "received_count": counts[ReceiptStatus.RECEIVED],
        "canceled_count": counts[ReceiptStatus.CANCELED],
        "received_by_uom": quantities(received),
        "canceled_by_uom": quantities(canceled),
        "receipts": sorted(
            rows, key=lambda row: (row["happened_at"], row["receipt_id"]), reverse=True
        )[:_RECEIPT_LIMIT],
    }, sources


def _evidence_for_issue(
    issue: dict[str, Any],
    receipts: dict[tuple[int, int], list[dict[str, Any]]],
) -> tuple[dict[str, Any], str]:
    issue_id = issue["id"]
    summary, consequence = _CAUSES[ExceptionType(issue["type"])]
    links = [
        {"label": issue["order_number"], "path": issue["order_link"]},
        {"label": "Open exception", "path": issue["exception_link"]},
    ]
    refs = [issue["order_number"], issue["sku_code"]]
    if issue["location_id"] is not None:
        links.append(
            {"label": issue["warehouse_name"], "path": f"/locations/{issue['location_id']}"}
        )
        # Related SKU/warehouse records are evidence to investigate, not proof
        # that a particular receipt caused the exception.
        if issue["type"] in (ExceptionType.DELAYED_RECEIPT, ExceptionType.CANCELED_RECEIPT):
            status = (
                {ReceiptStatus.CANCELED}
                if issue["type"] == ExceptionType.CANCELED_RECEIPT
                else {ReceiptStatus.PLANNED, ReceiptStatus.IN_TRANSIT}
            )
            matching = [
                row
                for row in receipts.get((issue["location_id"], issue["sku_id"]), [])
                if row["status"] in status
            ][:3]
            for row in matching:
                links.append(
                    {"label": f"Related receipt {row['receipt_code']}", "path": row["link"]}
                )
                refs.append(row["receipt_code"])

    return {
        "issue_id": issue_id,
        "explanation": f"{summary} {issue['message']}",
        "evidence_refs": refs,
        "links": links,
    }, consequence


def evidence_and_candidates(
    issues: list[dict[str, Any]],
    receipts: dict[tuple[int, int], list[dict[str, Any]]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    evidence: list[dict[str, Any]] = []
    recommendations: list[dict[str, Any]] = []
    for issue in issues:
        proof, consequence = _evidence_for_issue(issue, receipts)
        evidence.append(proof)
        recommendations.append(
            {
                "title": issue["recommendation"],
                "reason": (
                    f"{issue['order_number']} · {issue['sku_code']} · "
                    f"{issue['severity'].value} risk"
                ),
                "tradeoff": consequence,
                "issue_id": issue["id"],
                "urgency": issue["severity"],
                "risk_score": issue["risk_score"],
            }
        )
    return evidence, recommendations


def executive_summary(kpis: dict[str, Any], inbound: dict[str, Any], emphasis: str) -> str:
    return (
        f"{kpis['active_orders']} active orders across "
        f"{kpis['total_warehouses']} warehouse(s) in scope. "
        f"{kpis['critical_exceptions']} critical and "
        f"{kpis['high_exceptions']} high open exceptions; "
        f"{kpis['ready_orders']} orders have physical stock ready to dispatch. "
        f"The period includes {kpis['completed_shipments']} recorded shipment events and "
        f"{inbound['received_count']} received inbound receipts. {_EMPHASIS[emphasis]}"
    )


def scope_notes() -> list[str]:
    return [
        "Inventory, open exceptions, pending receipts, order status and dispatch readiness "
        "are current snapshots.",
        "The selected IST period filters actual receipt, shipment and inventory movement "
        "events only.",
        "Receipt and shipment events are not counted as new operational actions; "
        "recommendations are advisory only.",
        f"Up to {_ISSUE_LIMIT} open exceptions and {_RECEIPT_LIMIT} receipt events are shown; "
        "totals cover all matching records.",
        "Related receipts share the SKU and warehouse; they do not prove the underlying cause.",
    ]
