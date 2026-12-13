from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.auth import User
from app.core.errors import ConflictError, NotFoundError
from app.models.procurement import PurchaseOrder, PurchaseOrderLine, PurchaseOrderStatus
from app.models.supply import Receipt, ReceiptStatus
from app.repositories.procurement_receiving import (
    lock_purchase_order,
    po_ids_for_receipt,
    po_sku_ids,
    read_linked_receipts,
)
from app.repositories.supply import ReceiptRepository, lock_skus
from app.services.audit import record_audit


def status_for_receiving(
    current_status: PurchaseOrderStatus, received: int, target: int
) -> PurchaseOrderStatus:
    """Derive the lifecycle state from confirmed and physically received quantities."""
    if current_status == PurchaseOrderStatus.CANCELED or received == 0:
        return current_status
    if received == target:
        return PurchaseOrderStatus.RECEIVED
    return PurchaseOrderStatus.PARTIALLY_RECEIVED


@dataclass(frozen=True)
class LockedReceipt:
    receipt: Receipt
    po: PurchaseOrder | None


def lock_receipt_scope(db: Session, receipt_id: int) -> LockedReceipt:
    """Serialize cross-line receiving with confirmation, cancellation, and planning."""
    repo = ReceiptRepository(db)
    original = repo.get_by_id(receipt_id)
    if original is None:
        raise NotFoundError(f"Receipt {receipt_id} not found")
    po_ids = po_ids_for_receipt(db, receipt_id)
    if len(po_ids) > 1:
        raise ConflictError("This receipt has conflicting purchase order links")
    po_id = po_ids[0] if po_ids else None
    sku_ids = po_sku_ids(db, po_id) if po_id is not None else []
    lock_skus(db, [original.sku_id, *sku_ids])
    po = lock_purchase_order(db, po_id) if po_id is not None else None
    receipt = repo.get_by_id_for_update(receipt_id)
    if receipt is None:
        raise NotFoundError(f"Receipt {receipt_id} not found")
    if po_id is not None and po is None:
        raise ConflictError("This receipt has an inconsistent purchase order link")
    return LockedReceipt(receipt, po)


def _validate_link(line: PurchaseOrderLine, receipt: Receipt | None) -> None:
    if (
        receipt is None
        or line.sku_id != receipt.sku_id
        or line.location_id != receipt.location_id
        or line.confirmed_qty != receipt.quantity
        or line.received_qty != receipt.received_qty
        or not 0 <= receipt.received_qty <= receipt.quantity
        or receipt.status == ReceiptStatus.CANCELED
    ):
        raise ConflictError("Purchase order receipt history must be reconciled before this action")


def assert_po_receipts_consistent(db: Session, po: PurchaseOrder) -> None:
    """Reject inconsistent legacy links rather than guessing or crediting stock."""
    receipts = read_linked_receipts(db, po)
    if len(receipts) != len(po.lines):
        raise ConflictError("Purchase order receipt links must be reconciled before this action")
    for line in po.lines:
        linked_receipt = receipts.get(line.receipt_id) if line.receipt_id is not None else None
        _validate_link(line, linked_receipt)


def record_po_receiving(
    db: Session, po: PurchaseOrder, receipt: Receipt, user: User, reason: str | None
) -> None:
    """Mirror a physical receipt delta within the existing transaction."""
    line = next(line for line in po.lines if line.receipt_id == receipt.id)
    before = receiving_state(po, line)
    line.received_qty = receipt.received_qty
    po.status = status_for_receiving(
        po.status,
        sum(line.received_qty for line in po.lines),
        sum(line.confirmed_qty or 0 for line in po.lines),
    )
    po.version += 1
    record_audit(
        db,
        user=user,
        action="PO_RECEIVE",
        entity_type="purchase_order",
        entity_id=po.id,
        before_json=before,
        after_json=receiving_state(po, line),
        reason=reason,
    )


def update_po_eta(
    db: Session, po: PurchaseOrder, receipt: Receipt, before: datetime, user: User, reason: str
) -> None:
    """Record a changed linked receipt's ETA in Procurement as well as Supply."""
    line = next(line for line in po.lines if line.receipt_id == receipt.id)
    line.expected_arrival_time = receipt.expected_arrival_time
    po.version += 1
    record_audit(
        db,
        user=user,
        action="PO_RECEIPT_ETA",
        entity_type="purchase_order",
        entity_id=po.id,
        before_json={"expected_arrival_time": before.isoformat()},
        after_json={
            "po_number": po.po_number,
            "line_id": line.id,
            "receipt_id": receipt.id,
            "expected_arrival_time": receipt.expected_arrival_time.isoformat(),
        },
        reason=reason,
    )


def receiving_state(po: PurchaseOrder, line: PurchaseOrderLine) -> dict[str, int | str | None]:
    """Capture auditable PO and line-level stock progress."""
    return {
        "po_number": po.po_number,
        "status": po.status.value,
        "received_qty": sum(item.received_qty for item in po.lines),
        "remaining_qty": sum(item.remaining_qty for item in po.lines),
        "line_id": line.id,
        "receipt_id": line.receipt_id,
        "line_received_qty": line.received_qty,
        "line_remaining_qty": line.remaining_qty,
        "version": po.version,
    }


def update_po_transit(db: Session, po: PurchaseOrder, receipt: Receipt, user: User) -> None:
    """Start an open PO's transit lifecycle with the first dispatched receipt."""
    if po.status not in (PurchaseOrderStatus.SUPPLIER_CONFIRMED, PurchaseOrderStatus.IN_TRANSIT):
        return
    prior = po.status
    po.status = PurchaseOrderStatus.IN_TRANSIT
    po.version += 1
    record_audit(
        db,
        user=user,
        action="PO_STATUS_CHANGE",
        entity_type="purchase_order",
        entity_id=po.id,
        before_json={"status": prior.value},
        after_json={"po_number": po.po_number, "status": po.status.value, "receipt_id": receipt.id},
    )
