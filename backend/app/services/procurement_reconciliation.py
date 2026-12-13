"""Repair legacy PO metadata only when physical receiving evidence agrees."""

from dataclasses import dataclass

from app.repositories.procurement_receiving import read_linked_receipts
from app.services.procurement_receiving import status_for_receiving
from sqlalchemy.orm import Session

from app.core.auth import User
from app.core.errors import ConflictError, NotFoundError
from app.models.procurement import PurchaseOrder, PurchaseOrderLine, PurchaseOrderStatus
from app.models.supply import Receipt, ReceiptStatus
from app.repositories import procurement_reconciliation as repo
from app.services.audit import record_audit


@dataclass(frozen=True)
class LineCorrection:
    line_id: int
    receipt_code: str
    before: int
    after: int


@dataclass(frozen=True)
class ReconciliationPlan:
    po_number: str
    version: int
    before: PurchaseOrderStatus
    after: PurchaseOrderStatus
    corrections: tuple[LineCorrection, ...]

    @property
    def changed(self) -> bool:
        return self.before != self.after or bool(self.corrections)


def _credited_quantity(db: Session, line: PurchaseOrderLine, receipt: Receipt) -> int:
    if (line.sku_id, line.location_id) != (receipt.sku_id, receipt.location_id):
        raise ConflictError(f"Catalog mismatch for linked receipt {receipt.receipt_code}")
    if repo.receipt_link_count(db, receipt.id) != 1:
        raise ConflictError(f"Receipt {receipt.receipt_code} is linked to multiple PO lines")
    moves = repo.persisted_movements(db, receipt.id)
    if any((tx.sku_id, tx.location_id) != (receipt.sku_id, receipt.location_id) for tx in moves):
        raise ConflictError(f"Ledger catalog mismatch for receipt {receipt.receipt_code}")
    credits = [tx.delta_qty for tx in moves]
    if any(qty <= 0 for qty in credits) or sorted(credits) != sorted(
        repo.posted_receipt_quantities(db, receipt.id)
    ):
        raise ConflictError(f"Ledger and receipt events disagree for {receipt.receipt_code}")
    posted = sum(credits)
    if posted != receipt.received_qty or not 0 <= posted <= receipt.quantity:
        raise ConflictError(f"Persisted receipt quantity disagrees for {receipt.receipt_code}")
    if receipt.status == ReceiptStatus.RECEIVED and (
        posted != receipt.quantity or receipt.received_at is None
    ):
        raise ConflictError(f"Receipt {receipt.receipt_code} lacks complete receiving evidence")
    return posted


def _build_plan(db: Session, po: PurchaseOrder, receipts: dict[int, Receipt]) -> ReconciliationPlan:
    corrections: list[LineCorrection] = []
    target = posted = 0
    for line in sorted(po.lines, key=lambda line: line.id):
        receipt = receipts.get(line.receipt_id) if line.receipt_id is not None else None
        if receipt is None:
            if line.received_qty:
                raise ConflictError(f"PO line {line.id} has received quantity but no receipt")
            continue
        quantity = _credited_quantity(db, line, receipt)
        if line.confirmed_qty != receipt.quantity:
            raise ConflictError(f"Confirmed quantity disagrees for {receipt.receipt_code}")
        if quantity != line.received_qty:
            corrections.append(
                LineCorrection(line.id, receipt.receipt_code, line.received_qty, quantity)
            )
        target += receipt.quantity
        posted += quantity

    status = status_for_receiving(po.status, posted, target)
    if po.status == PurchaseOrderStatus.CANCELED and corrections:
        raise ConflictError(
            "Historical PO cancellation conflicts with receiving evidence; review manually"
        )
    if posted and len(receipts) != len(po.lines):
        raise ConflictError(
            "Not every line has a linked receipt; review confirmed quantities manually"
        )
    if po.status == PurchaseOrderStatus.RECEIVED and posted != target:
        raise ConflictError("Receiving evidence cannot substantiate the recorded RECEIVED status")
    return ReconciliationPlan(po.po_number, po.version, po.status, status, tuple(corrections))


def plan_reconciliation(
    db: Session, po_number: str, *, lock: bool = False
) -> tuple[PurchaseOrder, ReconciliationPlan]:
    """Read one PO, fail closed on discrepancies, and return a metadata-only plan."""
    po = repo.find_reconciliation_order(db, po_number, lock=lock)
    if po is None:
        raise NotFoundError(f"Purchase order {po_number} not found")
    return po, _build_plan(db, po, read_linked_receipts(db, po))


def apply_reconciliation(db: Session, expected: ReconciliationPlan, actor: User) -> bool:
    """Recheck the reviewed plan under locks and write only PO metadata and one audit entry."""
    po, current = plan_reconciliation(db, expected.po_number, lock=True)
    if not current.changed:
        return False
    if current != expected:
        raise ConflictError("Receiving evidence changed; review a new reconciliation plan")
    updated = {line.line_id: line for line in current.corrections}
    for item in po.lines:
        if item.id in updated:
            item.received_qty = updated[item.id].after
    po.status = current.after
    po.version += 1
    record_audit(
        db,
        user=actor,
        action="PO_RECEIPT_RECONCILE",
        entity_type="purchase_order",
        entity_id=po.id,
        before_json={
            "status": current.before.value,
            "received": {row.line_id: row.before for row in current.corrections},
        },
        after_json={
            "status": current.after.value,
            "received": {row.line_id: row.after for row in current.corrections},
        },
        reason="Reconciled PO metadata using receipt events and inventory postings",
    )
    return True
