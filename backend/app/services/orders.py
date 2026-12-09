from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import User
from app.core.clock import now_utc
from app.core.errors import ConflictError, NotFoundError, UnprocessableError
from app.models.exceptions import OrderException
from app.models.orders import Order, OrderLine, OrderStatus
from app.repositories.catalog import LocationRepository, SkuRepository
from app.repositories.orders import OrderRepository
from app.repositories.supply import InventoryRepository, lock_skus
from app.schemas.orders import (
    AllocationResponse,
    LineExceptionResponse,
    LinePlanResponse,
    OrderBulkCreate,
    OrderCancelRequest,
    OrderCreate,
    OrderDetailResponse,
    OrderLineAdd,
    OrderLineDetailResponse,
    OrderLineUpdate,
    OrderShipRequest,
    OrderUpdate,
    ShipmentResponse,
)
from app.services.audit import record_audit
from app.services.order_shipping import execute_ship_order
from app.services.order_state import assert_transition
from app.services.planning import preview_order, recompute_skus

_EDITABLE_HEADER_STATUSES = frozenset(
    {OrderStatus.DRAFT, OrderStatus.CONFIRMED, OrderStatus.FULFILLING}
)
_EDITABLE_LINE_STATUSES = frozenset(
    {
        OrderStatus.DRAFT,
        OrderStatus.CONFIRMED,
        OrderStatus.FULFILLING,
        OrderStatus.PARTIALLY_SHIPPED,
    }
)


