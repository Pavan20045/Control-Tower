from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import User
from app.core.clock import now_utc
from app.core.errors import ConflictError, NotFoundError, UnprocessableError
from app.models.orders import Allocation, LinePlan
from app.models.procurement import PurchaseOrderStatus
from app.models.supply import Receipt, ReceiptStatus
from app.repositories.catalog import LocationRepository, SkuRepository
from app.repositories.supply import InventoryRepository, ReceiptRepository, lock_skus
from app.schemas.supply import (
    ReceiptBulkCreate,
    ReceiptCreate,
    ReceiptReceiveRequest,
    ReceiptTransitionRequest,
    ReceiptUpdate,
)
from app.services.audit import record_audit
from app.services.exceptions import flag_canceled_receipt_exceptions
from app.services.planning import recompute_skus
from app.services.procurement_receiving import (
    assert_po_receipts_consistent,
    lock_receipt_scope,
    record_po_receiving,
    update_po_eta,
    update_po_transit,
)
from app.services.receipt_stock import check_receipt_version as _check_version
from app.services.receipt_stock import receive_stock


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
        locked = lock_receipt_scope(self.db, receipt_id)
        receipt = locked.receipt
        if receipt.status in (ReceiptStatus.RECEIVED, ReceiptStatus.CANCELED):
            raise ConflictError(f"Cannot edit receipt in {receipt.status.value} status")
        _check_version(receipt, data.version)
        if data.quantity is not None and data.quantity != receipt.quantity:
            if locked.po is not None:
                raise ConflictError("Manage confirmed quantities through the linked purchase order")
            if receipt.received_qty >= data.quantity:
                raise UnprocessableError("New quantity must exceed quantity already received")
        before = {
            "quantity": receipt.quantity,
            "expected_arrival_time": receipt.expected_arrival_time.isoformat(),
        }
        if (
            data.expected_arrival_time is not None
            and data.expected_arrival_time != receipt.expected_arrival_time
        ):
            prior_eta = receipt.expected_arrival_time
            receipt.expected_arrival_time = data.expected_arrival_time
            if locked.po is not None:
                update_po_eta(self.db, locked.po, receipt, prior_eta, user, data.reason)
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
        locked = lock_receipt_scope(self.db, receipt_id)
        receipt = locked.receipt
        if receipt.status != ReceiptStatus.PLANNED:
            raise ConflictError(f"Cannot mark receipt IN_TRANSIT from {receipt.status.value}")
        _check_version(receipt, data.version)
        if locked.po is not None:
            assert_po_receipts_consistent(self.db, locked.po)
            update_po_transit(self.db, locked.po, receipt, user)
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

    def receive_receipt(self, receipt_id: int, data: ReceiptReceiveRequest, user: User) -> Receipt:
        """Post the physical increment, reconcile the PO, and replan atomically."""
        locked = lock_receipt_scope(self.db, receipt_id)
        receipt = locked.receipt
        po = locked.po
        if receipt.status == ReceiptStatus.CANCELED:
            raise ConflictError("Cannot receive a CANCELED receipt")
        if receipt.status == ReceiptStatus.RECEIVED:
            if data.quantity is None and po is None:
                # Legacy unlinked receive-all calls were no-ops once complete.
                return receipt
            raise ConflictError("Receipt is already fully received")
        _check_version(receipt, data.version)
        if po is not None:
            assert_po_receipts_consistent(self.db, po)
            if po.status not in (
                PurchaseOrderStatus.SUPPLIER_CONFIRMED,
                PurchaseOrderStatus.IN_TRANSIT,
                PurchaseOrderStatus.PARTIALLY_RECEIVED,
            ):
                raise ConflictError(f"Cannot receive for a {po.status.value} purchase order")
        quantity = data.quantity if data.quantity is not None else receipt.remaining_qty
        if not 0 < quantity <= receipt.remaining_qty:
            raise UnprocessableError("Receiving quantity exceeds the outstanding receipt quantity")
        self._apply_receipt(receipt, quantity, data.reason, user)
        if po is not None:
            record_po_receiving(self.db, po, receipt, user, data.reason)
        recompute_skus(self.db, [receipt.sku_id])
        return receipt

    def _apply_receipt(
        self, receipt: Receipt, quantity: int, reason: str | None, user: User
    ) -> None:
        before = {
            "status": receipt.status.value,
            "received_qty": receipt.received_qty,
            "remaining_qty": receipt.remaining_qty,
        }
        receipt.received_qty += quantity
        receipt.version += 1
        if receipt.unreceived_qty == 0:
            receipt.status = ReceiptStatus.RECEIVED
            receipt.received_at = now_utc()
        else:
            receipt.status = ReceiptStatus.IN_TRANSIT
        self.rec_repo.add_receive_event(receipt, quantity, user.username)
        balance = receive_stock(self.inv_repo, receipt, quantity, reason, user)
        record_audit(
            self.db,
            user=user,
            action="RECEIPT_RECEIVE",
            entity_type="receipt",
            entity_id=receipt.id,
            before_json=before,
            reason=reason,
            after_json={
                "receipt_code": receipt.receipt_code,
                "status": receipt.status.value,
                "received_delta": quantity,
                "received_qty": receipt.received_qty,
                "remaining_qty": receipt.remaining_qty,
                "on_hand_qty": balance,
            },
        )

    def cancel_receipt(
        self,
        receipt_id: int,
        data: ReceiptTransitionRequest,
        user: User,
        *,
        purchase_order_id: int | None = None,
    ) -> Receipt:
        """Cancel an open remainder without reversing physical stock."""
        locked = lock_receipt_scope(self.db, receipt_id)
        receipt = locked.receipt
        if receipt.status in (ReceiptStatus.RECEIVED, ReceiptStatus.CANCELED):
            raise ConflictError(f"Cannot cancel receipt in {receipt.status.value} status")
        if locked.po is not None and purchase_order_id != locked.po.id:
            raise ConflictError("Cancel this linked receipt from its purchase order")
        _check_version(receipt, data.version)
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
            after_json={
                "status": "CANCELED",
                "received_qty": receipt.received_qty,
                "canceled_qty": receipt.unreceived_qty,
                "remaining_qty": 0,
            },
            reason=data.reason,
        )
        recompute_skus(self.db, [receipt.sku_id])
        flag_canceled_receipt_exceptions(self.db, before_plans, receipt)
        return receipt
