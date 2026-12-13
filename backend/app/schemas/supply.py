from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.supply import InventoryTxType, ReceiptStatus
from app.schemas.timestamps import UtcTimestampInput


class InventoryBalanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku_id: int
    location_id: int
    on_hand_qty: int
    version: int
    updated_at: datetime


class InventoryAdjustRequest(BaseModel):
    sku_id: int = Field(gt=0)
    location_id: int = Field(gt=0)
    delta_qty: int
    reason: str = Field(min_length=1, max_length=500)
    version: int = Field(ge=0)

    @field_validator("delta_qty")
    @classmethod
    def non_zero_delta(cls, v: int) -> int:
        if v == 0:
            raise ValueError("delta_qty cannot be 0")
        return v


class InventoryTransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku_id: int
    location_id: int
    delta_qty: int
    balance_after: int
    tx_type: InventoryTxType
    reference_type: str | None
    reference_id: int | None
    reason: str
    actor: str
    created_at: datetime


class ReceiptCreate(BaseModel):
    receipt_code: str = Field(min_length=1, max_length=64)
    sku_id: int = Field(gt=0)
    location_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    expected_arrival_time: UtcTimestampInput


class ReceiptBulkCreate(BaseModel):
    receipts: list[ReceiptCreate] = Field(min_length=1, max_length=100)


class ReceiptUpdate(BaseModel):
    expected_arrival_time: UtcTimestampInput | None = None
    quantity: int | None = Field(default=None, gt=0)
    reason: str = Field(min_length=1, max_length=500)
    version: int = Field(ge=1)


class ReceiptTransitionRequest(BaseModel):
    version: int = Field(ge=1)
    reason: str | None = Field(default=None, min_length=1, max_length=500)


class ReceiptReceiveRequest(ReceiptTransitionRequest):
    quantity: int | None = Field(default=None, gt=0, strict=True)


class ReceiptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    receipt_code: str
    sku_id: int
    location_id: int
    quantity: int
    received_qty: int
    remaining_qty: int
    purchase_order_id: int | None
    expected_arrival_time: datetime
    original_expected_arrival_time: datetime
    status: ReceiptStatus
    received_at: datetime | None
    canceled_at: datetime | None
    version: int
    created_at: datetime
    updated_at: datetime
