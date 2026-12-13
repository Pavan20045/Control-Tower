from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.clock import warehouse_zone
from app.core.errors import UnprocessableError
from app.engine.types import SourceType
from app.models.audit import AuditLog
from app.models.catalog import Location, Sku
from app.models.orders import (
    Allocation,
    LinePlan,
    Order,
    OrderLine,
    OrderStatus,
    Priority,
    Shipment,
)
from app.models.supply import InventoryBalance
from app.schemas.outbound import (
    OutboundLine,
    OutboundOrder,
    OutboundProgress,
    OutboundQueue,
    OutboundReadiness,
    OutboundShipment,
    OutboundShipmentHistory,
    OutboundSummary,
    OutboundWarehouse,
)

_DISPATCH_ORDER_STATUSES = (
    OrderStatus.CONFIRMED,
    OrderStatus.FULFILLING,
    OrderStatus.PARTIALLY_SHIPPED,
    OrderStatus.SHIPPED,
)
_PRIORITY_RANK = {Priority.HIGH: 0, Priority.MED: 1, Priority.LOW: 2}
_SHIP_AUDIT_ACTIONS = ("ORDER_SHIP", "ACTION_SPLIT_SHIPMENT")


def _stock_snapshot(
    db: Session,
) -> tuple[dict[int, list[Allocation]], dict[tuple[int, int], int]]:
    """Read persisted on-hand holds alongside physical inventory; never consider ETA stock."""
    allocations: dict[int, list[Allocation]] = defaultdict(list)
    physical: dict[tuple[int, int], int] = {}
    records = db.execute(
        select(Allocation, InventoryBalance.on_hand_qty)
        .join(OrderLine, OrderLine.id == Allocation.order_line_id)
        .join(Order, Order.id == Allocation.order_id)
        .outerjoin(
            InventoryBalance,
            and_(
                InventoryBalance.sku_id == Allocation.sku_id,
                InventoryBalance.location_id == Allocation.location_id,
            ),
        )
        .where(
            Allocation.source_type == SourceType.ON_HAND,
            Allocation.qty > 0,
            OrderLine.canceled_at.is_(None),
            Order.status.in_(_DISPATCH_ORDER_STATUSES[:-1]),
        )
        .order_by(Allocation.available_date, Allocation.id)
    )
    for allocation, on_hand in records:
        allocations[allocation.order_line_id].append(allocation)
        physical[(allocation.sku_id, allocation.location_id)] = max(0, on_hand or 0)
    return allocations, physical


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
    rows = db.execute(
        select(Order, OrderLine, Sku, LinePlan)
        .join(OrderLine, OrderLine.order_id == Order.id)
        .join(Sku, Sku.id == OrderLine.sku_id)
        .outerjoin(LinePlan, LinePlan.order_line_id == OrderLine.id)
        .where(Order.status.in_(_DISPATCH_ORDER_STATUSES), OrderLine.canceled_at.is_(None))
    ).all()
    allocations, physical = _stock_snapshot(db)
    locations = {location.id: location for location in db.scalars(select(Location))}
    order_entities: dict[int, Order] = {}
    order_lines: dict[int, list[OutboundLine]] = defaultdict(list)
    # Under stale/overlapping holds, don't let filters promote lower-priority orders or
    # count the same physical stock twice. Match the allocation engine's active ordering.
    for order, line, sku, plan in sorted(
        rows,
        key=lambda row: (
            _PRIORITY_RANK[row[0].priority],
            row[0].confirmed_at or datetime.max,
            row[0].order_number,
            row[1].id,
        ),
    ):
        order_entities[order.id] = order
        order_lines[order.id].append(
            _line_read(order, line, sku, plan, allocations.get(line.id, []), physical, locations)
        )

    location_history = (
        set(db.scalars(select(Shipment.order_id).where(Shipment.location_id == location_id)))
        if location_id is not None
        else set()
    )
    search = q.strip().casefold() if q else ""
    result: list[OutboundOrder] = []
    for order in order_entities.values():
        lines = order_lines[order.id]
        if priority is not None and order.priority != priority:
            continue
        if sku_id is not None and not any(line.sku_id == sku_id for line in lines):
            continue
        if (
            location_id is not None
            and order.id not in location_history
            and not any(
                line.warehouse_id == location_id
                or any(warehouse.id == location_id for warehouse in line.warehouses)
                for line in lines
            )
        ):
            continue
        if search and not any(
            search in value.casefold()
            for value in (
                order.order_number,
                order.customer_name,
                *(line.sku_code for line in lines),
                *(line.product_name for line in lines),
            )
        ):
            continue
        item = _order_read(order, lines)
        if (readiness is None or item.readiness == readiness) and (
            progress is None or item.progress == progress
        ):
            result.append(item)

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


def _utc_business_midnight(day: date) -> datetime:
    try:
        return (
            datetime.combine(day, time.min, warehouse_zone())
            .astimezone(timezone.utc)
            .replace(tzinfo=None)
        )
    except (OverflowError, ValueError) as error:
        raise UnprocessableError("Shipment date is outside the supported range") from error


