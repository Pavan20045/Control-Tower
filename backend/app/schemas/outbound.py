from datetime import date, datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel

from app.models.orders import OrderStatus, Priority


class OutboundReadiness(str, Enum):
    READY_FULL = "READY_FULL"
    READY_PARTIAL = "READY_PARTIAL"
    WAITING_FOR_STOCK = "WAITING_FOR_STOCK"


class OutboundProgress(str, Enum):
    NOT_SHIPPED = "NOT_SHIPPED"
    PARTIALLY_SHIPPED = "PARTIALLY_SHIPPED"
    SHIPPED = "SHIPPED"


class OutboundWarehouse(BaseModel):
    id: int
    code: str
    name: str
    ready_qty: int


class OutboundLine(BaseModel):
    id: int
    sku_id: int
    sku_code: str
    product_name: str
    requested_qty: int
    ready_qty: int
    shipped_qty: int
    remaining_qty: int
    warehouse_id: int | None
    warehouse_code: str | None
    warehouse_name: str | None
    warehouses: list[OutboundWarehouse]
    promised_ship_date: date | None


class OutboundOrder(BaseModel):
    id: int
    order_number: str
    customer_name: str
    priority: Priority
    status: OrderStatus
    version: int
    promised_ship_date: date | None
    readiness: OutboundReadiness | None
    progress: OutboundProgress
    requested_qty: int
    ready_qty: int
    shipped_qty: int
    remaining_qty: int
    lines: list[OutboundLine]


class OutboundSummary(BaseModel):
    ready_full: int
    ready_partial: int
    waiting_for_stock: int
    not_shipped: int
    partially_shipped: int
    shipped: int
    total_ready_qty: int


class OutboundQueue(BaseModel):
    summary: OutboundSummary
    orders: list[OutboundOrder]
    total: int
    page: int
    page_size: int


class OutboundShipment(BaseModel):
    id: int
    order_id: int
    order_number: str
    customer_name: str
    priority: Priority
    progress: OutboundProgress
    line_id: int
    sku_code: str
    product_name: str
    warehouse_id: int
    warehouse_code: str
    warehouse_name: str
    qty: int
    shipped_at: datetime
    actor: str
    reason: str | None
    action_type: str | None
    shipment_type: Literal["FULL", "PARTIAL"] | None


class OutboundShipmentHistory(BaseModel):
    shipments: list[OutboundShipment]
    total: int
    page: int
    page_size: int
