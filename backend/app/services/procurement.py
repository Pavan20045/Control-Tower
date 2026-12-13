from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.auth import User
from app.core.errors import ConflictError, NotFoundError, UnprocessableError
from app.models.procurement import (
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderStatus,
    Supplier,
    SupplierSku,
)
from app.models.supply import ReceiptStatus
from app.repositories.procurement_receiving import (
    lock_purchase_order,
    po_sku_ids,
    read_linked_receipts,
)
from app.repositories.supply import lock_skus
from app.schemas.procurement import (
    PurchaseOrderCreate,
    PurchaseOrderTransitionRequest,
    SupplierCreate,
    SupplierUpdate,
)
from app.schemas.supply import ReceiptTransitionRequest
from app.services.audit import record_audit
from app.services.procurement_confirm import confirm_receipts
from app.services.procurement_receiving import assert_po_receipts_consistent
from app.services.supply import SupplyService

_BASIC_TRANSITIONS = frozenset(
    (
        (PurchaseOrderStatus.DRAFT, PurchaseOrderStatus.APPROVED),
        (PurchaseOrderStatus.APPROVED, PurchaseOrderStatus.ORDERED),
    )
)


class ProcurementService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_suppliers(self, q: str | None = None) -> list[Supplier]:
        stmt = (
            select(Supplier).options(selectinload(Supplier.sku_links)).order_by(Supplier.id.desc())
        )
        if q:
            like = f"%{q}%"
            stmt = stmt.where(Supplier.code.ilike(like) | Supplier.name.ilike(like))
        return list(self.db.scalars(stmt))

    def create_supplier(self, data: SupplierCreate, user: User) -> Supplier:
        sup = Supplier(
            code=data.code,
            name=data.name,
            contact_email=data.contact_email,
            contact_phone=data.contact_phone,
        )
        self.db.add(sup)
        self.db.flush()
        for s in data.skus:
            self.db.add(
                SupplierSku(supplier_id=sup.id, sku_id=s.sku_id, lead_time_days=s.lead_time_days)
            )
        self.db.flush()
        record_audit(
            self.db,
            user=user,
            action="SUPPLIER_CREATE",
            entity_type="supplier",
            entity_id=sup.id,
            after_json={"code": sup.code, "name": sup.name},
        )
        return sup

    def update_supplier(self, supplier_id: int, data: SupplierUpdate, user: User) -> Supplier:
        sup = self.db.scalar(
            select(Supplier)
            .where(Supplier.id == supplier_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if not sup:
            raise NotFoundError(f"Supplier {supplier_id} not found")
        if sup.version != data.version:
            raise ConflictError("Supplier version conflict", {"current_version": sup.version})
        if data.name is not None:
            sup.name = data.name
        if data.contact_email is not None:
            sup.contact_email = data.contact_email
        if data.contact_phone is not None:
            sup.contact_phone = data.contact_phone
        if data.skus is not None:
            sup.sku_links.clear()
            self.db.flush()
            for s in data.skus:
                sup.sku_links.append(
                    SupplierSku(
                        supplier_id=sup.id, sku_id=s.sku_id, lead_time_days=s.lead_time_days
                    )
                )
        sup.version += 1
        self.db.flush()
        record_audit(
            self.db,
            user=user,
            action="SUPPLIER_UPDATE",
            entity_type="supplier",
            entity_id=sup.id,
            after_json={"name": sup.name},
        )
        return sup

    def list_purchase_orders(
        self, status: PurchaseOrderStatus | None = None, q: str | None = None
    ) -> list[PurchaseOrder]:
        stmt = (
            select(PurchaseOrder)
            .options(selectinload(PurchaseOrder.lines).selectinload(PurchaseOrderLine.receipt))
            .order_by(PurchaseOrder.id.desc())
        )
        if status is not None:
            stmt = stmt.where(PurchaseOrder.status == status)
        if q:
            stmt = stmt.where(PurchaseOrder.po_number.ilike(f"%{q}%"))
        return list(self.db.scalars(stmt))

    def next_po_number(self) -> str:
        existing = list(self.db.scalars(select(PurchaseOrder.po_number)))
        max_num = 1000
        for code in existing:
            if code.startswith("PO-") and code[3:].isdigit():
                max_num = max(max_num, int(code[3:]))
        return f"PO-{max_num + 1}"

    def create_po(self, data: PurchaseOrderCreate, user: User) -> PurchaseOrder:
        sup = self.db.get(Supplier, data.supplier_id)
        if not sup:
            raise NotFoundError(f"Supplier {data.supplier_id} not found")
        po_number = (
            data.po_number.strip()
            if data.po_number and data.po_number.strip()
            else self.next_po_number()
        )
        if self.db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_number == po_number)):
            raise ConflictError(f"Purchase order {po_number} already exists")
        po = PurchaseOrder(po_number=po_number, supplier_id=data.supplier_id, notes=data.notes)
        self.db.add(po)
        self.db.flush()
        for ln in data.lines:
            self.db.add(
                PurchaseOrderLine(
                    purchase_order_id=po.id,
                    sku_id=ln.sku_id,
                    location_id=ln.location_id,
                    ordered_qty=ln.ordered_qty,
                    expected_arrival_time=ln.expected_arrival_time,
                )
            )
        self.db.flush()
        record_audit(
            self.db,
            user=user,
            action="PO_CREATE",
            entity_type="purchase_order",
            entity_id=po.id,
            after_json={"po_number": po.po_number, "status": po.status.value},
        )
        return po

    def transition_po(
        self,
        po_id: int,
        target: PurchaseOrderStatus,
        data: PurchaseOrderTransitionRequest,
        user: User,
    ) -> PurchaseOrder:
        """Advance a purchase order and its dependent receipts atomically."""
        po = self._lock_po_for_transition(po_id, target)
        if po.version != data.version:
            raise ConflictError("Purchase order version conflict", {"current_version": po.version})
        prev = po.status
        before = _po_snapshot(po)
        extra: dict[str, Any] = {}
        if (prev, target) in _BASIC_TRANSITIONS:
            pass
        elif target == PurchaseOrderStatus.SUPPLIER_CONFIRMED and prev in (
            PurchaseOrderStatus.APPROVED,
            PurchaseOrderStatus.ORDERED,
        ):
            if not data.reason or not data.reason.strip():
                raise UnprocessableError("Confirmation reason is required")
            extra["lines"] = confirm_receipts(self.db, po, data, user)
        elif target == PurchaseOrderStatus.CANCELED and prev not in (
            PurchaseOrderStatus.RECEIVED,
            PurchaseOrderStatus.CANCELED,
        ):
            if not data.reason or not data.reason.strip():
                raise UnprocessableError("Cancellation reason is required")
            extra["canceled_lines"] = self._cancel_receipts(po, data.reason.strip(), user)
            po.cancellation_reason = data.reason.strip()
        else:
            raise ConflictError(f"Cannot transition PO from {prev.value} to {target.value}")
        po.status = target
        po.version += 1
        self.db.flush()
        record_audit(
            self.db,
            user=user,
            action="PO_STATUS_CHANGE",
            entity_type="purchase_order",
            entity_id=po.id,
            before_json=before,
            after_json={**_po_snapshot(po), **extra},
            reason=data.reason,
        )
        return po

    def _lock_po_for_transition(self, po_id: int, target: PurchaseOrderStatus) -> PurchaseOrder:
        if target in (PurchaseOrderStatus.SUPPLIER_CONFIRMED, PurchaseOrderStatus.CANCELED):
            lock_skus(self.db, po_sku_ids(self.db, po_id))
        po = lock_purchase_order(self.db, po_id)
        if po is None:
            raise NotFoundError(f"Purchase order {po_id} not found")
        return po

    def _cancel_receipts(
        self, po: PurchaseOrder, reason: str, user: User
    ) -> list[dict[str, int | None]]:
        if not any(line.receipt_id is not None for line in po.lines):
            return [
                {"line_id": line.id, "receipt_id": None, "canceled_qty": line.ordered_qty}
                for line in po.lines
            ]
        receipts = read_linked_receipts(self.db, po)
        if receipts and all(
            receipt.status == ReceiptStatus.RECEIVED for receipt in receipts.values()
        ):
            raise ConflictError("Cannot cancel a fully received purchase order")
        assert_po_receipts_consistent(self.db, po)
        supply = SupplyService(self.db)
        canceled: list[dict[str, int | None]] = []
        for line in po.lines:
            receipt = receipts[line.receipt_id] if line.receipt_id is not None else None
            if receipt is None or receipt.remaining_qty == 0:
                continue
            canceled.append(
                {
                    "line_id": line.id,
                    "receipt_id": receipt.id,
                    "canceled_qty": receipt.remaining_qty,
                }
            )
            supply.cancel_receipt(
                receipt.id,
                ReceiptTransitionRequest(version=receipt.version, reason=reason),
                user,
                purchase_order_id=po.id,
            )
        return canceled


def _po_snapshot(po: PurchaseOrder) -> dict[str, int | str | None]:
    return {
        "po_number": po.po_number,
        "status": po.status.value,
        "version": po.version,
        "received_qty": sum(line.received_qty for line in po.lines),
        "remaining_qty": sum(line.remaining_qty for line in po.lines),
        "cancellation_reason": po.cancellation_reason,
    }
