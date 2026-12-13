"""Use synthetic receipts and a chronological, independently balanced archive ledger."""

from datetime import date, datetime

from sqlalchemy.orm import Session

from app.models.supply import (
    InventoryTransaction,
    InventoryTxType,
    Receipt,
    ReceiptEvent,
    ReceiptStatus,
)
from app.services.audit import record_audit
from scripts.seed_history_orders import HISTORY_ACTOR, HISTORY_REASON, Dispatch, history_time

Pair = tuple[int, int]
HISTORY_RECEIPT_PREFIX = "HIST-DEMO-R-"


class ArchiveLedger:
    """Local-only ledger slice settling to zero independently of present stock."""

    def __init__(self, db: Session, day: date) -> None:
        self.db = db
        self.day = day
        self.balances: dict[Pair, int] = {}

    def _post(
        self,
        pair: Pair,
        delta: int,
        tx_type: InventoryTxType,
        ref_id: int,
        stamp: datetime,
    ) -> None:
        balance = self.balances.get(pair, 0) + delta
        if balance < 0:
            raise ValueError("Synthetic shipment would draw stock outside its historical batch")
        self.balances[pair] = balance
        self.db.add(
            InventoryTransaction(
                sku_id=pair[0],
                location_id=pair[1],
                delta_qty=delta,
                balance_after=balance,
                tx_type=tx_type,
                reference_type="receipt" if tx_type == InventoryTxType.RECEIPT else "order",
                reference_id=ref_id,
                reason=HISTORY_REASON,
                actor=HISTORY_ACTOR.username,
                created_at=stamp,
            )
        )

    def receive(self, pair: Pair, sku_code: str, location_code: str, quantity: int) -> None:
        """Receive that day's planned historical dispatch quantities before any order ships."""
        created = history_time(self.day, 7)
        arrived = history_time(self.day, 8)
        receipt = Receipt(
            receipt_code=f"{HISTORY_RECEIPT_PREFIX}{self.day:%Y%m%d}-{location_code}-{sku_code}",
            sku_id=pair[0],
            location_id=pair[1],
            quantity=quantity,
            received_qty=quantity,
            expected_arrival_time=arrived,
            original_expected_arrival_time=arrived,
            status=ReceiptStatus.RECEIVED,
            received_at=arrived,
            version=2,
            created_at=created,
            updated_at=arrived,
        )
        self.db.add(receipt)
        self.db.flush()
        self.db.add(
            ReceiptEvent(
                receipt_id=receipt.id,
                event_type="RECEIVED",
                quantity_received=quantity,
                actor=HISTORY_ACTOR.username,
                created_at=arrived,
            )
        )
        self._post(pair, quantity, InventoryTxType.RECEIPT, receipt.id, arrived)
        record_audit(
            self.db,
            HISTORY_ACTOR,
            "RECEIPT_CREATE",
            "receipt",
            receipt.id,
            after_json={
                "receipt_code": receipt.receipt_code,
                "status": ReceiptStatus.PLANNED.value,
            },
            reason=HISTORY_REASON,
            occurred_at=created,
        )
        record_audit(
            self.db,
            HISTORY_ACTOR,
            "RECEIPT_RECEIVE",
            "receipt",
            receipt.id,
            before_json={"status": ReceiptStatus.PLANNED.value},
            after_json={"status": ReceiptStatus.RECEIVED.value, "on_hand_qty": self.balances[pair]},
            reason=HISTORY_REASON,
            occurred_at=arrived,
        )

    def ship(self, order_id: int, dispatch: Dispatch) -> None:
        """Deduct each actual shipment once from the independently funded archive stock."""
        self._post(
            (dispatch.sku.id, dispatch.location.id),
            -dispatch.qty,
            InventoryTxType.SHIPMENT,
            order_id,
            history_time(self.day, 15),
        )

    def verify_closed(self) -> None:
        """Refuse to leave residual synthetic stock in the archive ledger."""
        if any(self.balances.values()):
            raise ValueError("Historical inventory ledger did not close to zero")
