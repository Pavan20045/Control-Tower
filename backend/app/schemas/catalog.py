from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.clock import BUSINESS_TIMEZONE


class SkuCreate(BaseModel):
    sku_code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=255)
    unit_of_measure: str | None = Field(default=None, max_length=32)
    lead_time_days: int = Field(default=0, ge=0)


class SkuUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    unit_of_measure: str | None = Field(default=None, max_length=32)
    lead_time_days: int | None = Field(default=None, ge=0)
    version: int = Field(ge=1)


class SkuResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku_code: str
    name: str
    unit_of_measure: str | None
    lead_time_days: int
    version: int
    created_at: datetime
    updated_at: datetime


def _validate_timezone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("Timezone must be a valid IANA name") from exc
    return value


class LocationCreate(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=255)
    timezone: str = Field(default=BUSINESS_TIMEZONE, min_length=1, max_length=64)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        return _validate_timezone(value)


class LocationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    version: int = Field(ge=1)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str | None) -> str | None:
        return _validate_timezone(value) if value is not None else None


class LocationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    timezone: str
    version: int
    created_at: datetime
    updated_at: datetime
