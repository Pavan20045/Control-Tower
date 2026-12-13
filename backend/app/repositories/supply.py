from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.db_identifiers import identifier_matches
from app.models.catalog import SkuLock
from app.models.supply import (
    InventoryBalance,
    InventoryTransaction,
    InventoryTxType,
    Receipt,
    ReceiptEvent,
    ReceiptStatus,
)


def lock_skus(db: Session, sku_ids: list[int]) -> None:
    """Acquire SELECT ... FOR UPDATE on sku_locks in ascending sku_id order to prevent deadlocks."""
    locked: set[int] = db.info.setdefault("locked_skus", set())
    for sku_id in sorted(set(sku_ids)):
        db.execute(select(SkuLock).where(SkuLock.sku_id == sku_id).with_for_update())
        locked.add(sku_id)


class InventoryRepository:
    """Database access for inventory balances and transactions."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def list_balances(
        self, sku_id: int | None = None, location_id: int | None = None
    ) -> list[InventoryBalance]:
        stmt = select(InventoryBalance)
        if sku_id is not None:
            stmt = stmt.where(InventoryBalance.sku_id == sku_id)
        if location_id is not None:
            stmt = stmt.where(InventoryBalance.location_id == location_id)
        return list(self.db.scalars(stmt.order_by(InventoryBalance.id.asc())))

    def get_balance(self, sku_id: int, location_id: int) -> InventoryBalance | None:
        return self.db.scalar(
            select(InventoryBalance).where(
                InventoryBalance.sku_id == sku_id,
                InventoryBalance.location_id == location_id,
            )
        )

    def create_balance(self, sku_id: int, location_id: int, on_hand_qty: int) -> InventoryBalance:
        bal = InventoryBalance(sku_id=sku_id, location_id=location_id, on_hand_qty=on_hand_qty)
        self.db.add(bal)
        self.db.flush()
        return bal

    def add_transaction(
        self,
        sku_id: int,
        location_id: int,
        delta_qty: int,
        balance_after: int,
        tx_type: InventoryTxType,
        reason: str,
        actor: str,
        reference_type: str | None = None,
        reference_id: int | None = None,
    ) -> InventoryTransaction:
        tx = InventoryTransaction(
            sku_id=sku_id,
            location_id=location_id,
            delta_qty=delta_qty,
            balance_after=balance_after,
            tx_type=tx_type,
            reference_type=reference_type,
            reference_id=reference_id,
            reason=reason,
            actor=actor,
        )
        self.db.add(tx)
        self.db.flush()
        return tx


class ReceiptRepository:
    """Database access for inbound receipts and receipt events."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def list_all(
        self, sku_id: int | None = None, status: ReceiptStatus | None = None
    ) -> list[Receipt]:
        stmt = select(Receipt).options(selectinload(Receipt.procurement_lines))
        if sku_id is not None:
            stmt = stmt.where(Receipt.sku_id == sku_id)
        if status is not None:
            stmt = stmt.where(Receipt.status == status)
        return list(self.db.scalars(stmt.order_by(Receipt.expected_arrival_time.asc())))

    def get_by_id(self, receipt_id: int) -> Receipt | None:
        return self.db.get(Receipt, receipt_id)

    def get_by_id_for_update(self, receipt_id: int) -> Receipt | None:
        return self.db.scalar(
            select(Receipt)
            .where(Receipt.id == receipt_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    def get_by_code(self, receipt_code: str) -> Receipt | None:
        return self.db.scalar(
            select(Receipt).where(identifier_matches(self.db, Receipt.receipt_code, receipt_code))
        )

    def create(
        self,
        receipt_code: str,
        sku_id: int,
        location_id: int,
        quantity: int,
        expected_arrival_time: datetime,
    ) -> Receipt:
        receipt = Receipt(
            receipt_code=receipt_code,
            sku_id=sku_id,
            location_id=location_id,
            quantity=quantity,
            expected_arrival_time=expected_arrival_time,
            original_expected_arrival_time=expected_arrival_time,
            status=ReceiptStatus.PLANNED,
        )
        self.db.add(receipt)
        self.db.flush()
        return receipt

    def add_receive_event(
        self, receipt: Receipt, quantity_received: int, actor: str
    ) -> ReceiptEvent:
        event = ReceiptEvent(
            receipt_id=receipt.id,
            event_type=(
                "RECEIVED"
                if receipt.status == ReceiptStatus.RECEIVED
                else f"PARTIAL_{receipt.version}"
            ),
            quantity_received=quantity_received,
            actor=actor,
        )
        self.db.add(event)
        self.db.flush()
        return event
