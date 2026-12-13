from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import User
from app.core.clock import now_utc
from app.core.errors import ConflictError, UnprocessableError
from app.engine.types import SourceType
from app.models.catalog import Location, Sku
from app.models.orders import Allocation, Order, OrderLine, OrderStatus, Shipment
from app.models.supply import InventoryBalance, InventoryTxType
from app.repositories.orders import OrderRepository
from app.repositories.supply import InventoryRepository
from app.schemas.orders import OrderShipRequest
from app.services.audit import record_audit
from app.services.planning import recompute_skus


@dataclass(frozen=True)
class SplitShipmentAudit:
    reason: str
    previous_status: OrderStatus


def execute_ship_order(
    db: Session,
    order: Order,
    lines: list[OrderLine],
    data: OrderShipRequest,
    user: User,
    *,
    split_audit: SplitShipmentAudit | None = None,
) -> Order:
    """Ship on-hand allocated quantities for an order and update status, ledger, and plans."""
    if order.status not in (OrderStatus.FULFILLING, OrderStatus.PARTIALLY_SHIPPED):
        raise ConflictError(f"Cannot ship order in {order.status.value} status")

    if data.lines is not None:
        line_ids = [item.line_id for item in data.lines]
        if len(set(line_ids)) != len(line_ids):
            raise UnprocessableError("Duplicate line_id in ship request")

    repo = OrderRepository(db)
    inv_repo = InventoryRepository(db)
    allocs_by_line = repo.get_allocations(order.id)
    shippable_by_line: dict[int, list[Allocation]] = {
        ln.id: [a for a in allocs_by_line.get(ln.id, []) if a.source_type == SourceType.ON_HAND]
        for ln in lines
    }

    line_map = {ln.id: ln for ln in lines}
    to_ship: list[tuple[OrderLine, int]] = []
    if data.lines is None:
        for ln in lines:
            qty = sum(a.qty for a in shippable_by_line[ln.id])
            if qty > 0:
                to_ship.append((ln, qty))
    else:
        for item in data.lines:
            if item.line_id not in line_map:
                raise UnprocessableError(f"Line {item.line_id} not found on order")
            avail = sum(a.qty for a in shippable_by_line[item.line_id])
            if item.qty > avail:
                raise UnprocessableError(
                    f"Requested ship qty {item.qty} exceeds shippable qty {avail}"
                )
            to_ship.append((line_map[item.line_id], item.qty))

    if not to_ship:
        raise UnprocessableError("Nothing shippable for this order")

    before_status = order.status.value
    requested_total = sum(ln.requested_qty for ln in lines)
    previous_total = sum(ln.shipped_qty for ln in lines)
    sku_ids = {ln.sku_id for ln, _qty in to_ship}
    location_ids = {shippable_by_line[ln.id][0].location_id for ln, _qty in to_ship}
    skus = {sku.id: sku for sku in db.scalars(select(Sku).where(Sku.id.in_(sku_ids)))}
    locations = {
        loc.id: loc for loc in db.scalars(select(Location).where(Location.id.in_(location_ids)))
    }
    shipment_lines: list[dict[str, Any]] = []
    now = now_utc()
    for ln, qty in to_ship:
        loc_id = shippable_by_line[ln.id][0].location_id
        db.add(
            Shipment(
                order_id=order.id,
                order_line_id=ln.id,
                location_id=loc_id,
                qty=qty,
                shipped_at=now,
                actor=user.username,
            )
        )
        previous_shipped = ln.shipped_qty
        ln.shipped_qty += qty
        sku, location = skus[ln.sku_id], locations[loc_id]
        shipment_lines.append(
            {
                "sku_code": sku.sku_code,
                "product_name": sku.name,
                "warehouse_code": location.code,
                "warehouse_name": location.name,
                "shipped_qty": qty,
                "previous_shipped_qty": previous_shipped,
                "new_shipped_qty": ln.shipped_qty,
                "remaining_qty": ln.requested_qty - ln.shipped_qty,
            }
        )
        bal = db.scalar(
            select(InventoryBalance)
            .where(InventoryBalance.sku_id == ln.sku_id, InventoryBalance.location_id == loc_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if bal is None or bal.on_hand_qty < qty:
            raise UnprocessableError("Insufficient on-hand inventory to ship")
        bal.on_hand_qty -= qty
        bal.version += 1
        inv_repo.add_transaction(
            sku_id=ln.sku_id,
            location_id=loc_id,
            delta_qty=-qty,
            balance_after=bal.on_hand_qty,
            tx_type=InventoryTxType.SHIPMENT,
            reference_type="order",
            reference_id=order.id,
            reason=f"Shipment for {order.order_number}",
            actor=user.username,
        )

    all_shipped = all(ln.shipped_qty == ln.requested_qty for ln in lines)
    order.status = OrderStatus.SHIPPED if all_shipped else OrderStatus.PARTIALLY_SHIPPED
    order.version += 1
    shipped_total = sum(ln.shipped_qty for ln in lines)
    before = {
        "order_number": order.order_number,
        "status": before_status,
        "shipped_total": previous_total,
        "remaining_total": requested_total - previous_total,
    }
    after = {
        "order_number": order.order_number,
        "status": order.status.value,
        "shipped_total": shipped_total,
        "remaining_total": requested_total - shipped_total,
        "shipment_lines": shipment_lines,
    }
    record_audit(
        db,
        user=user,
        action="ORDER_SHIP",
        entity_type="order",
        entity_id=order.id,
        before_json=before,
        after_json=after,
        reason=split_audit.reason if split_audit else None,
        occurred_at=now,
    )
    if split_audit:
        record_audit(
            db,
            user=user,
            action="ACTION_SPLIT_SHIPMENT",
            entity_type="order",
            entity_id=order.id,
            before_json={**before, "status": split_audit.previous_status.value},
            after_json=after,
            reason=split_audit.reason,
            occurred_at=now,
        )
    recompute_skus(db, [ln.sku_id for ln in lines])
    return order
