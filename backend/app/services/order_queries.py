from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.engine.reasons import current_location_reason
from app.models.catalog import Location
from app.models.exceptions import OrderException
from app.models.orders import OrderStatus
from app.repositories.orders import OrderRepository
from app.schemas.orders import (
    AllocationResponse,
    LineExceptionResponse,
    LinePlanResponse,
    OrderDetailResponse,
    OrderLineDetailResponse,
    ShipmentResponse,
)
from app.services.planning import preview_order


def fetch_order_detail(db: Session, order_id: int) -> OrderDetailResponse:
    """Build order detail response with plans, allocations, shipments, and exceptions."""
    repo = OrderRepository(db)
    order = repo.get_by_id(order_id)
    if not order:
        raise NotFoundError(f"Order {order_id} not found")
    lines = repo.get_lines(order_id, active_only=False)
    shipments_map = repo.get_shipments(order_id)
    allocs_map = repo.get_allocations(order_id)
    open_excs = list(
        db.scalars(
            select(OrderException).where(
                OrderException.order_id == order_id, OrderException.resolved_at.is_(None)
            )
        )
    )
    excs_by_line: dict[int, list[LineExceptionResponse]] = {}
    for exc in open_excs:
        excs_by_line.setdefault(exc.order_line_id, []).append(
            LineExceptionResponse.model_validate(exc)
        )
    order_risk = max((e.risk_score for e in open_excs), default=0)

    if order.status == OrderStatus.DRAFT:
        preview_plans = preview_order(db, order, lines)
        line_responses = [
            OrderLineDetailResponse(
                id=ln.id,
                sku_id=ln.sku_id,
                requested_qty=ln.requested_qty,
                shipped_qty=ln.shipped_qty,
                preferred_location_id=ln.preferred_location_id,
                manual_promised_date=ln.manual_promised_date,
                manual_override_reason=ln.manual_override_reason,
                effective_promise=(
                    ln.manual_promised_date
                    or (preview_plans[ln.id].promised_ship_date if ln.id in preview_plans else None)
                ),
                canceled_at=ln.canceled_at,
                plan=(
                    LinePlanResponse(
                        planned_location_id=preview_plans[ln.id].planned_location_id,
                        allocated_qty=preview_plans[ln.id].allocated_qty,
                        backordered_qty=preview_plans[ln.id].backordered_qty,
                        promised_ship_date=preview_plans[ln.id].promised_ship_date,
                        promise_reason=preview_plans[ln.id].promise_reason,
                        is_preview=True,
                    )
                    if ln.id in preview_plans
                    else None
                ),
                allocations=[],
                shipments=[
                    ShipmentResponse.model_validate(s) for s in shipments_map.get(ln.id, [])
                ],
                open_exceptions=excs_by_line.get(ln.id, []),
            )
            for ln in lines
        ]
    else:
        plans_map = repo.get_line_plans(order_id)
        location_ids = {p.planned_location_id for p in plans_map.values() if p.planned_location_id}
        location_codes = (
            {
                loc.id: loc.code
                for loc in db.scalars(select(Location).where(Location.id.in_(location_ids)))
            }
            if location_ids
            else {}
        )
        line_responses = [
            OrderLineDetailResponse(
                id=ln.id,
                sku_id=ln.sku_id,
                requested_qty=ln.requested_qty,
                shipped_qty=ln.shipped_qty,
                preferred_location_id=ln.preferred_location_id,
                manual_promised_date=ln.manual_promised_date,
                manual_override_reason=ln.manual_override_reason,
                effective_promise=(
                    ln.manual_promised_date
                    or (plans_map[ln.id].promised_ship_date if ln.id in plans_map else None)
                ),
                canceled_at=ln.canceled_at,
                plan=(
                    LinePlanResponse(
                        planned_location_id=plans_map[ln.id].planned_location_id,
                        allocated_qty=plans_map[ln.id].allocated_qty,
                        backordered_qty=plans_map[ln.id].backordered_qty,
                        promised_ship_date=plans_map[ln.id].promised_ship_date,
                        promise_reason=current_location_reason(
                            plans_map[ln.id].promise_reason,
                            location_codes.get(plans_map[ln.id].planned_location_id or 0),
                        ),
                        is_preview=False,
                    )
                    if ln.id in plans_map
                    else None
                ),
                allocations=[
                    AllocationResponse.model_validate(a) for a in allocs_map.get(ln.id, [])
                ],
                shipments=[
                    ShipmentResponse.model_validate(s) for s in shipments_map.get(ln.id, [])
                ],
                open_exceptions=excs_by_line.get(ln.id, []),
            )
            for ln in lines
        ]

    return OrderDetailResponse(
        id=order.id,
        order_number=order.order_number,
        customer_name=order.customer_name,
        priority=order.priority,
        status=order.status,
        requested_ship_date=order.requested_ship_date,
        preferred_location_id=order.preferred_location_id,
        confirmed_at=order.confirmed_at,
        canceled_at=order.canceled_at,
        cancel_reason=order.cancel_reason,
        version=order.version,
        created_at=order.created_at,
        updated_at=order.updated_at,
        order_risk=order_risk,
        lines=line_responses,
    )
