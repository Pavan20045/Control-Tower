from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.procurement import PurchaseOrder, PurchaseOrderLine
from app.models.supply import Receipt


def po_ids_for_receipt(db: Session, receipt_id: int) -> list[int]:
    """Read purchase order bindings, including any conflicting historical duplicates."""
    stmt = select(PurchaseOrderLine.purchase_order_id).where(
        PurchaseOrderLine.receipt_id == receipt_id
    )
    return list(db.scalars(stmt.limit(2)))


def po_sku_ids(db: Session, po_id: int) -> list[int]:
    """Return all SKU keys needed for the purchase order write lock."""
    return list(
        db.scalars(
            select(PurchaseOrderLine.sku_id).where(PurchaseOrderLine.purchase_order_id == po_id)
        )
    )


def lock_purchase_order(db: Session, po_id: int) -> PurchaseOrder | None:
    """Read fresh order and lines after acquiring the relevant SKU locks."""
    return db.scalar(
        select(PurchaseOrder)
        .where(PurchaseOrder.id == po_id)
        .options(selectinload(PurchaseOrder.lines))
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def read_linked_receipts(db: Session, po: PurchaseOrder) -> dict[int, Receipt]:
    """Read all receipts for a locked PO under its complete SKU lock set."""
    ids = [line.receipt_id for line in po.lines if line.receipt_id is not None]
    if not ids:
        return {}
    return {
        receipt.id: receipt
        for receipt in db.scalars(
            select(Receipt).where(Receipt.id.in_(ids)).execution_options(populate_existing=True)
        )
    }
