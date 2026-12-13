from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.auth import User
from app.core.errors import ConflictError, NotFoundError
from app.models.procurement import (
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderStatus,
    Supplier,
    SupplierSku,
)
from app.models.supply import ReceiptStatus
from app.repositories.supply import lock_skus
from app.schemas.procurement import (
    PurchaseOrderCreate,
    SupplierCreate,
    SupplierUpdate,
)
from app.schemas.supply import ReceiptCreate, ReceiptTransitionRequest
from app.services.audit import record_audit
from app.services.supply import SupplyService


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
            .options(selectinload(PurchaseOrder.lines))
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
        version: int,
        reason: str | None,
        user: User,
        confirmed_qty: int | None = None,
        expected_arrival_time: datetime | None = None,
    ) -> PurchaseOrder:
        po = self._lock_po_for_transition(po_id, target)
        if po.version != version:
            raise ConflictError("Purchase order version conflict", {"current_version": po.version})

        prev = po.status
        if target == PurchaseOrderStatus.APPROVED and prev == PurchaseOrderStatus.DRAFT:
            po.status = PurchaseOrderStatus.APPROVED
        elif target == PurchaseOrderStatus.ORDERED and prev == PurchaseOrderStatus.APPROVED:
            po.status = PurchaseOrderStatus.ORDERED
        elif target == PurchaseOrderStatus.SUPPLIER_CONFIRMED and prev in (
            PurchaseOrderStatus.APPROVED,
            PurchaseOrderStatus.ORDERED,
        ):
            if not reason or not reason.strip():
                raise HTTPException(status_code=422, detail="Confirmation reason is required")
            po.status = PurchaseOrderStatus.SUPPLIER_CONFIRMED
            self._confirm_receipts(po, confirmed_qty, expected_arrival_time, user)
        elif target == PurchaseOrderStatus.CANCELED and prev not in (
            PurchaseOrderStatus.RECEIVED,
            PurchaseOrderStatus.CANCELED,
        ):
            po.status = PurchaseOrderStatus.CANCELED
            self._cancel_receipts(po, reason, user)
        else:
            raise ConflictError(f"Cannot transition PO from {prev.value} to {target.value}")

        po.version += 1
        self.db.flush()
        record_audit(
            self.db,
            user=user,
            action="PO_STATUS_CHANGE",
            entity_type="purchase_order",
            entity_id=po.id,
            before_json={"status": prev.value},
            after_json={"status": po.status.value},
            reason=reason,
        )
        return po

    def _lock_po_for_transition(self, po_id: int, target: PurchaseOrderStatus) -> PurchaseOrder:
        if target in (PurchaseOrderStatus.SUPPLIER_CONFIRMED, PurchaseOrderStatus.CANCELED):
            # PO line SKUs are immutable after creation. Match receipt/inventory writers:
            # acquire the full SKU set in sorted order before locking PO/receipt rows.
            sku_ids = list(
                self.db.scalars(
                    select(PurchaseOrderLine.sku_id).where(
                        PurchaseOrderLine.purchase_order_id == po_id
                    )
                )
            )
            lock_skus(self.db, sku_ids)
        po = self.db.scalar(
            select(PurchaseOrder)
            .where(PurchaseOrder.id == po_id)
            .options(selectinload(PurchaseOrder.lines))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if not po:
            raise NotFoundError(f"Purchase order {po_id} not found")
        return po

    def _confirm_receipts(
        self,
        po: PurchaseOrder,
        confirmed_qty: int | None,
        expected_arrival_time: datetime | None,
        user: User,
    ) -> None:
        supply_svc = SupplyService(self.db)
        for idx, ln in enumerate(po.lines, start=1):
            if confirmed_qty is not None:
                ln.ordered_qty = confirmed_qty
            if expected_arrival_time is not None:
                ln.expected_arrival_time = expected_arrival_time
            if ln.receipt_id is None:
                rec = supply_svc.create_receipt(
                    ReceiptCreate(
                        receipt_code=f"{po.po_number}-L{idx}",
                        sku_id=ln.sku_id,
                        location_id=ln.location_id,
                        quantity=ln.ordered_qty,
                        expected_arrival_time=ln.expected_arrival_time,
                    ),
                    user,
                )
                ln.receipt_id = rec.id

    def _cancel_receipts(self, po: PurchaseOrder, reason: str | None, user: User) -> None:
        supply_svc = SupplyService(self.db)
        for ln in po.lines:
            if ln.receipt_id is not None:
                rec = supply_svc.get_receipt(ln.receipt_id)
                if rec.status in (ReceiptStatus.PLANNED, ReceiptStatus.IN_TRANSIT):
                    supply_svc.cancel_receipt(
                        rec.id,
                        ReceiptTransitionRequest(
                            version=rec.version,
                            reason=reason or f"PO {po.po_number} canceled",
                        ),
                        user,
                    )
