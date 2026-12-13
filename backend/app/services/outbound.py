from collections import defaultdict

from sqlalchemy.orm import Session

from app.engine.allocation import active_demand_sort_key
from app.models.catalog import Location, Sku
from app.models.orders import Allocation, LinePlan, Order, OrderLine, OrderStatus, Priority
from app.repositories.outbound import (
    read_dispatch_locations,
    read_dispatchable_lines,
    read_dispatchable_stock,
    shipment_order_ids,
)
from app.schemas.outbound import (
    OutboundLine,
    OutboundOrder,
    OutboundProgress,
    OutboundQueue,
    OutboundReadiness,
    OutboundSummary,
    OutboundWarehouse,
)


def _line_read(
    order: Order,
    line: OrderLine,
    sku: Sku,
    plan: LinePlan | None,
    allocations: list[Allocation],
    physical: dict[tuple[int, int], int],
    locations: dict[int, Location],
) -> OutboundLine:
    remaining = max(0, line.requested_qty - line.shipped_qty)
    per_warehouse: dict[int, int] = defaultdict(int)
    ready = 0
    if order.status != OrderStatus.SHIPPED:
        for hold in allocations:
            key = line.sku_id, hold.location_id
            quantity = min(hold.qty, max(0, remaining - ready), physical.get(key, 0))
            if quantity:
                ready += quantity
                per_warehouse[hold.location_id] += quantity
                physical[key] -= quantity

    plan_location = plan.planned_location_id if plan else None
    default_id = plan_location or line.preferred_location_id or order.preferred_location_id
    if default_id is None and per_warehouse:
        default_id = next(iter(per_warehouse))
    default = locations.get(default_id) if default_id is not None else None
    return OutboundLine(
        id=line.id,
        sku_id=line.sku_id,
        sku_code=sku.sku_code,
        product_name=sku.name,
        requested_qty=line.requested_qty,
        ready_qty=ready,
        shipped_qty=line.shipped_qty,
        remaining_qty=remaining,
        warehouse_id=default.id if default else None,
        warehouse_code=default.code if default else None,
        warehouse_name=default.name if default else None,
        warehouses=[
            OutboundWarehouse(id=loc.id, code=loc.code, name=loc.name, ready_qty=quantity)
            for location_id, quantity in per_warehouse.items()
            if (loc := locations.get(location_id)) is not None
        ],
        promised_ship_date=line.manual_promised_date or (plan.promised_ship_date if plan else None),
    )


def _order_read(order: Order, lines: list[OutboundLine]) -> OutboundOrder:
    ready = sum(line.ready_qty for line in lines)
    shipped = sum(line.shipped_qty for line in lines)
    remaining = sum(line.remaining_qty for line in lines)
    if order.status == OrderStatus.SHIPPED or remaining == 0:
        readiness = None
        progress = OutboundProgress.SHIPPED
    else:
        if ready == remaining:
            readiness = OutboundReadiness.READY_FULL
        elif ready > 0:
            readiness = OutboundReadiness.READY_PARTIAL
        else:
            readiness = OutboundReadiness.WAITING_FOR_STOCK
        progress = OutboundProgress.PARTIALLY_SHIPPED if shipped else OutboundProgress.NOT_SHIPPED

    # A partially promised order cannot claim its outstanding units all have a promise.
    active_promises = [line.promised_ship_date for line in lines if line.remaining_qty > 0]
    promised = (
        max(day for day in active_promises if day is not None)
        if active_promises and None not in active_promises
        else None
    )
    return OutboundOrder(
        id=order.id,
        order_number=order.order_number,
        customer_name=order.customer_name,
        priority=order.priority,
        status=order.status,
        version=order.version,
        promised_ship_date=promised,
        readiness=readiness,
        progress=progress,
        requested_qty=sum(line.requested_qty for line in lines),
        ready_qty=ready,
        shipped_qty=shipped,
        remaining_qty=remaining,
        lines=lines,
    )


def read_outbound_orders(db: Session) -> list[OutboundOrder]:
    """Build complete order-wide readiness once, before endpoint-specific filtering."""
    rows = read_dispatchable_lines(db)
    allocations, physical = read_dispatchable_stock(db)
    locations = read_dispatch_locations(db)
    order_entities: dict[int, Order] = {}
    order_lines: dict[int, list[OutboundLine]] = defaultdict(list)
    # Under stale/overlapping holds, don't let filters promote lower-priority orders or
    # count the same physical stock twice. Match the allocation engine's active ordering.
    for order, line, sku, plan in sorted(
        rows,
        key=lambda row: active_demand_sort_key(
            row[0].priority, row[0].confirmed_at, row[0].order_number, row[1].id
        ),
    ):
        order_entities[order.id] = order
        order_lines[order.id].append(
            _line_read(order, line, sku, plan, allocations.get(line.id, []), physical, locations)
        )

    return [_order_read(order, order_lines[order.id]) for order in order_entities.values()]


def _located_at(order: OutboundOrder, location_id: int, shipment_order_ids: set[int]) -> bool:
    return order.id in shipment_order_ids or any(
        line.warehouse_id == location_id
        or any(warehouse.id == location_id for warehouse in line.warehouses)
        for line in order.lines
    )


def _matches_search(order: OutboundOrder, search: str) -> bool:
    return any(
        search in value.casefold()
        for value in (
            order.order_number,
            order.customer_name,
            *(line.sku_code for line in order.lines),
            *(line.product_name for line in order.lines),
        )
    )


def get_outbound_queue(
    db: Session,
    *,
    q: str | None,
    location_id: int | None,
    sku_id: int | None,
    priority: Priority | None,
    readiness: OutboundReadiness | None,
    progress: OutboundProgress | None,
    page: int,
    page_size: int,
) -> OutboundQueue:
    """Summarize each order once, then filter and paginate; row totals remain order-wide."""
    location_history = shipment_order_ids(db, location_id) if location_id is not None else set()
    search = q.strip().casefold() if q else ""
    result = [
        order
        for order in read_outbound_orders(db)
        if (priority is None or order.priority == priority)
        and (sku_id is None or any(line.sku_id == sku_id for line in order.lines))
        and (location_id is None or _located_at(order, location_id, location_history))
        and (not search or _matches_search(order, search))
        and (readiness is None or order.readiness == readiness)
        and (progress is None or order.progress == progress)
    ]
    summary = OutboundSummary(
        ready_full=sum(item.readiness == OutboundReadiness.READY_FULL for item in result),
        ready_partial=sum(item.readiness == OutboundReadiness.READY_PARTIAL for item in result),
        waiting_for_stock=sum(
            item.readiness == OutboundReadiness.WAITING_FOR_STOCK for item in result
        ),
        not_shipped=sum(item.progress == OutboundProgress.NOT_SHIPPED for item in result),
        partially_shipped=sum(
            item.progress == OutboundProgress.PARTIALLY_SHIPPED for item in result
        ),
        shipped=sum(item.progress == OutboundProgress.SHIPPED for item in result),
        total_ready_qty=sum(item.ready_qty for item in result),
    )
    offset = (page - 1) * page_size
    return OutboundQueue(
        summary=summary,
        orders=result[offset : offset + page_size],
        total=len(result),
        page=page,
        page_size=page_size,
    )
