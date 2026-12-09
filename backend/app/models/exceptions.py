from datetime import datetime
from enum import Enum

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy import (
    Enum as SqlEnum,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ExceptionType(str, Enum):
    LATE_PROMISE = "LATE_PROMISE"
    BACKORDER = "BACKORDER"
    DELAYED_RECEIPT = "DELAYED_RECEIPT"
    CANCELED_RECEIPT = "CANCELED_RECEIPT"
    HIGH_PRIORITY_SHORTAGE = "HIGH_PRIORITY_SHORTAGE"


class Severity(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class OrderException(Base):
    """Derived order-line exception with lifecycle tracking (first_detected_at, resolved_at)."""

    __tablename__ = "order_exceptions"
    __table_args__ = (
        UniqueConstraint("order_line_id", "exception_type", name="uq_exc_line_type"),
        Index("idx_exc_order", "order_id"),
        Index("idx_exc_sku", "sku_id"),
        Index("idx_exc_type_risk", "exception_type", "risk_score"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False
    )
    order_line_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("order_lines.id", ondelete="CASCADE"), nullable=False
    )
    sku_id: Mapped[int] = mapped_column(Integer, ForeignKey("skus.id"), nullable=False)
    exception_type: Mapped[ExceptionType] = mapped_column(
        SqlEnum(ExceptionType, name="exception_type"), nullable=False
    )
    severity: Mapped[Severity] = mapped_column(
        SqlEnum(Severity, name="exception_severity"), nullable=False
    )
    risk_score: Mapped[int] = mapped_column(Integer, nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    first_detected_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
