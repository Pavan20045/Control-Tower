from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any

from app.core.clock import business_date
from app.engine.supervisor import assigned_warehouse, issue_sort_key, outstanding_quantity
from app.models.catalog import Sku
from app.models.exceptions import OrderException, Severity
from app.models.orders import LinePlan, Order, OrderLine, OrderStatus, Priority
from app.models.supply import ReceiptStatus
from app.schemas.outbound import OutboundReadiness

ACTIVE = frozenset((OrderStatus.CONFIRMED, OrderStatus.FULFILLING, OrderStatus.PARTIALLY_SHIPPED))
EXPECTED = frozenset((ReceiptStatus.PLANNED, ReceiptStatus.IN_TRANSIT))
PRIORITY_RANK = {Priority.HIGH: 0, Priority.MED: 1, Priority.LOW: 2}


@dataclass(frozen=True)
class DashboardFilters:
    location_id: int | None
    sku_id: int | None
    severity: Severity | None
    min_risk: int | None
    priority: Priority | None
    date_from: date | None
    date_to: date | None
    issue_page: int
    issue_page_size: int

    def matches_date(self, day: date) -> bool:
        return (self.date_from is None or day >= self.date_from) and (
            self.date_to is None or day <= self.date_to
        )

    def location_matches(self, key: int | None) -> bool:
        return self.location_id is None or key == self.location_id

    def sku_matches(self, key: int) -> bool:
        return self.sku_id is None or key == self.sku_id

    def order_matches(self, info: "OrderSlice") -> bool:
        return (
            self.sku_matches(info.line.sku_id)
            and self.location_matches(info.assigned_location)
            and (self.priority is None or info.order.priority == self.priority)
        )

    @property
    def restricted_orders(self) -> bool:
        return self.priority is not None or self.severity is not None or self.min_risk is not None


@dataclass
class WarehouseMetrics:
    inventory: dict[str, Counter[str]] = field(default_factory=lambda: defaultdict(Counter))
    inbound: Counter[str] = field(default_factory=Counter)
    outstanding: Counter[str] = field(default_factory=Counter)
    backordered: Counter[str] = field(default_factory=Counter)
    severity: Counter[Severity] = field(default_factory=Counter)
    ready: Counter[OutboundReadiness] = field(default_factory=Counter)
    stocked_skus: int = 0
    delayed_receipts: int = 0
    canceled_receipts: int = 0
    highest_risk: int | None = None


def quantities(bucket: Counter[str]) -> list[dict[str, Any]]:
    return [{"uom": uom, "qty": qty} for uom, qty in sorted(bucket.items()) if qty]


def severity_counts(bucket: Counter[Severity]) -> dict[str, int]:
    return {severity.value: bucket[severity] for severity in Severity}


def unit_for(sku: Sku) -> str:
    unit = (sku.unit_of_measure or "").strip()
    return unit or f"Unspecified ({sku.sku_code})"


def utc_display(instant: datetime) -> datetime:
    return instant.replace(tzinfo=timezone.utc)


@dataclass(frozen=True)
class OrderSlice:
    order: Order
    line: OrderLine
    plan: LinePlan | None
    assigned_location: int | None
    backordered: int

    @property
    def outstanding(self) -> int:
        return outstanding_quantity(self.line.requested_qty, self.line.shipped_qty)


IssueRow = tuple[OrderException, OrderSlice, Sku]


@dataclass(frozen=True)
class OrderScope:
    selected: dict[int, OrderSlice]
    shipment_lines: dict[int, OrderSlice]
    selected_pairs: set[tuple[int, int]]
    filters: DashboardFilters

    def supply_matches(self, sku_id: int, location_id: int) -> bool:
        return (
            self.filters.location_matches(location_id)
            and self.filters.sku_matches(sku_id)
            and (not self.filters.restricted_orders or (sku_id, location_id) in self.selected_pairs)
        )


def assemble_order_slices(
    rows: list[tuple[Order, OrderLine, LinePlan | None]],
    allocation_locations: list[tuple[int, int]],
) -> dict[int, OrderSlice]:
    allocated_at: dict[int, set[int]] = defaultdict(set)
    for line_id, location_id in allocation_locations:
        allocated_at[line_id].add(location_id)
    result = {}
    for order, line, plan in rows:
        assigned = assigned_warehouse(
            allocated_at[line.id], line.preferred_location_id, order.preferred_location_id
        )
        remaining = outstanding_quantity(line.requested_qty, line.shipped_qty)
        result[line.id] = OrderSlice(
            order,
            line,
            plan,
            assigned,
            min(remaining, max(0, plan.backordered_qty)) if plan else 0,
        )
    return result


def _sort_issue(
    issue: tuple[OrderException, OrderSlice, Sku],
) -> tuple[int, int, date, datetime, int]:
    exc, info, _ = issue
    return issue_sort_key(
        exc.risk_score,
        PRIORITY_RANK[info.order.priority],
        info.order.requested_ship_date,
        exc.first_detected_at,
        exc.id,
    )


def matching_issues(
    records: list[OrderException],
    lines: dict[int, OrderSlice],
    skus: dict[int, Sku],
    filters: DashboardFilters,
) -> list[IssueRow]:
    issues: list[IssueRow] = []
    for exc in records:
        info = lines.get(exc.order_line_id)
        if (
            info is not None
            and filters.order_matches(info)
            and filters.matches_date(business_date(exc.first_detected_at))
            and (filters.severity is None or exc.severity == filters.severity)
            and (filters.min_risk is None or exc.risk_score >= filters.min_risk)
        ):
            issues.append((exc, info, skus[exc.sku_id]))
    return sorted(issues, key=_sort_issue)


def scope_orders(
    lines: dict[int, OrderSlice],
    open_issues: list[IssueRow],
    filters: DashboardFilters,
) -> OrderScope:
    issue_line_ids = {info.line.id for _, info, _ in open_issues}
    restrict_issues = filters.severity is not None or filters.min_risk is not None

    selected: dict[int, OrderSlice] = {
        key: info
        for key, info in lines.items()
        if info.line.canceled_at is None
        and filters.order_matches(info)
        and (not restrict_issues or key in issue_line_ids)
        and filters.matches_date(
            info.order.requested_ship_date or business_date(info.order.created_at)
        )
    }
    # Shipment events are scoped independently by the actual recorded dispatch warehouse/date.
    shipment_lines = {
        key: info
        for key, info in lines.items()
        if filters.sku_matches(info.line.sku_id)
        and (filters.priority is None or info.order.priority == filters.priority)
        and (not restrict_issues or key in issue_line_ids)
    }
    selected_pairs = {
        (info.line.sku_id, info.assigned_location)
        for info in selected.values()
        if info.assigned_location is not None
    }

    return OrderScope(selected, shipment_lines, selected_pairs, filters)
