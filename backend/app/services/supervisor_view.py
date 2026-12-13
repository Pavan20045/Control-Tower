from collections import Counter
from datetime import datetime
from typing import Any

from app.core.clock import business_date
from app.models.catalog import Location, Sku
from app.models.exceptions import ExceptionType, OrderException, Severity
from app.models.orders import OrderStatus
from app.models.supply import Receipt
from app.schemas.outbound import OutboundReadiness
from app.services.ai_summary_context import deterministic_recommendations
from app.services.audit_enricher import _order_link
from app.services.exceptions import _is_delayed
from app.services.supervisor_metrics import (
    DemandMetrics,
    HistoryMetrics,
    InboundMetrics,
    ReadinessMetrics,
    dispatch_distribution,
)
from app.services.supervisor_state import (
    EXPECTED,
    DashboardFilters,
    IssueRow,
    OrderSlice,
    WarehouseMetrics,
    quantities,
    severity_counts,
    unit_for,
    utc_display,
)


def _recommendation(
    exc: OrderException,
    info: OrderSlice,
    sku: Sku,
    ready_qty: int,
    receipts: list[Receipt],
) -> str:
    candidates = deterministic_recommendations(
        {
            "order": {"order_number": info.order.order_number},
            "lines": [{"on_hand_allocated_qty": ready_qty}],
            "open_exceptions": [{"type": exc.exception_type.value}],
            "relevant_receipts": [
                {
                    "status": receipt.status.value,
                    "quantity": receipt.remaining_qty,
                    "sku_code": sku.sku_code,
                    "receipt_code": receipt.receipt_code,
                    "current_arrival_date": business_date(
                        receipt.expected_arrival_time
                    ).isoformat(),
                }
                for receipt in receipts
                if receipt.status in EXPECTED
            ],
        }
    )
    if candidates:
        return candidates[0].title
    return "Review the order and coordinate the next step with a Planner."


def _warehouse_payload(location: Location, metrics: WarehouseMetrics) -> dict[str, Any]:
    return {
        "id": location.id,
        "code": location.code,
        "name": location.name,
        "stocked_skus": metrics.stocked_skus,
        "inventory_by_uom": [
            {
                "uom": unit,
                "on_hand": bucket["on_hand"],
                "reserved": bucket["reserved"],
                "unallocated": bucket["on_hand"] - bucket["reserved"],
            }
            for unit, bucket in sorted(metrics.inventory.items())
        ],
        "inbound_by_uom": quantities(metrics.inbound),
        "outstanding_by_uom": quantities(metrics.outstanding),
        "backordered_by_uom": quantities(metrics.backordered),
        "ready_full": metrics.ready[OutboundReadiness.READY_FULL],
        "ready_partial": metrics.ready[OutboundReadiness.READY_PARTIAL],
        "delayed_receipts": metrics.delayed_receipts,
        "canceled_receipts": metrics.canceled_receipts,
        "exceptions_by_severity": severity_counts(metrics.severity),
        "highest_risk": metrics.highest_risk,
    }


def issue_item(
    item: IssueRow,
    locations: dict[int, Location],
    ready_by_line: Counter[int],
    receipt_lookup: dict[tuple[int, int], list[Receipt]],
    issue_messages: dict[int, str],
    now: datetime,
) -> dict[str, Any]:
    exc, info, sku = item
    issue_location = locations.get(info.assigned_location) if info.assigned_location else None
    ready_qty = ready_by_line[info.line.id]
    location_receipts = receipt_lookup[(sku.id, issue_location.id)] if issue_location else []
    affected_qty = info.outstanding
    if exc.exception_type == ExceptionType.BACKORDER:
        affected_qty = info.backordered
    elif exc.exception_type == ExceptionType.HIGH_PRIORITY_SHORTAGE:
        affected_qty = max(0, info.outstanding - ready_qty)

    return {
        "id": exc.id,
        "order_id": info.order.id,
        "order_number": info.order.order_number,
        "customer_name": info.order.customer_name,
        "sku_id": sku.id,
        "sku_code": sku.sku_code,
        "product_name": sku.name,
        "location_id": issue_location.id if issue_location else None,
        "warehouse_name": issue_location.name if issue_location else None,
        "warehouse_code": issue_location.code if issue_location else None,
        "severity": exc.severity,
        "risk_score": exc.risk_score,
        "type": exc.exception_type,
        "quantity": affected_qty,
        "uom": unit_for(sku),
        "requested_ship_date": info.order.requested_ship_date,
        "promised_ship_date": info.line.manual_promised_date
        or (info.plan.promised_ship_date if info.plan else None),
        "first_detected_at": utc_display(exc.first_detected_at),
        "message": issue_messages[exc.id],
        "recommendation": _recommendation(
            exc,
            info,
            sku,
            ready_qty,
            [receipt for receipt in location_receipts if _is_delayed(receipt, locations, now)],
        ),
        "order_link": _order_link(info.order.order_number),
        "exception_link": f"/exceptions?exception_id={exc.id}",
    }


