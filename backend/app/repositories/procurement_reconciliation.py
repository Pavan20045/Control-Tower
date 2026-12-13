"""Lookup persisted receiving evidence without posting stock movements."""

from app.repositories.procurement_receiving import lock_purchase_order, po_sku_ids
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.procurement import PurchaseOrder, PurchaseOrderLine
from app.models.supply import InventoryTransaction, InventoryTxType, ReceiptEvent
from app.repositories.receipt_evidence import is_receiving_event
from app.repositories.supply import lock_skus


def find_reconciliation_order(db: Session, po_number: str, *, lock: bool) -> PurchaseOrder | None:
    """Lock the order using the same sorted SKU-first order as operational receiving."""
    stmt = select(PurchaseOrder).where(PurchaseOrder.po_number == po_number)
    if not lock:
        return db.scalar(stmt.options(selectinload(PurchaseOrder.lines)))
    po_id = db.scalar(stmt.with_only_columns(PurchaseOrder.id))
    if po_id is None:
        return None
    lock_skus(db, po_sku_ids(db, po_id))
    return lock_purchase_order(db, po_id)


def receipt_link_count(db: Session, receipt_id: int) -> int:
    """Detect receipts claimed by multiple purchase-order lines."""
    return (
        db.scalar(
            select(func.count())
            .select_from(PurchaseOrderLine)
            .where(PurchaseOrderLine.receipt_id == receipt_id)
        )
        or 0
    )


def persisted_movements(db: Session, receipt_id: int) -> list[InventoryTransaction]:
    """Read inventory postings for this receipt, even if SKU or site differs."""
    return list(
        db.scalars(
            select(InventoryTransaction).where(
                InventoryTransaction.reference_type == "receipt",
                InventoryTransaction.reference_id == receipt_id,
                InventoryTransaction.tx_type == InventoryTxType.RECEIPT,
            )
        )
    )


def posted_receipt_quantities(db: Session, receipt_id: int) -> list[int]:
    """Read receipt event quantities; unrelated lifecycle events are not physical credits."""
    return list(
        db.scalars(
            select(ReceiptEvent.quantity_received).where(
                is_receiving_event(), ReceiptEvent.receipt_id == receipt_id
            )
        )
    )
