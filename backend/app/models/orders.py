from datetime import date, datetime
from enum import Enum

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy import (
    Enum as SqlEnum,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.clock import now_utc
from app.core.database import Base
from app.engine.types import SourceType


class Priority(str, Enum):
    HIGH = "HIGH"
    MED = "MED"
    LOW = "LOW"


class OrderStatus(str, Enum):
    DRAFT = "DRAFT"
    CONFIRMED = "CONFIRMED"
    FULFILLING = "FULFILLING"
    PARTIALLY_SHIPPED = "PARTIALLY_SHIPPED"
    SHIPPED = "SHIPPED"
    CANCELED = "CANCELED"


ACTIVE_ORDER_STATUSES = (
    OrderStatus.CONFIRMED,
    OrderStatus.FULFILLING,
    OrderStatus.PARTIALLY_SHIPPED,
)


class Order(Base):
    """Customer order header."""

    __tablename__ = "orders"
    __table_args__ = (
        Index("idx_orders_status_priority", "status", "priority", "confirmed_at"),
        Index("idx_orders_created", "created_at"),
        Index("idx_orders_customer", "customer_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    customer_name: Mapped[str] = mapped_column(String(255), nullable=False)
    priority: Mapped[Priority] = mapped_column(
        SqlEnum(Priority, name="order_priority"), nullable=False
    )
    status: Mapped[OrderStatus] = mapped_column(
        SqlEnum(OrderStatus, name="order_status"), nullable=False, default=OrderStatus.DRAFT
    )
    requested_ship_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    preferred_location_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("locations.id"), nullable=True
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class OrderLine(Base):
    """Customer order line item."""

    __tablename__ = "order_lines"
    __table_args__ = (
        Index("idx_order_lines_order", "order_id"),
        Index("idx_order_lines_sku", "sku_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False
    )
    sku_id: Mapped[int] = mapped_column(Integer, ForeignKey("skus.id"), nullable=False)
    requested_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    shipped_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    preferred_location_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("locations.id"), nullable=True
    )
    manual_promised_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    manual_override_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class LinePlan(Base):
    """Derived promise summary per active order line, replaced atomically per SKU."""

    __tablename__ = "line_plans"
    __table_args__ = (
        Index("idx_line_plans_sku", "sku_id"),
        Index("idx_line_plans_promised", "promised_ship_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False
    )
    order_line_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("order_lines.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    sku_id: Mapped[int] = mapped_column(Integer, ForeignKey("skus.id"), nullable=False)
    planned_location_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("locations.id"), nullable=True
    )
    allocated_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    backordered_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    promised_ship_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    promise_reason: Mapped[str] = mapped_column(String(500), nullable=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class Allocation(Base):
    """Derived supply-source allocation per line, replaced atomically per SKU."""

    __tablename__ = "allocations"
    __table_args__ = (
        Index("idx_alloc_sku", "sku_id"),
        Index("idx_alloc_line", "order_line_id"),
        Index("idx_alloc_receipt", "receipt_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False
    )
    order_line_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("order_lines.id", ondelete="CASCADE"), nullable=False
    )
    sku_id: Mapped[int] = mapped_column(Integer, ForeignKey("skus.id"), nullable=False)
    location_id: Mapped[int] = mapped_column(Integer, ForeignKey("locations.id"), nullable=False)
    source_type: Mapped[SourceType] = mapped_column(
        SqlEnum(SourceType, name="alloc_source_type"), nullable=False
    )
    receipt_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("receipts.id"), nullable=True
    )
    qty: Mapped[int] = mapped_column(Integer, nullable=False)
    available_date: Mapped[date] = mapped_column(Date, nullable=False)


class Shipment(Base):
    """Recorded shipment against an order line."""

    __tablename__ = "shipments"
    __table_args__ = (Index("idx_shipments_order", "order_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False
    )
    order_line_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("order_lines.id", ondelete="CASCADE"), nullable=False
    )
    location_id: Mapped[int] = mapped_column(Integer, ForeignKey("locations.id"), nullable=False)
    qty: Mapped[int] = mapped_column(Integer, nullable=False)
    shipped_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    actor: Mapped[str] = mapped_column(String(128), nullable=False)


class OrderCommunication(Base):
    __tablename__ = "order_communications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    message: Mapped[str] = mapped_column(String(4000), nullable=False)
    created_by: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=now_utc, nullable=False
    )
