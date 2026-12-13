from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from app.core.clock import business_date
from app.engine.supervisor import reserved_quantity
from app.models.catalog import Location, Sku
from app.models.orders import OrderStatus, Shipment
from app.models.supply import InventoryBalance, InventoryTransaction, Receipt, ReceiptStatus
from app.schemas.outbound import OutboundOrder, OutboundReadiness
from app.services.supervisor_state import (
    ACTIVE,
    EXPECTED,
    IssueRow,
    OrderScope,
    WarehouseMetrics,
    unit_for,
)


@dataclass
class ReadinessMetrics:
    states: dict[int, OutboundReadiness | None]
    ready_by_line: Counter[int]
    reserved_by_pair: Counter[tuple[int, int]]
    matched_ready_orders: set[int]


@dataclass
class DemandMetrics:
    active_orders: set[int]
    order_statuses: dict[int, OrderStatus]
    backordered_by_sku: Counter[int]


@dataclass
class InboundMetrics:
    delayed_total: int
    overdue_total: int
    receipt_lookup: dict[tuple[int, int], list[Receipt]]


@dataclass
class HistoryMetrics:
    events: dict[tuple[date, str], Counter[str]]
    shipment_count: int


def collect_readiness(
    all_readiness: list[OutboundOrder], scope: OrderScope, warehouses: dict[int, WarehouseMetrics]
) -> ReadinessMetrics:
    readiness = {item.id: item.readiness for item in all_readiness}
    ready_by_line: Counter[int] = Counter()
    reserved_by_pair: Counter[tuple[int, int]] = Counter()
    ready_orders_by_warehouse: dict[int, set[int]] = defaultdict(set)
    matched_ready_orders: set[int] = set()
    for row in all_readiness:
        for line in row.lines:
            ready_by_line[line.id] = line.ready_qty
            for warehouse in line.warehouses:
                reserved_by_pair[line.sku_id, warehouse.id] += warehouse.ready_qty
                if line.id in scope.selected and scope.filters.location_matches(warehouse.id):
                    ready_orders_by_warehouse[warehouse.id].add(row.id)
                    matched_ready_orders.add(row.id)
    for location_id, order_ids in ready_orders_by_warehouse.items():
        for order_id in order_ids:
            value = readiness.get(order_id)
            if value is not None:
                warehouses[location_id].ready[value] += 1

    return ReadinessMetrics(readiness, ready_by_line, reserved_by_pair, matched_ready_orders)


def collect_inventory(
    balances: list[InventoryBalance],
    warehouses: dict[int, WarehouseMetrics],
    skus: dict[int, Sku],
    scope: OrderScope,
    reserved_by_pair: Counter[tuple[int, int]],
) -> None:
    for balance in balances:
        if not scope.supply_matches(balance.sku_id, balance.location_id):
            continue
        metrics = warehouses[balance.location_id]
        available = max(0, balance.on_hand_qty)
        metrics.stocked_skus += int(available > 0)
        bucket = metrics.inventory[unit_for(skus[balance.sku_id])]
        bucket["on_hand"] += available
        bucket["reserved"] += reserved_quantity(
            available, reserved_by_pair[balance.sku_id, balance.location_id]
        )


def collect_demand(
    scope: OrderScope,
    warehouses: dict[int, WarehouseMetrics],
    unassigned: WarehouseMetrics,
    skus: dict[int, Sku],
) -> DemandMetrics:
    active_orders: set[int] = set()
    order_statuses: dict[int, OrderStatus] = {}
    backordered_by_sku: Counter[int] = Counter()
    for info in scope.selected.values():
        order_statuses[info.order.id] = info.order.status
        if info.order.status not in ACTIVE:
            continue
        active_orders.add(info.order.id)
        unit = unit_for(skus[info.line.sku_id])
        scoped_warehouse = (
            warehouses.get(info.assigned_location) if info.assigned_location else None
        )
        target = scoped_warehouse if scoped_warehouse is not None else unassigned
        target.outstanding[unit] += info.outstanding
        target.backordered[unit] += info.backordered
        backordered_by_sku[info.line.sku_id] += info.backordered

    return DemandMetrics(active_orders, order_statuses, backordered_by_sku)