class OrderService:
    """Business logic for customer orders, lines, state transitions, and shipping."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = OrderRepository(db)
        self.sku_repo = SkuRepository(db)
        self.loc_repo = LocationRepository(db)
        self.inv_repo = InventoryRepository(db)

    def _validate_refs(self, sku_ids: list[int], loc_ids: list[int | None]) -> None:
        for sid in set(sku_ids):
            if not self.sku_repo.get_by_id(sid):
                raise UnprocessableError(f"Unknown sku_id {sid}")
        for lid in {x for x in loc_ids if x is not None}:
            if not self.loc_repo.get_by_id(lid):
                raise UnprocessableError(f"Unknown location_id {lid}")

    def _lock_and_check_order(
        self, order_id: int, version: int, extra_skus: list[int] | None = None
    ) -> tuple[Order, list[OrderLine]]:
        order = self.repo.get_by_id(order_id)
        if not order:
            raise NotFoundError(f"Order {order_id} not found")
        lines = self.repo.get_lines(order_id, active_only=True)
        sku_ids = [ln.sku_id for ln in lines] + (extra_skus or [])
        if sku_ids:
            lock_skus(self.db, sku_ids)
        order = self.repo.get_by_id_for_update(order_id) or order
        if order.version != version:
            raise ConflictError(
                "Order version mismatch — review the latest version",
                details={"current_version": order.version},
            )
        lines = self.repo.get_lines(order_id, active_only=True)
        return order, lines

    def list_orders(self, page: int, page_size: int) -> list[Order]:
        return self.repo.list_paginated(page, page_size)

    def get_order_detail(self, order_id: int) -> OrderDetailResponse:
        order = self.repo.get_by_id(order_id)
        if not order:
            raise NotFoundError(f"Order {order_id} not found")
        lines = self.repo.get_lines(order_id, active_only=False)
        shipments_map = self.repo.get_shipments(order_id)
        allocs_map = self.repo.get_allocations(order_id)
        open_excs = list(
            self.db.scalars(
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
            preview_plans = preview_order(self.db, order, lines)
            line_responses = [
                OrderLineDetailResponse(
                    id=ln.id,
                    sku_id=ln.sku_id,
                    requested_qty=ln.requested_qty,
                    shipped_qty=ln.shipped_qty,
                    preferred_location_id=ln.preferred_location_id,
                    manual_promised_date=ln.manual_promised_date,
                    manual_override_reason=ln.manual_override_reason,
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
                    effective_promise=(
                        ln.manual_promised_date
                        or (
                            preview_plans[ln.id].promised_ship_date
                            if ln.id in preview_plans
                            else None
                        )
                    ),
                )
                for ln in lines
            ]
        else:
            plans_map = self.repo.get_line_plans(order_id)
            line_responses = [
                OrderLineDetailResponse(
                    id=ln.id,
                    sku_id=ln.sku_id,
                    requested_qty=ln.requested_qty,
                    shipped_qty=ln.shipped_qty,
                    preferred_location_id=ln.preferred_location_id,
                    manual_promised_date=ln.manual_promised_date,
                    manual_override_reason=ln.manual_override_reason,
                    canceled_at=ln.canceled_at,
                    plan=(
                        LinePlanResponse(
                            planned_location_id=plans_map[ln.id].planned_location_id,
                            allocated_qty=plans_map[ln.id].allocated_qty,
                            backordered_qty=plans_map[ln.id].backordered_qty,
                            promised_ship_date=plans_map[ln.id].promised_ship_date,
                            promise_reason=plans_map[ln.id].promise_reason,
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
                    effective_promise=(
                        ln.manual_promised_date
                        or (plans_map[ln.id].promised_ship_date if ln.id in plans_map else None)
                    ),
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

    def create_order(self, data: OrderCreate, user: User) -> Order:
        """Create a DRAFT order with lines; never persists line_plans."""
        if self.repo.get_by_number(data.order_number) is not None:
            raise ConflictError(f"Order '{data.order_number}' already exists")
        self._validate_refs(
            [ln.sku_id for ln in data.lines],
            [data.preferred_location_id, *[ln.preferred_location_id for ln in data.lines]],
        )
        order = Order(
            order_number=data.order_number,
            customer_name=data.customer_name,
            priority=data.priority,
            status=OrderStatus.DRAFT,
            requested_ship_date=data.requested_ship_date,
            preferred_location_id=data.preferred_location_id,
        )
        self.db.add(order)
        self.db.flush()
        for ln in data.lines:
            self.db.add(
                OrderLine(
                    order_id=order.id,
                    sku_id=ln.sku_id,
                    requested_qty=ln.requested_qty,
                    preferred_location_id=ln.preferred_location_id,
                )
            )
        self.db.flush()
        record_audit(
            self.db,
            user=user,
            action="ORDER_CREATE",
            entity_type="order",
            entity_id=order.id,
            after_json={"order_number": order.order_number, "status": "DRAFT"},
        )
        return order

    def bulk_create_orders(self, data: OrderBulkCreate, user: User) -> list[int]:
        """Create multiple DRAFT orders atomically in a single transaction."""
        try:
            return [self.create_order(o, user=user).id for o in data.orders]
        except Exception:
            self.db.rollback()
            raise

    def update_order(self, order_id: int, data: OrderUpdate, user: User) -> Order:
        order, lines = self._lock_and_check_order(order_id, data.version)
        if order.status not in _EDITABLE_HEADER_STATUSES:
            raise ConflictError(f"Cannot edit order in {order.status.value} status")
        if data.preferred_location_id is not None:
            self._validate_refs([], [data.preferred_location_id])

        recompute_needed = False
        if data.customer_name is not None:
            order.customer_name = data.customer_name
        if data.priority is not None and data.priority != order.priority:
            order.priority = data.priority
            recompute_needed = True
        if data.requested_ship_date is not None:
            order.requested_ship_date = data.requested_ship_date
        if (
            data.preferred_location_id is not None
            and data.preferred_location_id != order.preferred_location_id
        ):
            order.preferred_location_id = data.preferred_location_id
            recompute_needed = True

        order.version += 1
        record_audit(
            self.db,
            user=user,
            action="ORDER_UPDATE",
            entity_type="order",
            entity_id=order.id,
            after_json={"priority": order.priority.value, "version": order.version},
        )
        if recompute_needed and order.status != OrderStatus.DRAFT:
            recompute_skus(self.db, [ln.sku_id for ln in lines])
        self.db.commit()
        self.db.refresh(order)
        return order

    def confirm_order(self, order_id: int, version: int, user: User) -> Order:
        order, lines = self._lock_and_check_order(order_id, version)
        assert_transition(order.status, OrderStatus.CONFIRMED)
        order.status = OrderStatus.CONFIRMED
        order.confirmed_at = now_utc()
        order.version += 1
        self.db.flush()
        record_audit(
            self.db,
            user=user,
            action="ORDER_CONFIRM",
            entity_type="order",
            entity_id=order.id,
            before_json={"status": "DRAFT"},
            after_json={"status": "CONFIRMED"},
        )
        recompute_skus(self.db, [ln.sku_id for ln in lines])
        return order

    def release_order(self, order_id: int, version: int, user: User) -> Order:
        order, _ = self._lock_and_check_order(order_id, version)
        assert_transition(order.status, OrderStatus.FULFILLING)
        order.status = OrderStatus.FULFILLING
        order.version += 1
        record_audit(
            self.db,
            user=user,
            action="ORDER_RELEASE",
            entity_type="order",
            entity_id=order.id,
            before_json={"status": "CONFIRMED"},
            after_json={"status": "FULFILLING"},
        )
        return order

    def cancel_order(self, order_id: int, data: OrderCancelRequest, user: User) -> Order:
        order, lines = self._lock_and_check_order(order_id, data.version)
        assert_transition(order.status, OrderStatus.CANCELED)
        before_status = order.status.value
        order.status = OrderStatus.CANCELED
        order.canceled_at = now_utc()
        order.cancel_reason = data.reason
        order.version += 1
        record_audit(
            self.db,
            user=user,
            action="ORDER_CANCEL",
            entity_type="order",
            entity_id=order.id,
            before_json={"status": before_status},
            after_json={"status": "CANCELED"},
            reason=data.reason,
        )
        if before_status != OrderStatus.DRAFT.value:
            recompute_skus(self.db, [ln.sku_id for ln in lines])
        return order

    def ship_order(self, order_id: int, data: OrderShipRequest, user: User) -> Order:
        order, lines = self._lock_and_check_order(order_id, data.version)
        return execute_ship_order(self.db, order, lines, data, user)

    def add_line(self, order_id: int, data: OrderLineAdd, user: User) -> OrderLine:
        self._validate_refs([data.sku_id], [data.preferred_location_id])
        order, lines = self._lock_and_check_order(order_id, data.version, extra_skus=[data.sku_id])
        if order.status not in _EDITABLE_LINE_STATUSES:
            raise ConflictError(f"Cannot edit lines in {order.status.value} status")
        new_line = OrderLine(
            order_id=order.id,
            sku_id=data.sku_id,
            requested_qty=data.requested_qty,
            preferred_location_id=data.preferred_location_id,
        )
        self.db.add(new_line)
        self.db.flush()
        order.version += 1
        record_audit(
            self.db,
            user=user,
            action="ORDER_LINE_ADD",
            entity_type="order_line",
            entity_id=new_line.id,
            after_json={"sku_id": data.sku_id, "requested_qty": data.requested_qty},
        )
        if order.status != OrderStatus.DRAFT:
            recompute_skus(self.db, [ln.sku_id for ln in lines] + [data.sku_id])
        return new_line

    def update_line(
        self, order_id: int, line_id: int, data: OrderLineUpdate, user: User
    ) -> OrderLine:
        if data.preferred_location_id is not None:
            self._validate_refs([], [data.preferred_location_id])
        order, lines = self._lock_and_check_order(order_id, data.version)
        if order.status not in _EDITABLE_LINE_STATUSES:
            raise ConflictError(f"Cannot edit lines in {order.status.value} status")
        line = self.repo.get_line(order_id, line_id)
        if not line or line.canceled_at is not None:
            raise NotFoundError(f"Order line {line_id} not found")
        if data.requested_qty is not None:
            if data.requested_qty < line.shipped_qty:
                raise UnprocessableError("requested_qty cannot be less than shipped_qty")
            line.requested_qty = data.requested_qty
        if data.preferred_location_id is not None:
            line.preferred_location_id = data.preferred_location_id
        order.version += 1
        record_audit(
            self.db,
            user=user,
            action="ORDER_LINE_UPDATE",
            entity_type="order_line",
            entity_id=line.id,
            after_json={"requested_qty": line.requested_qty},
        )
        if order.status == OrderStatus.PARTIALLY_SHIPPED and all(
            ln.shipped_qty == ln.requested_qty for ln in lines
        ):
            order.status = OrderStatus.SHIPPED
            record_audit(
                self.db,
                user=user,
                action="ORDER_STATUS_CHANGE",
                entity_type="order",
                entity_id=order.id,
                before_json={"status": "PARTIALLY_SHIPPED"},
                after_json={"status": "SHIPPED"},
            )
        remaining = [ln for ln in lines if ln.id != line.id]
        if order.status == OrderStatus.PARTIALLY_SHIPPED and all(
            ln.shipped_qty == ln.requested_qty for ln in remaining
        ):
            order.status = OrderStatus.SHIPPED
            record_audit(
                self.db,
                user=user,
                action="ORDER_STATUS_CHANGE",
                entity_type="order",
                entity_id=order.id,
                before_json={"status": "PARTIALLY_SHIPPED"},
                after_json={"status": "SHIPPED"},
            )
        if order.status != OrderStatus.DRAFT:
            recompute_skus(self.db, [ln.sku_id for ln in lines])
        self.db.commit()
        self.db.refresh(line)
        return line

    def delete_line(self, order_id: int, line_id: int, version: int, user: User) -> None:
        order, lines = self._lock_and_check_order(order_id, version)
        if order.status not in _EDITABLE_LINE_STATUSES:
            raise ConflictError(f"Cannot delete lines in {order.status.value} status")
        line = self.repo.get_line(order_id, line_id)
        if not line or line.canceled_at is not None:
            raise NotFoundError(f"Order line {line_id} not found")
        if line.shipped_qty > 0:
            raise ConflictError("Cannot delete a line that has already shipped")
        if len(lines) <= 1:
            raise UnprocessableError("Cannot delete the last active line of an order")
        line.canceled_at = now_utc()
        order.version += 1
        record_audit(
            self.db,
            user=user,
            action="ORDER_LINE_DELETE",
            entity_type="order_line",
            entity_id=line.id,
        )
        remaining = [ln for ln in lines if ln.id != line.id]
        if order.status == OrderStatus.PARTIALLY_SHIPPED and all(
            ln.shipped_qty == ln.requested_qty for ln in remaining
        ):
            order.status = OrderStatus.SHIPPED
            record_audit(
                self.db,
                user=user,
                action="ORDER_STATUS_CHANGE",
                entity_type="order",
                entity_id=order.id,
                before_json={"status": "PARTIALLY_SHIPPED"},
                after_json={"status": "SHIPPED"},
            )
        if order.status != OrderStatus.DRAFT:
            recompute_skus(self.db, [ln.sku_id for ln in lines])
        self.db.commit()