def dashboard_payload(
    filters: DashboardFilters,
    now: datetime,
    locations: dict[int, Location],
    skus: dict[int, Sku],
    warehouses: dict[int, WarehouseMetrics],
    unassigned: WarehouseMetrics,
    open_issues: list[IssueRow],
    issue_items: list[dict[str, Any]],
    demand: DemandMetrics,
    readiness: ReadinessMetrics,
    inbound: InboundMetrics,
    history: HistoryMetrics,
) -> dict[str, Any]:
    warehouse_rows = [_warehouse_payload(locations[key], row) for key, row in warehouses.items()]
    orders = Counter(demand.order_statuses.values())
    return {
        "generated_at": utc_display(now),
        "filters": _catalog_payload(locations, skus),
        "kpis": _kpis(
            warehouse_rows, open_issues, demand, readiness, orders, inbound, history, skus
        ),
        "warehouse_rows": warehouse_rows,
        "unassigned": {
            "outstanding_by_uom": quantities(unassigned.outstanding),
            "backordered_by_uom": quantities(unassigned.backordered),
            "exceptions_by_severity": severity_counts(unassigned.severity),
        },
        "issues": {
            "items": issue_items,
            "total": len(open_issues),
            "page": filters.issue_page,
            "page_size": filters.issue_page_size,
        },
        "charts": _charts(warehouse_rows, skus, demand, readiness, orders, history),
    }


def _catalog_payload(locations: dict[int, Location], skus: dict[int, Sku]) -> dict[str, Any]:
    return {
        "locations": [
            {"id": loc.id, "code": loc.code, "name": loc.name} for loc in locations.values()
        ],
        "skus": [
            {"id": sku.id, "sku_code": sku.sku_code, "name": sku.name, "uom": unit_for(sku)}
            for sku in skus.values()
        ],
    }


def _kpis(
    warehouse_rows: list[dict[str, Any]],
    open_issues: list[IssueRow],
    demand: DemandMetrics,
    readiness: ReadinessMetrics,
    orders: Counter[OrderStatus],
    inbound: InboundMetrics,
    history: HistoryMetrics,
    skus: dict[int, Sku],
) -> dict[str, Any]:
    backorder_totals: Counter[str] = Counter()
    for sku_id, quantity in demand.backordered_by_sku.items():
        backorder_totals[unit_for(skus[sku_id])] += quantity
    return {
        "total_warehouses": len(warehouse_rows),
        "active_orders": len(demand.active_orders),
        "critical_exceptions": sum(exc.severity == Severity.CRITICAL for exc, _, _ in open_issues),
        "high_exceptions": sum(exc.severity == Severity.HIGH for exc, _, _ in open_issues),
        "affected_orders": len({info.order.id for _, info, _ in open_issues}),
        "backordered_by_uom": quantities(backorder_totals),
        "delayed_receipts": inbound.delayed_total,
        "overdue_receipts": inbound.overdue_total,
        "ready_orders": len(readiness.matched_ready_orders),
        "partially_shipped_orders": orders[OrderStatus.PARTIALLY_SHIPPED],
        "completed_shipments": history.shipment_count,
    }


def _charts(
    warehouse_rows: list[dict[str, Any]],
    skus: dict[int, Sku],
    demand: DemandMetrics,
    readiness: ReadinessMetrics,
    orders: Counter[OrderStatus],
    history: HistoryMetrics,
) -> dict[str, Any]:
    distribution = dispatch_distribution(demand, readiness)
    return {
        "exception_severity": _warehouse_charts(warehouse_rows, "exceptions_by_severity"),
        "inventory": _warehouse_inventory(warehouse_rows),
        "backordered_skus": _backorders(demand.backordered_by_sku, skus),
        "fulfillment_status": [
            {"status": state, "count": orders[state]} for state in OrderStatus if orders[state]
        ],
        "dispatch_readiness": [
            {"status": state, "count": distribution[state]} for state in OutboundReadiness
        ],
        "history": _events(history),
    }


def _warehouse_charts(rows: list[dict[str, Any]], section: str) -> list[dict[str, Any]]:
    return [
        {"id": row["id"], "name": row["name"], "code": row["code"], **row[section]} for row in rows
    ]


def _warehouse_inventory(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"id": row["id"], "name": row["name"], "code": row["code"], **bucket}
        for row in rows
        for bucket in row["inventory_by_uom"]
    ]


def _backorders(backordered_by_sku: Counter[int], skus: dict[int, Sku]) -> list[dict[str, Any]]:
    return [
        {
            "sku_id": sku_id,
            "sku_code": skus[sku_id].sku_code,
            "product_name": skus[sku_id].name,
            "uom": unit_for(skus[sku_id]),
            "qty": quantity,
        }
        for sku_id, quantity in sorted(
            backordered_by_sku.items(),
            key=lambda item: (unit_for(skus[item[0]]), -item[1], item[0]),
        )
        if quantity
    ]


def _events(history: HistoryMetrics) -> list[dict[str, Any]]:
    return [
        {
            "date": day,
            "uom": unit,
            "shipped_qty": bucket["shipped_qty"],
            "inventory_in": bucket["inventory_in"],
            "inventory_out": bucket["inventory_out"],
        }
        for (day, unit), bucket in sorted(history.events.items())
    ]
