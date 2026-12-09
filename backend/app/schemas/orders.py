from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.engine.types import SourceType
from app.models.exceptions import ExceptionType, Severity
from app.models.orders import OrderStatus, Priority


class OrderLineCreate(BaseModel):
    sku_id: int = Field(gt=0)
    requested_qty: int = Field(gt=0)
    preferred_location_id: int | None = Field(default=None, gt=0)


class OrderLineAdd(BaseModel):
    version: int = Field(ge=1)
    sku_id: int = Field(gt=0)
    requested_qty: int = Field(gt=0)
    preferred_location_id: int | None = Field(default=None, gt=0)


class OrderLineUpdate(BaseModel):
    version: int = Field(ge=1)
    requested_qty: int | None = Field(default=None, gt=0)
    preferred_location_id: int | None = None


class OrderCreate(BaseModel):
    order_number: str = Field(min_length=1, max_length=64)
    customer_name: str = Field(min_length=1, max_length=255)
    priority: Priority
    requested_ship_date: date | None = None
    preferred_location_id: int | None = Field(default=None, gt=0)
    lines: list[OrderLineCreate] = Field(min_length=1)


class OrderBulkCreate(BaseModel):
    orders: list[OrderCreate] = Field(min_length=1, max_length=100)


class OrderUpdate(BaseModel):
    version: int = Field(ge=1)
    customer_name: str | None = Field(default=None, min_length=1, max_length=255)
    priority: Priority | None = None
    requested_ship_date: date | None = None
    preferred_location_id: int | None = None


class OrderVersionRequest(BaseModel):
    version: int = Field(ge=1)


class OrderCancelRequest(BaseModel):
    version: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=500)


class ShipLineItem(BaseModel):
    line_id: int = Field(gt=0)
    qty: int = Field(gt=0)


class OrderShipRequest(BaseModel):
    version: int = Field(ge=1)
    lines: list[ShipLineItem] | None = None


class LinePlanResponse(BaseModel):
    planned_location_id: int | None
    allocated_qty: int
    backordered_qty: int
    promised_ship_date: date | None
    promise_reason: str
    is_preview: bool = False


class AllocationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    location_id: int
    source_type: SourceType
    receipt_id: int | None
    qty: int
    available_date: date


class ShipmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    location_id: int
    qty: int
    shipped_at: datetime
    actor: str


class LineExceptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    exception_type: ExceptionType
    severity: Severity
    risk_score: int
    message: str
    first_detected_at: datetime


class OrderLineDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku_id: int
    requested_qty: int
    shipped_qty: int
    preferred_location_id: int | None
    manual_promised_date: date | None
    manual_override_reason: str | None
    effective_promise: date | None = None
    canceled_at: datetime | None
    plan: LinePlanResponse | None = None
    allocations: list[AllocationResponse] = []
    shipments: list[ShipmentResponse] = []
    open_exceptions: list[LineExceptionResponse] = []


class OrderSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_number: str
    customer_name: str
    priority: Priority
    status: OrderStatus
    requested_ship_date: date | None
    preferred_location_id: int | None
    confirmed_at: datetime | None
    canceled_at: datetime | None
    cancel_reason: str | None
    version: int
    created_at: datetime
    updated_at: datetime


class OrderListItemResponse(BaseModel):
    id: int
    order_number: str
    customer_name: str
    priority: Priority
    status: OrderStatus
    requested_ship_date: date | None
    promised_date: date | None
    risk_score: int
    open_exception_types: list[ExceptionType]
    version: int
    created_at: datetime


class OrderListResponse(BaseModel):
    items: list[OrderListItemResponse]
    total: int
    page: int
    page_size: int


class OrderDetailResponse(OrderSummaryResponse):
    order_risk: int = 0
    lines: list[OrderLineDetailResponse] = []
