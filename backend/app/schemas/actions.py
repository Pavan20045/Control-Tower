from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.exceptions import ExceptionType, Severity
from app.schemas.timestamps import UtcTimestampInput


class ExceptionItemResponse(BaseModel):
    id: int
    order_id: int
    order_number: str
    customer_name: str
    line_id: int
    sku_code: str
    type: ExceptionType
    severity: Severity
    risk_score: int
    message: str
    first_detected_at: datetime
    resolved_at: datetime | None


class OpenExceptionCounts(BaseModel):
    by_sku: dict[int, int]
    by_location: dict[int, int]
    backorder_sku_ids: list[int]


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    request_id: str
    actor: str
    role: str
    action: str
    entity_type: str
    entity_id: int
    before_json: dict[str, Any] | None
    after_json: dict[str, Any] | None
    reason: str | None
    created_at: datetime
    entity_label: str | None = None
    activity_label: str | None = None
    summary: str | None = None
    related_link: str | None = None


class ExpediteReceiptRequest(BaseModel):
    receipt_id: int = Field(gt=0)
    receipt_version: int = Field(ge=1)
    new_expected_arrival_time: UtcTimestampInput
    reason: str = Field(min_length=1, max_length=500)


class ReassignLocationRequest(BaseModel):
    order_id: int = Field(gt=0)
    order_version: int = Field(ge=1)
    line_id: int = Field(gt=0)
    location_id: int = Field(gt=0)
    reason: str = Field(min_length=1, max_length=500)


class OverridePromisedDateRequest(BaseModel):
    order_id: int = Field(gt=0)
    order_version: int = Field(ge=1)
    line_id: int = Field(gt=0)
    promised_date: date | None
    reason: str = Field(min_length=1, max_length=500)


class SplitShipmentRequest(BaseModel):
    order_id: int = Field(gt=0)
    order_version: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=500)
