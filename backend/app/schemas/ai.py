import datetime as dt
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.ai import AiDecision, AiFeature, ProposalStatus


class AIActionType(str, Enum):
    DELAY_RECEIPT = "DELAY_RECEIPT"
    EXPEDITE_RECEIPT = "EXPEDITE_RECEIPT"
    REASSIGN_LOCATION = "REASSIGN_LOCATION"
    SPLIT_SHIPMENT = "SPLIT_SHIPMENT"
    OVERRIDE_PROMISED_DATE = "OVERRIDE_PROMISED_DATE"


class PlannerNoteRequest(BaseModel):
    note: str = Field(min_length=1, max_length=2000)


class ProposalPreviewRequest(BaseModel):
    action_indices: list[int]


class AIActionRaw(BaseModel):
    type: AIActionType
    receipt_code: str | None = None
    order_number: str | None = None
    sku_code: str | None = None
    location_code: str | None = None
    days: int | None = None
    date: dt.date | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    explanation: str


class AIModelActionsOutput(BaseModel):
    actions: list[AIActionRaw]


class ExceptionSummaryResponse(BaseModel):
    what_happened: str
    current_plan: str
    next_best_actions: list[str]
    header: dict[str, Any] = Field(default_factory=dict)
    fulfillment_lines: list[dict[str, Any]] = Field(default_factory=list)
    active_exceptions: list[dict[str, Any]] = Field(default_factory=list)


class AIProposalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    interaction_id: int
    status: ProposalStatus
    actions: list[dict[str, Any]]
    selected_indices: list[int]
    entity_versions: dict[str, int]
    preview: list[dict[str, Any]]
    created_by: str
    created_at: datetime
    decided_by: str | None
    decided_at: datetime | None


class AIInteractionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    feature: AiFeature
    provider: str
    model: str
    prompt_version: str
    input_text: str
    raw_output: str | None
    parsed_output: dict[str, Any] | None
    decision: AiDecision
    latency_ms: int
    error: str | None
    actor: str
    created_at: datetime
