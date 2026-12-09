from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import User
from app.core.clock import now_utc
from app.core.errors import ConflictError, UnprocessableError
from app.engine.types import SourceType
from app.models.orders import Allocation, Order, OrderLine, OrderStatus, Shipment
from app.models.supply import InventoryBalance, InventoryTxType
from app.repositories.orders import OrderRepository
from app.repositories.supply import InventoryRepository
from app.schemas.orders import OrderShipRequest
from app.services.audit import record_audit
from app.services.planning import recompute_skus


def execute_ship_order(
    db: Session,
    order: Order,
    lines: list[OrderLine],
    data: OrderShipRequest,
    user: User,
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
        ln.shipped_qty += qty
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
    before_status = order.status.value
    order.status = OrderStatus.SHIPPED if all_shipped else OrderStatus.PARTIALLY_SHIPPED
    order.version += 1
    record_audit(
        db,
        user=user,
        action="ORDER_SHIP",
        entity_type="order",
        entity_id=order.id,
        before_json={"status": before_status},
        after_json={"status": order.status.value},
    )
    recompute_skus(db, [ln.sku_id for ln in lines])
    return order