def collect_inbound(
    receipts: list[Receipt],
    warehouses: dict[int, WarehouseMetrics],
    locations: dict[int, Location],
    skus: dict[int, Sku],
    scope: OrderScope,
    now: datetime,
) -> InboundMetrics:
    filters = scope.filters
    delayed_total = 0
    overdue_total = 0
    receipt_lookup: dict[tuple[int, int], list[Receipt]] = defaultdict(list)
    for receipt in receipts:
        receipt_lookup[(receipt.sku_id, receipt.location_id)].append(receipt)
        if not scope.supply_matches(receipt.sku_id, receipt.location_id):
            continue
        location = locations[receipt.location_id]
        metrics = warehouses[location.id]
        arrival = business_date(receipt.expected_arrival_time, location.timezone)
        if receipt.status == ReceiptStatus.CANCELED:
            if filters.matches_date(business_date(receipt.canceled_at or receipt.updated_at)):
                metrics.canceled_receipts += 1
        elif receipt.status in EXPECTED and filters.matches_date(arrival):
            metrics.inbound[unit_for(skus[receipt.sku_id])] += receipt.remaining_qty
            original = business_date(receipt.original_expected_arrival_time, location.timezone)
            overdue = arrival < business_date(now, location.timezone)
            if arrival > original or overdue:
                metrics.delayed_receipts += 1
            delayed_total += int(arrival > original)
            overdue_total += int(overdue)

    return InboundMetrics(delayed_total, overdue_total, receipt_lookup)


def collect_exceptions(
    open_issues: list[IssueRow],
    warehouses: dict[int, WarehouseMetrics],
    unassigned: WarehouseMetrics,
) -> None:
    for exc, info, _ in open_issues:
        location_metrics = (
            warehouses.get(info.assigned_location) if info.assigned_location is not None else None
        )
        metrics = location_metrics if location_metrics is not None else unassigned
        metrics.severity[exc.severity] += 1
        metrics.highest_risk = max(metrics.highest_risk or 0, exc.risk_score)


def collect_history(
    shipments: list[Shipment],
    transactions: list[InventoryTransaction],
    scope: OrderScope,
    skus: dict[int, Sku],
    today: date,
) -> HistoryMetrics:
    filters = scope.filters
    history: dict[tuple[date, str], Counter[str]] = defaultdict(Counter)
    history_start = filters.date_from or today - timedelta(days=29)
    shipment_count = 0
    for shipment in shipments:
        info = scope.shipment_lines.get(shipment.order_line_id)
        if info is None or not filters.location_matches(shipment.location_id):
            continue
        day = business_date(shipment.shipped_at)
        if filters.matches_date(day):
            shipment_count += 1
            if day >= history_start:
                history[(day, unit_for(skus[info.line.sku_id]))]["shipped_qty"] += shipment.qty
    for tx in transactions:
        if not scope.supply_matches(tx.sku_id, tx.location_id):
            continue
        day = business_date(tx.created_at)
        if day >= history_start and filters.matches_date(day):
            quantity = tx.delta_qty
            measure = "inventory_in" if quantity >= 0 else "inventory_out"
            history[(day, unit_for(skus[tx.sku_id]))][measure] += abs(quantity)

    return HistoryMetrics(history, shipment_count)


def dispatch_distribution(
    demand: DemandMetrics,
    readiness: ReadinessMetrics,
) -> Counter[OutboundReadiness]:
    distribution: Counter[OutboundReadiness] = Counter()
    for order_id in demand.active_orders:
        state = readiness.states.get(order_id)
        if state is not None:
            # Order completion classification is global, but stock outside the filter
            # is not ready to dispatch *in* the requested scope.
            state = (
                state
                if order_id in readiness.matched_ready_orders
                else OutboundReadiness.WAITING_FOR_STOCK
            )
            distribution[state] += 1

    return distribution
