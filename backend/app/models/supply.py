from datetime import datetime
from enum import Enum

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy import (
    Enum as SqlEnum,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class InventoryTxType(str, Enum):
    ADJUSTMENT = "ADJUSTMENT"
    RECEIPT = "RECEIPT"
    SHIPMENT = "SHIPMENT"


class ReceiptStatus(str, Enum):
    PLANNED = "PLANNED"
    IN_TRANSIT = "IN_TRANSIT"
    RECEIVED = "RECEIVED"
    CANCELED = "CANCELED"


class InventoryBalance(Base):
    """Current on-hand inventory per (sku_id, location_id)."""

    __tablename__ = "inventory_balances"
    __table_args__ = (
        UniqueConstraint("sku_id", "location_id", name="uq_balance_sku_loc"),
        Index("idx_balance_sku", "sku_id"),
        Index("idx_balance_loc", "location_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sku_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("skus.id", ondelete="CASCADE"), nullable=False
    )
    location_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("locations.id", ondelete="CASCADE"), nullable=False
    )
    on_hand_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class InventoryTransaction(Base):
    """Append-only inventory ledger."""

    __tablename__ = "inventory_transactions"
    __table_args__ = (Index("idx_inv_tx_sku_loc_time", "sku_id", "location_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sku_id: Mapped[int] = mapped_column(Integer, ForeignKey("skus.id"), nullable=False)
    location_id: Mapped[int] = mapped_column(Integer, ForeignKey("locations.id"), nullable=False)
    delta_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)
    tx_type: Mapped[InventoryTxType] = mapped_column(
        SqlEnum(InventoryTxType, name="inventory_tx_type"), nullable=False
    )
    reference_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reference_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    actor: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class Receipt(Base):
    """Inbound supply receipt (purchase order / transfer arrival)."""

    __tablename__ = "receipts"
    __table_args__ = (
        Index("idx_receipts_sku_status_eta", "sku_id", "status", "expected_arrival_time"),
        Index("idx_receipts_eta", "expected_arrival_time"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    receipt_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    sku_id: Mapped[int] = mapped_column(Integer, ForeignKey("skus.id"), nullable=False)
    location_id: Mapped[int] = mapped_column(Integer, ForeignKey("locations.id"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    expected_arrival_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    original_expected_arrival_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    status: Mapped[ReceiptStatus] = mapped_column(
        SqlEnum(ReceiptStatus, name="receipt_status"),
        nullable=False,
        default=ReceiptStatus.PLANNED,
    )
    received_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class ReceiptEvent(Base):
    """Idempotency guard for receipt receiving."""

    __tablename__ = "receipt_events"
    __table_args__ = (UniqueConstraint("receipt_id", "event_type", name="uq_receipt_event"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    receipt_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("receipts.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    quantity_received: Mapped[int] = mapped_column(Integer, nullable=False)
    actor: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
