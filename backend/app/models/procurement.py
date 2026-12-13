import enum
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.clock import now_utc
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.supply import Receipt


class PurchaseOrderStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    APPROVED = "APPROVED"
    ORDERED = "ORDERED"
    SUPPLIER_CONFIRMED = "SUPPLIER_CONFIRMED"
    IN_TRANSIT = "IN_TRANSIT"
    PARTIALLY_RECEIVED = "PARTIALLY_RECEIVED"
    RECEIVED = "RECEIVED"
    CANCELED = "CANCELED"


class Supplier(Base):
    __tablename__ = "suppliers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=now_utc, onupdate=now_utc
    )

    sku_links: Mapped[list["SupplierSku"]] = relationship(
        back_populates="supplier", cascade="all, delete-orphan"
    )


class SupplierSku(Base):
    __tablename__ = "supplier_skus"
    __table_args__ = (UniqueConstraint("supplier_id", "sku_id", name="uq_supplier_sku"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    supplier_id: Mapped[int] = mapped_column(
        ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sku_id: Mapped[int] = mapped_column(ForeignKey("skus.id"), nullable=False, index=True)
    lead_time_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    supplier: Mapped[Supplier] = relationship(back_populates="sku_links")


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    po_number: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), nullable=False, index=True)
    status: Mapped[PurchaseOrderStatus] = mapped_column(
        Enum(PurchaseOrderStatus), nullable=False, default=PurchaseOrderStatus.DRAFT, index=True
    )
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    cancellation_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=now_utc, onupdate=now_utc
    )

    lines: Mapped[list["PurchaseOrderLine"]] = relationship(
        back_populates="purchase_order", cascade="all, delete-orphan"
    )


class PurchaseOrderLine(Base):
    __tablename__ = "purchase_order_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    purchase_order_id: Mapped[int] = mapped_column(
        ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sku_id: Mapped[int] = mapped_column(ForeignKey("skus.id"), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), nullable=False, index=True)
    ordered_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    confirmed_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    received_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expected_arrival_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False
    )
    receipt_id: Mapped[int | None] = mapped_column(
        ForeignKey("receipts.id"), nullable=True, index=True
    )

    purchase_order: Mapped[PurchaseOrder] = relationship(back_populates="lines")
    receipt: Mapped["Receipt | None"] = relationship("Receipt", viewonly=True)

    @property
    def effective_expected_arrival_time(self) -> datetime:
        return self.receipt.expected_arrival_time if self.receipt else self.expected_arrival_time

    @property
    def remaining_qty(self) -> int:
        if self.purchase_order.status == PurchaseOrderStatus.CANCELED:
            return 0
        return max(0, (self.confirmed_qty or self.ordered_qty) - self.received_qty)
