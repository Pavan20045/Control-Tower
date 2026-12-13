from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ReportPeriod = Literal["daily", "weekly", "monthly", "custom"]
ReportSource = Literal["gemini", "openai", "mock", "rules"]


class SupervisorReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    period: ReportPeriod = "daily"
    date_from: date | None = None
    date_to: date | None = None
    location_id: int | None = Field(default=None, ge=1)


class ReportInterpretation(BaseModel):
    """An AI can choose a briefing angle and rank a fixed set of advisory IDs."""

    model_config = ConfigDict(extra="forbid")

    emphasis: Literal["risk", "dispatch", "inbound", "balanced"]
    recommendation_ids: list[int] = Field(min_length=0, max_length=25)
