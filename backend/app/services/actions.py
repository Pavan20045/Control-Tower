from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import User
from app.core.clock import business_date, today_business
from app.core.errors import ConflictError, NotFoundError, UnprocessableError
from app.engine.allocation import allocate_sku
from app.engine.types import OrderLineInput
from app.models.orders import LinePlan, OrderStatus
from app.models.supply import Receipt, ReceiptStatus
from app.repositories.catalog import LocationRepository
from app.repositories.orders import OrderRepository
from app.repositories.supply import lock_skus
from app.schemas.actions import (
    ExpediteReceiptRequest,
    OverridePromisedDateRequest,
    ReassignLocationRequest,
    SplitShipmentRequest,
)
from app.schemas.orders import OrderShipRequest
from app.services.audit import record_audit
from app.services.exceptions import refresh_exceptions
from app.services.orders import OrderService
from app.services.planning import _load_sku_inputs, recompute_skus


def _is_strictly_better(
    cur_bo: int, cur_date: date | None, prop_bo: int, prop_date: date | None
) -> bool:
    if prop_bo < cur_bo:
        return True
    if prop_bo > cur_bo:
        return False
    return bool(prop_date is not None and (cur_date is None or prop_date < cur_date))


class PlannerActionService:
    """Service for planner actions: expedite, reassign, override, split shipment."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.order_repo = OrderRepository(db)
        self.loc_repo = LocationRepository(db)

    def expedite_receipt(self, data: ExpediteReceiptRequest, user: User) -> dict[str, Any]:
        receipt = self.db.get(Receipt, data.receipt_id)
        if not receipt:
            raise NotFoundError(f"Receipt {data.receipt_id} not found")
        lock_skus(self.db, [receipt.sku_id])
        receipt = (
            self.db.scalar(
                select(Receipt)
                .where(Receipt.id == data.receipt_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            or receipt
        )

        if receipt.status not in (ReceiptStatus.PLANNED, ReceiptStatus.IN_TRANSIT):
            raise ConflictError(f"Cannot expedite receipt in {receipt.status.value} status")
        if receipt.version != data.receipt_version:
            raise ConflictError(
                "Receipt version mismatch — review the latest version",
                details={"current_version": receipt.version},
            )
        if data.new_expected_arrival_time >= receipt.expected_arrival_time:
            raise UnprocessableError(
                "new_expected_arrival_time must be earlier than current expected_arrival_time"
            )

        before_eta = receipt.expected_arrival_time.isoformat()
        receipt.expected_arrival_time = data.new_expected_arrival_time
        receipt.version += 1
        record_audit(
            self.db,
            user=user,
            action="ACTION_EXPEDITE_RECEIPT",
            entity_type="receipt",
            entity_id=receipt.id,
            before_json={"expected_arrival_time": before_eta},
            after_json={"expected_arrival_time": receipt.expected_arrival_time.isoformat()},
            reason=data.reason,
        )
        recompute_skus(self.db, [receipt.sku_id])
        return {"receipt_id": receipt.id, "version": receipt.version}

    def reassign_location(self, data: ReassignLocationRequest, user: User) -> dict[str, Any]:
        if not self.loc_repo.get_by_id(data.location_id):
            raise UnprocessableError(f"Unknown location_id {data.location_id}")
        order = self.order_repo.get_by_id(data.order_id)
        if not order:
            raise NotFoundError(f"Order {data.order_id} not found")
        line = self.order_repo.get_line(data.order_id, data.line_id)
        if not line or line.canceled_at is not None:
            raise NotFoundError(f"Order line {data.line_id} not found")

        lock_skus(self.db, [line.sku_id])
        order = self.order_repo.get_by_id_for_update(data.order_id) or order
        if order.version != data.order_version:
            raise ConflictError(
                "Order version mismatch — review the latest version",
                details={"current_version": order.version},
            )

        cur_plan = self.db.scalar(select(LinePlan).where(LinePlan.order_line_id == line.id))
        cur_bo = cur_plan.backordered_qty if cur_plan else (line.requested_qty - line.shipped_qty)
        cur_date = cur_plan.promised_ship_date if cur_plan else None
        current_summary = {
            "location_id": cur_plan.planned_location_id if cur_plan else None,
            "backordered_qty": cur_bo,
            "promised_ship_date": cur_date.isoformat() if cur_date else None,
        }

        locs, oh, recs, eng_lines, _ = _load_sku_inputs(self.db, line.sku_id)
        modified_lines = [
            OrderLineInput(
                line_id=ln.line_id,
                order_id=ln.order_id,
                order_number=ln.order_number,
                priority=ln.priority,
                confirmed_at=ln.confirmed_at,
                sku_id=ln.sku_id,
                open_qty=ln.open_qty,
                preferred_location_id=data.location_id
                if ln.line_id == line.id
                else ln.preferred_location_id,
                is_draft=ln.is_draft,
            )
            for ln in eng_lines
        ]
        prop_plans, _ = allocate_sku(today_business(), line.sku_id, locs, oh, recs, modified_lines)
        prop_plan = next((p for p in prop_plans if p.line_id == line.id), None)
        prop_bo = prop_plan.backordered_qty if prop_plan else cur_bo
        prop_date = prop_plan.promised_ship_date if prop_plan else None
        proposed_summary = {
            "location_id": data.location_id,
            "backordered_qty": prop_bo,
            "promised_ship_date": prop_date.isoformat() if prop_date else None,
        }

        if not _is_strictly_better(cur_bo, cur_date, prop_bo, prop_date):
            raise UnprocessableError(
                "New location does not improve fulfillment",
                details={"current": current_summary, "proposed": proposed_summary},
            )

        before_loc = line.preferred_location_id
        line.preferred_location_id = data.location_id
        order.version += 1
        record_audit(
            self.db,
            user=user,
            action="ACTION_REASSIGN_LOCATION",
            entity_type="order_line",
            entity_id=line.id,
            before_json={"preferred_location_id": before_loc},
            after_json={"preferred_location_id": data.location_id},
            reason=data.reason,
        )
        recompute_skus(self.db, [line.sku_id])
        return {
            "before": current_summary,
            "after": proposed_summary,
            "order_version": order.version,
        }

    def override_promised_date(
        self, data: OverridePromisedDateRequest, user: User
    ) -> dict[str, Any]:
        order = self.order_repo.get_by_id(data.order_id)
        if not order:
            raise NotFoundError(f"Order {data.order_id} not found")
        line = self.order_repo.get_line(data.order_id, data.line_id)
        if not line or line.canceled_at is not None:
            raise NotFoundError(f"Order line {data.line_id} not found")

        lock_skus(self.db, [line.sku_id])
        order = self.order_repo.get_by_id_for_update(data.order_id) or order
        if order.version != data.order_version:
            raise ConflictError(
                "Order version mismatch — review the latest version",
                details={"current_version": order.version},
            )

        before_date = line.manual_promised_date.isoformat() if line.manual_promised_date else None
        line.manual_promised_date = data.promised_date
        line.manual_override_reason = data.reason if data.promised_date is not None else None
        order.version += 1
        record_audit(
            self.db,
            user=user,
            action="ACTION_OVERRIDE_PROMISED_DATE",
            entity_type="order_line",
            entity_id=line.id,
            before_json={"manual_promised_date": before_date},
            after_json={
                "manual_promised_date": (
                    data.promised_date.isoformat() if data.promised_date else None
                )
            },
            reason=data.reason,
        )
        self.db.flush()
        refresh_exceptions(self.db, [line.sku_id])
        return {"order_id": order.id, "line_id": line.id, "order_version": order.version}

    def split_shipment(self, data: SplitShipmentRequest, user: User) -> dict[str, Any]:
        order = self.order_repo.get_by_id(data.order_id)
        if not order:
            raise NotFoundError(f"Order {data.order_id} not found")
        if order.status not in (
            OrderStatus.CONFIRMED,
            OrderStatus.FULFILLING,
            OrderStatus.PARTIALLY_SHIPPED,
        ):
            raise ConflictError(f"Cannot split-ship order in {order.status.value} status")
        if order.version != data.order_version:
            raise ConflictError(
                "Order version mismatch — review the latest version",
                details={"current_version": order.version},
            )

        svc = OrderService(self.db)
        current_version = order.version
        if order.status == OrderStatus.CONFIRMED:
            rel = svc.release_order(order.id, current_version, user=user)
            self.db.flush()
            current_version = rel.version

        shipped = svc.ship_order(
            order.id, OrderShipRequest(version=current_version, lines=None), user=user
        )
        record_audit(
            self.db,
            user=user,
            action="ACTION_SPLIT_SHIPMENT",
            entity_type="order",
            entity_id=order.id,
            after_json={"status": shipped.status.value},
            reason=data.reason,
        )
        return {"order_id": shipped.id, "status": shipped.status.value, "version": shipped.version}

    def preview_reassign_location(
        self, order_id: int, line_id: int, location_id: int
    ) -> dict[str, Any]:
        """Read-only in-memory preview of supply and allocation at a candidate location."""
        from app.engine.allocation import allocate_sku
        from app.engine.types import SourceType
        from app.models.catalog import Location
        from app.models.orders import Allocation, Order, OrderLine
        from app.models.supply import InventoryBalance, Receipt, ReceiptStatus
        from app.services.planning import _load_sku_inputs

        order = self.db.get(Order, order_id)
        if not order:
            raise NotFoundError(f"Order {order_id} not found")
        line = self.db.get(OrderLine, line_id)
        if not line or line.order_id != order_id or line.canceled_at is not None:
            raise NotFoundError(f"Order line {line_id} not found")
        loc = self.db.get(Location, location_id)
        if not loc:
            raise NotFoundError(f"Location {location_id} not found")

        bal = self.db.scalar(
            select(InventoryBalance).where(
                InventoryBalance.sku_id == line.sku_id,
                InventoryBalance.location_id == location_id,
            )
        )
        physical_oh = bal.on_hand_qty if bal else 0
        reserved_other = sum(
            a.qty
            for a in self.db.scalars(
                select(Allocation).where(
                    Allocation.sku_id == line.sku_id,
                    Allocation.location_id == location_id,
                    Allocation.source_type == SourceType.ON_HAND,
                    Allocation.order_line_id != line_id,
                )
            )
        )
        unallocated_oh = max(0, physical_oh - reserved_other)

        recs = list(
            self.db.scalars(
                select(Receipt).where(
                    Receipt.sku_id == line.sku_id,
                    Receipt.location_id == location_id,
                    Receipt.status.in_([ReceiptStatus.PLANNED, ReceiptStatus.IN_TRANSIT]),
                )
            )
        )
        incoming_qty = sum(r.quantity for r in recs)

        from dataclasses import replace

        locs_in, oh_in, rec_in, lines_in, _ = _load_sku_inputs(self.db, line.sku_id)
        # Override preferred_location_id for the target line in memory only
        patched_lines = [
            (replace(ln, preferred_location_id=location_id) if ln.line_id == line_id else ln)
            for ln in lines_in
        ]
        plans, allocs = allocate_sku(
            today_business(), line.sku_id, locs_in, oh_in, rec_in, patched_lines
        )
        plan = next((p for p in plans if p.line_id == line_id), None)
        ln_allocs = [a for a in allocs if a.line_id == line_id]
        imm_qty = sum(a.qty for a in ln_allocs if a.source_type == SourceType.ON_HAND)
        inb_qty = sum(a.qty for a in ln_allocs if a.source_type == SourceType.RECEIPT)

        return {
            "location_code": loc.code,
            "location_name": loc.name,
            "requested_qty": line.requested_qty,
            "physical_on_hand_qty": physical_oh,
            "reserved_for_other_orders_qty": reserved_other,
            "unallocated_on_hand_qty": unallocated_oh,
            "incoming_qty": incoming_qty,
            "receipts": [
                {
                    "receipt_code": r.receipt_code,
                    "expected_arrival_date": business_date(
                        r.expected_arrival_time, loc.timezone
                    ).isoformat(),
                    "quantity": r.quantity,
                }
                for r in recs
            ],
            "immediate_allocatable_qty": imm_qty,
            "inbound_allocatable_qty": inb_qty,
            "projected_allocated_qty": plan.allocated_qty if plan else 0,
            "projected_backordered_qty": plan.backordered_qty if plan else line.requested_qty,
            "projected_promised_ship_date": (
                plan.promised_ship_date.isoformat() if plan and plan.promised_ship_date else None
            ),
        }
