from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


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


class LocationCreate(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=255)
    timezone: str = Field(default="UTC", min_length=1, max_length=64)


class LocationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    version: int = Field(ge=1)


class LocationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    timezone: str
    version: int
    created_at: datetime
    updated_at: datetime
