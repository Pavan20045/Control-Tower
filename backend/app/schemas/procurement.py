from datetime import datetime

from pydantic import AliasChoices, BaseModel, ConfigDict, Field

from app.models.procurement import PurchaseOrderStatus
from app.schemas.timestamps import UtcTimestampInput


class SupplierSkuInput(BaseModel):
    sku_id: int
    lead_time_days: int = Field(ge=0, default=0)


class SupplierSkuResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku_id: int
    lead_time_days: int


class SupplierCreate(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=255)
    contact_email: str | None = Field(default=None, max_length=255)
    contact_phone: str | None = Field(default=None, max_length=64)
    skus: list[SupplierSkuInput] = Field(default_factory=list)


class SupplierUpdate(BaseModel):
    version: int
    name: str | None = Field(default=None, min_length=1, max_length=255)
    contact_email: str | None = Field(default=None, max_length=255)
    contact_phone: str | None = Field(default=None, max_length=64)
    skus: list[SupplierSkuInput] | None = None


class SupplierResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    contact_email: str | None
    contact_phone: str | None
    version: int
    sku_links: list[SupplierSkuResponse]
    created_at: datetime
    updated_at: datetime


class PurchaseOrderLineInput(BaseModel):
    sku_id: int
    location_id: int
    ordered_qty: int = Field(gt=0)
    expected_arrival_time: UtcTimestampInput


class PurchaseOrderLineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku_id: int
    location_id: int
    ordered_qty: int
    confirmed_qty: int | None
    received_qty: int
    remaining_qty: int
    expected_arrival_time: datetime = Field(
        validation_alias=AliasChoices("effective_expected_arrival_time", "expected_arrival_time")
    )
    receipt_id: int | None


class PurchaseOrderCreate(BaseModel):
    po_number: str | None = Field(default=None, max_length=64)
    supplier_id: int
    notes: str | None = Field(default=None, max_length=500)
    lines: list[PurchaseOrderLineInput] = Field(min_length=1, max_length=100)


class PurchaseOrderLineConfirmation(BaseModel):
    line_id: int = Field(gt=0)
    confirmed_qty: int = Field(gt=0, strict=True)
    expected_arrival_time: UtcTimestampInput


class LegacyPurchaseOrderTransitionRequest(BaseModel):
    version: int
    reason: str | None = Field(default=None, max_length=500)
    confirmed_qty: int | None = Field(default=None, gt=0)
    expected_arrival_time: UtcTimestampInput | None = None


class PurchaseOrderTransitionRequest(LegacyPurchaseOrderTransitionRequest):
    lines: list[PurchaseOrderLineConfirmation] | None = Field(
        default=None, min_length=1, max_length=100
    )


class PurchaseOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    po_number: str
    supplier_id: int
    status: PurchaseOrderStatus
    notes: str | None
    cancellation_reason: str | None
    version: int
    lines: list[PurchaseOrderLineResponse]
    created_at: datetime
    updated_at: datetime
