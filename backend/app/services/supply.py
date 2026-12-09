from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import User
from app.core.clock import now_utc
from app.core.errors import ConflictError, NotFoundError
from app.models.orders import Allocation, LinePlan
from app.models.supply import InventoryTxType, Receipt, ReceiptStatus
from app.repositories.catalog import LocationRepository, SkuRepository
from app.repositories.supply import InventoryRepository, ReceiptRepository, lock_skus
from app.schemas.supply import (
    ReceiptBulkCreate,
    ReceiptCreate,
    ReceiptTransitionRequest,
    ReceiptUpdate,
)
from app.services.audit import record_audit
from app.services.exceptions import flag_canceled_receipt_exceptions
from app.services.planning import recompute_skus


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class SupplyService:
    """Business logic for inventory balances, ledger, and inbound receipts."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.inv_repo = InventoryRepository(db)
        self.rec_repo = ReceiptRepository(db)
        self.sku_repo = SkuRepository(db)
        self.loc_repo = LocationRepository(db)

    def list_receipts(
        self, sku_id: int | None = None, status: ReceiptStatus | None = None
    ) -> list[Receipt]:
        return self.rec_repo.list_all(sku_id=sku_id, status=status)

    def get_receipt(self, receipt_id: int) -> Receipt:
        receipt = self.rec_repo.get_by_id(receipt_id)
        if not receipt:
            raise NotFoundError(f"Receipt {receipt_id} not found")
        return receipt

    def create_receipt(self, data: ReceiptCreate, user: User) -> Receipt:
        """Create a PLANNED inbound receipt under per-SKU lock."""
        if not self.sku_repo.get_by_id(data.sku_id):
            raise NotFoundError(f"SKU {data.sku_id} not found")
        if not self.loc_repo.get_by_id(data.location_id):
            raise NotFoundError(f"Location {data.location_id} not found")
        if self.rec_repo.get_by_code(data.receipt_code) is not None:
            raise ConflictError(f"Receipt '{data.receipt_code}' already exists")

        lock_skus(self.db, [data.sku_id])
        receipt = self.rec_repo.create(
            receipt_code=data.receipt_code,
            sku_id=data.sku_id,
            location_id=data.location_id,
            quantity=data.quantity,
            expected_arrival_time=data.expected_arrival_time,
        )
        record_audit(
            self.db,
            user=user,
            action="RECEIPT_CREATE",
            entity_type="receipt",
            entity_id=receipt.id,
            after_json={"receipt_code": receipt.receipt_code, "quantity": receipt.quantity},
        )
        recompute_skus(self.db, [data.sku_id])
        return receipt

    def bulk_create_receipts(self, data: ReceiptBulkCreate, user: User) -> list[int]:
        """Create multiple PLANNED receipts atomically in one transaction with one recompute."""
        try:
            for item in data.receipts:
                if not self.sku_repo.get_by_id(item.sku_id):
                    raise NotFoundError(f"SKU {item.sku_id} not found")
                if not self.loc_repo.get_by_id(item.location_id):
                    raise NotFoundError(f"Location {item.location_id} not found")
                if self.rec_repo.get_by_code(item.receipt_code) is not None:
                    raise ConflictError(f"Receipt '{item.receipt_code}' already exists")

            sku_ids = sorted({item.sku_id for item in data.receipts})
            lock_skus(self.db, sku_ids)
            created_ids: list[int] = []
            for item in data.receipts:
                rec = self.rec_repo.create(
                    receipt_code=item.receipt_code,
                    sku_id=item.sku_id,
                    location_id=item.location_id,
                    quantity=item.quantity,
                    expected_arrival_time=item.expected_arrival_time,
                )
                record_audit(
                    self.db,
                    user=user,
                    action="RECEIPT_CREATE",
                    entity_type="receipt",
                    entity_id=rec.id,
                    after_json={"receipt_code": rec.receipt_code, "quantity": rec.quantity},
                )
                created_ids.append(rec.id)
            recompute_skus(self.db, sku_ids)
            return created_ids
        except Exception:
            self.db.rollback()
            raise

    def update_receipt(self, receipt_id: int, data: ReceiptUpdate, user: User) -> Receipt:
        """Edit expected_arrival_time or quantity on a PLANNED/IN_TRANSIT receipt."""
        receipt = self.get_receipt(receipt_id)
        lock_skus(self.db, [receipt.sku_id])
        # Locking read after sku_locks sees latest committed state.
        receipt = (
            self.db.scalar(
                select(Receipt)
                .where(Receipt.id == receipt_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            or receipt
        )
        if receipt.status in (ReceiptStatus.RECEIVED, ReceiptStatus.CANCELED):
            raise ConflictError(f"Cannot edit receipt in {receipt.status.value} status")
        if receipt.version != data.version:
            raise ConflictError(
                "Receipt version mismatch — review the latest version",
                details={"current_version": receipt.version},
            )
        before = {
            "quantity": receipt.quantity,
            "expected_arrival_time": receipt.expected_arrival_time.isoformat(),
        }
        if data.expected_arrival_time is not None:
            receipt.expected_arrival_time = data.expected_arrival_time
        if data.quantity is not None:
            receipt.quantity = data.quantity
        receipt.version += 1
        record_audit(
            self.db,
            user=user,
            action="RECEIPT_UPDATE",
            entity_type="receipt",
            entity_id=receipt.id,
            before_json=before,
            after_json={
                "quantity": receipt.quantity,
                "expected_arrival_time": receipt.expected_arrival_time.isoformat(),
            },
            reason=data.reason,
        )
        recompute_skus(self.db, [receipt.sku_id])
        return receipt

    def ship_in_transit(
        self, receipt_id: int, data: ReceiptTransitionRequest, user: User
    ) -> Receipt:
        """Transition a receipt from PLANNED to IN_TRANSIT."""
        receipt = self.get_receipt(receipt_id)
        lock_skus(self.db, [receipt.sku_id])
        # Locking read after sku_locks sees latest committed state.
        receipt = (
            self.db.scalar(
                select(Receipt)
                .where(Receipt.id == receipt_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            or receipt
        )
        if receipt.status != ReceiptStatus.PLANNED:
            raise ConflictError(f"Cannot mark receipt IN_TRANSIT from {receipt.status.value}")
        if receipt.version != data.version:
            raise ConflictError(
                "Receipt version mismatch — review the latest version",
                details={"current_version": receipt.version},
            )
        receipt.status = ReceiptStatus.IN_TRANSIT
        receipt.version += 1
        record_audit(
            self.db,
            user=user,
            action="RECEIPT_IN_TRANSIT",
            entity_type="receipt",
            entity_id=receipt.id,
            before_json={"status": "PLANNED"},
            after_json={"status": "IN_TRANSIT"},
            reason=data.reason,
        )
        return receipt

    def receive_receipt(
        self, receipt_id: int, data: ReceiptTransitionRequest, user: User
    ) -> Receipt:
        """Idempotently receive a receipt and increase on-hand inventory."""
        receipt = self.get_receipt(receipt_id)
        lock_skus(self.db, [receipt.sku_id])
        # Locking read after sku_locks sees latest committed state.
        receipt = (
            self.db.scalar(
                select(Receipt)
                .where(Receipt.id == receipt_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            or receipt
        )

        # Idempotent by design: already RECEIVED returns 200 before version/other checks.
        if receipt.status == ReceiptStatus.RECEIVED:
            return receipt

        if receipt.status == ReceiptStatus.CANCELED:
            raise ConflictError("Cannot receive a CANCELED receipt")
        if receipt.version != data.version:
            raise ConflictError(
                "Receipt version mismatch — review the latest version",
                details={"current_version": receipt.version},
            )

        now = now_utc()
        before_status = receipt.status.value
        receipt.status = ReceiptStatus.RECEIVED
        receipt.received_at = now
        receipt.version += 1

        self.rec_repo.add_receive_event(receipt.id, receipt.quantity, user.username)

        bal = self.inv_repo.get_balance(receipt.sku_id, receipt.location_id)
        if bal is None:
            bal = self.inv_repo.create_balance(
                receipt.sku_id, receipt.location_id, receipt.quantity
            )
        else:
            bal.on_hand_qty += receipt.quantity
            bal.version += 1

        self.inv_repo.add_transaction(
            sku_id=receipt.sku_id,
            location_id=receipt.location_id,
            delta_qty=receipt.quantity,
            balance_after=bal.on_hand_qty,
            tx_type=InventoryTxType.RECEIPT,
            reference_type="receipt",
            reference_id=receipt.id,
            reason=data.reason or f"Received {receipt.receipt_code}",
            actor=user.username,
        )
        record_audit(
            self.db,
            user=user,
            action="RECEIPT_RECEIVE",
            entity_type="receipt",
            entity_id=receipt.id,
            before_json={"status": before_status},
            after_json={"status": "RECEIVED", "on_hand_qty": bal.on_hand_qty},
            reason=data.reason,
        )
        recompute_skus(self.db, [receipt.sku_id])
        return receipt

    def cancel_receipt(
        self, receipt_id: int, data: ReceiptTransitionRequest, user: User
    ) -> Receipt:
        """Cancel a PLANNED or IN_TRANSIT receipt."""
        receipt = self.get_receipt(receipt_id)
        lock_skus(self.db, [receipt.sku_id])
        # Locking read after sku_locks sees latest committed state.
        receipt = (
            self.db.scalar(
                select(Receipt)
                .where(Receipt.id == receipt_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            or receipt
        )
        if receipt.status in (ReceiptStatus.RECEIVED, ReceiptStatus.CANCELED):
            raise ConflictError(f"Cannot cancel receipt in {receipt.status.value} status")
        if receipt.version != data.version:
            raise ConflictError(
                "Receipt version mismatch — review the latest version",
                details={"current_version": receipt.version},
            )
        before_status = receipt.status.value
        # Collect lines relying on this receipt before recompute
        affected_rows = self.db.execute(
            select(Allocation.order_line_id, LinePlan.backordered_qty, LinePlan.promised_ship_date)
            .join(LinePlan, LinePlan.order_line_id == Allocation.order_line_id)
            .where(Allocation.receipt_id == receipt.id)
        ).all()
        before_plans = {lid: (bo, pdate) for lid, bo, pdate in affected_rows}

        receipt.status = ReceiptStatus.CANCELED
        receipt.canceled_at = now_utc()
        receipt.version += 1
        record_audit(
            self.db,
            user=user,
            action="RECEIPT_CANCEL",
            entity_type="receipt",
            entity_id=receipt.id,
            before_json={"status": before_status},
            after_json={"status": "CANCELED"},
            reason=data.reason,
        )
        recompute_skus(self.db, [receipt.sku_id])
        flag_canceled_receipt_exceptions(self.db, before_plans, receipt.sku_id)
        return receipt
