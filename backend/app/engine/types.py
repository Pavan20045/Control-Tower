from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum


class SourceType(str, Enum):
    ON_HAND = "ON_HAND"
    RECEIPT = "RECEIPT"


@dataclass(frozen=True)
class LocationInput:
    location_id: int
    code: str
    local_today: date | None = None


@dataclass(frozen=True)
class OnHandInput:
    sku_id: int
    location_id: int
    qty: int


@dataclass(frozen=True)
class ReceiptInput:
    receipt_id: int
    receipt_code: str
    sku_id: int
    location_id: int
    qty: int
    eta_date: date
    status: str  # PLANNED | IN_TRANSIT | RECEIVED | CANCELED


@dataclass(frozen=True)
class OrderLineInput:
    line_id: int
    order_id: int
    order_number: str
    priority: str  # HIGH | MED | LOW
    confirmed_at: datetime | None
    sku_id: int
    open_qty: int
    preferred_location_id: int | None
    is_draft: bool


@dataclass(frozen=True)
class LinePlan:
    line_id: int
    planned_location_id: int | None
    allocated_qty: int
    backordered_qty: int
    promised_ship_date: date | None
    promise_reason: str


@dataclass(frozen=True)
class Allocation:
    line_id: int
    location_id: int
    source_type: SourceType
    receipt_id: int | None
    qty: int
    available_date: date


@dataclass
class SupplyBucket:
    """Mutable working bucket used only inside a single engine run."""

    location_id: int
    source_type: SourceType
    receipt_id: int | None
    receipt_code: str | None
    available_date: date
    remaining_qty: int