def _shipment_metadata(
    shipment: Shipment, sku: Sku, location: Location, events: list[AuditLog]
) -> tuple[str | None, str | None, Literal["FULL", "PARTIAL"] | None]:
    """Attach only matching, attributable audit metadata; do not guess for old rows."""
    generic = [event for event in events if event.action == "ORDER_SHIP"]
    splits = [event for event in events if event.action == "ACTION_SPLIT_SHIPMENT"]
    if len(generic) != 1 or len(splits) > 1:
        return None, None, None
    snapshot = generic[0].after_json or {}
    lines = snapshot.get("shipment_lines")
    if not isinstance(lines, list) or not any(
        isinstance(line, dict)
        and line.get("sku_code") == sku.sku_code
        and line.get("warehouse_code") == location.code
        and line.get("shipped_qty") == shipment.qty
        for line in lines
    ):
        return None, None, None
    status = snapshot.get("status")
    shipment_type: Literal["FULL", "PARTIAL"] | None
    if status == OrderStatus.SHIPPED.value:
        shipment_type = "FULL"
    elif status == OrderStatus.PARTIALLY_SHIPPED.value:
        shipment_type = "PARTIAL"
    else:
        shipment_type = None
    if splits:
        if splits[0].after_json != snapshot:
            return None, None, None
        return splits[0].reason, splits[0].action, shipment_type
    return generic[0].reason, generic[0].action, shipment_type


def get_outbound_shipments(
    db: Session,
    *,
    q: str | None,
    location_id: int | None,
    sku_id: int | None,
    priority: Priority | None,
    progress: OutboundProgress | None,
    order_id: int | None,
    date_from: date | None,
    date_to: date | None,
    page: int,
    page_size: int,
) -> OutboundShipmentHistory:
    if date_from and date_to and date_from > date_to:
        raise UnprocessableError("date_from must be on or before date_to")
    stmt = (
        select(Shipment, Order, OrderLine, Sku, Location)
        .join(Order, Order.id == Shipment.order_id)
        .join(OrderLine, OrderLine.id == Shipment.order_line_id)
        .join(Sku, Sku.id == OrderLine.sku_id)
        .join(Location, Location.id == Shipment.location_id)
    )
    if q and (term := q.strip()):
        stmt = stmt.where(
            or_(
                Order.order_number.icontains(term, autoescape=True),
                Order.customer_name.icontains(term, autoescape=True),
                Sku.sku_code.icontains(term, autoescape=True),
                Sku.name.icontains(term, autoescape=True),
            )
        )
    if location_id is not None:
        stmt = stmt.where(Shipment.location_id == location_id)
    if sku_id is not None:
        stmt = stmt.where(OrderLine.sku_id == sku_id)
    if priority is not None:
        stmt = stmt.where(Order.priority == priority)
    if order_id is not None:
        stmt = stmt.where(Shipment.order_id == order_id)
    if progress == OutboundProgress.SHIPPED:
        stmt = stmt.where(Order.status == OrderStatus.SHIPPED)
    elif progress == OutboundProgress.PARTIALLY_SHIPPED:
        stmt = stmt.where(Order.status != OrderStatus.SHIPPED)
    elif progress == OutboundProgress.NOT_SHIPPED:
        return OutboundShipmentHistory(shipments=[], total=0, page=page, page_size=page_size)
    if date_from is not None:
        stmt = stmt.where(Shipment.shipped_at >= _utc_business_midnight(date_from))
    if date_to is not None and date_to < date.max:
        stmt = stmt.where(Shipment.shipped_at < _utc_business_midnight(date_to + timedelta(days=1)))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by(Shipment.shipped_at.desc(), Shipment.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    audit: dict[tuple[int, datetime, str], list[AuditLog]] = defaultdict(list)
    if rows:
        order_ids = {row[0].order_id for row in rows}
        instants = {row[0].shipped_at for row in rows}
        for event in db.scalars(
            select(AuditLog).where(
                AuditLog.entity_type == "order",
                AuditLog.entity_id.in_(order_ids),
                AuditLog.created_at.in_(instants),
                AuditLog.action.in_(_SHIP_AUDIT_ACTIONS),
            )
        ):
            audit[(event.entity_id, event.created_at, event.actor)].append(event)

    history: list[OutboundShipment] = []
    for shipment, order, line, sku, location in rows:
        reason, action, shipment_type = _shipment_metadata(
            shipment,
            sku,
            location,
            audit.get((shipment.order_id, shipment.shipped_at, shipment.actor), []),
        )
        history.append(
            OutboundShipment(
                id=shipment.id,
                order_id=order.id,
                order_number=order.order_number,
                customer_name=order.customer_name,
                priority=order.priority,
                progress=(
                    OutboundProgress.SHIPPED
                    if order.status == OrderStatus.SHIPPED
                    else OutboundProgress.PARTIALLY_SHIPPED
                ),
                line_id=line.id,
                sku_code=sku.sku_code,
                product_name=sku.name,
                warehouse_id=location.id,
                warehouse_code=location.code,
                warehouse_name=location.name,
                qty=shipment.qty,
                shipped_at=shipment.shipped_at.replace(tzinfo=timezone.utc),
                actor=shipment.actor,
                reason=reason,
                action_type=action,
                shipment_type=shipment_type,
            )
        )
    return OutboundShipmentHistory(shipments=history, total=total, page=page, page_size=page_size)
