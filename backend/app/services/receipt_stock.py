from app.core.auth import User
from app.core.errors import ConflictError
from app.models.supply import InventoryTxType, Receipt
from app.repositories.supply import InventoryRepository


def check_receipt_version(receipt: Receipt, version: int) -> None:
    """Require the version read by the operator before a receipt mutation."""
    if receipt.version != version:
        raise ConflictError(
            "Receipt version mismatch — review the latest version",
            details={"current_version": receipt.version},
        )


def receive_stock(
    inventory: InventoryRepository, receipt: Receipt, qty: int, reason: str | None, user: User
) -> int:
    """Credit the increment and append to the physical inventory ledger under SKU lock."""
    balance = inventory.get_balance(receipt.sku_id, receipt.location_id)
    if balance is None:
        balance = inventory.create_balance(receipt.sku_id, receipt.location_id, qty)
    else:
        balance.on_hand_qty += qty
        balance.version += 1
    inventory.add_transaction(
        sku_id=receipt.sku_id,
        location_id=receipt.location_id,
        delta_qty=qty,
        balance_after=balance.on_hand_qty,
        tx_type=InventoryTxType.RECEIPT,
        reference_type="receipt",
        reference_id=receipt.id,
        reason=reason or f"Received {receipt.receipt_code}",
        actor=user.username,
    )
    return balance.on_hand_qty
