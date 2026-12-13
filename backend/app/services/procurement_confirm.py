from sqlalchemy.orm import Session

from app.core.auth import User
from app.core.errors import ConflictError, UnprocessableError
from app.models.procurement import PurchaseOrder, PurchaseOrderLine
from app.schemas.procurement import PurchaseOrderLineConfirmation, PurchaseOrderTransitionRequest
from app.schemas.supply import ReceiptBulkCreate, ReceiptCreate
from app.services.supply import SupplyService


def confirm_receipts(
    db: Session, po: PurchaseOrder, data: PurchaseOrderTransitionRequest, user: User
) -> list[dict[str, int | str]]:
    """Create exactly one linked receipt per confirmed purchase line."""
    lines = sorted(po.lines, key=lambda item: item.id)
    if any(line.receipt_id is not None for line in lines):
        raise ConflictError("Purchase order already has linked receipts")
    overrides = _confirmation_by_line(lines, data)
    details: list[int] = []
    for line in lines:
        confirmation = overrides.get(line.id)
        quantity = confirmation.confirmed_qty if confirmation else data.confirmed_qty
        if data.confirmed_qty is not None:  # Preserve legacy scalar API semantics.
            line.ordered_qty = data.confirmed_qty
        confirmed_qty = quantity if quantity is not None else line.ordered_qty
        line.confirmed_qty = confirmed_qty
        if confirmation is not None:
            line.expected_arrival_time = confirmation.expected_arrival_time
        elif data.expected_arrival_time is not None:
            line.expected_arrival_time = data.expected_arrival_time
        details.append(confirmed_qty)
    kwargs = [
        ReceiptCreate(
            receipt_code=f"{po.po_number}-L{index}",
            sku_id=line.sku_id,
            location_id=line.location_id,
            quantity=qty,
            expected_arrival_time=line.expected_arrival_time,
        )
        for index, (line, qty) in enumerate(zip(lines, details, strict=True), start=1)
    ]
    receipt_ids = SupplyService(db).bulk_create_receipts(ReceiptBulkCreate(receipts=kwargs), user)
    result: list[dict[str, int | str]] = []
    for line, qty, receipt_id in zip(lines, details, receipt_ids, strict=True):
        line.receipt_id = receipt_id
        result.append(
            {
                "line_id": line.id,
                "ordered_qty": line.ordered_qty,
                "confirmed_qty": qty,
                "expected_arrival_time": line.expected_arrival_time.isoformat(),
                "receipt_id": receipt_id,
            }
        )
    return result


def _confirmation_by_line(
    lines: list[PurchaseOrderLine], data: PurchaseOrderTransitionRequest
) -> dict[int, PurchaseOrderLineConfirmation]:
    has_global_override = data.confirmed_qty is not None or data.expected_arrival_time is not None
    if data.lines is None:
        if has_global_override and len(lines) != 1:
            raise UnprocessableError("Supply confirmation quantities and ETAs for each line")
        return {}
    if has_global_override:
        raise UnprocessableError("Use per-line or single-line confirmation fields, not both")
    indexed = {item.line_id: item for item in data.lines}
    if len(indexed) != len(data.lines) or indexed.keys() != {line.id for line in lines}:
        raise UnprocessableError("Provide exactly one confirmation for every purchase order line")
    return indexed
