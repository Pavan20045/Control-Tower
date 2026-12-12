import datetime as dt
import hashlib
import json
from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field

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


class ProposalConfirmRequest(BaseModel):
    action_indices: list[int]
    preview_hash: str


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


class StructuredRecommendation(BaseModel):
    title: str
    explanation: str
    expected_benefit: str
    limitations: str
    category: Literal["EXECUTABLE", "NEEDS_INFO", "ADVISORY_ONLY", "UNAVAILABLE"]
    action_type: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    missing_fields: list[str] = Field(default_factory=list)
    unavailable_reason: str | None = None


class ExceptionSummaryResponse(BaseModel):
    what_happened: str
    current_plan: str
    next_best_actions: list[str]
    header: dict[str, Any] = Field(default_factory=dict)
    fulfillment_lines: list[dict[str, Any]] = Field(default_factory=list)
    active_exceptions: list[dict[str, Any]] = Field(default_factory=list)
    recommendations: list[StructuredRecommendation] = Field(default_factory=list)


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

    @computed_field  # type: ignore[prop-decorator]
    @property
    def preview_hash(self) -> str:
        payload = {
            "id": self.id,
            "selected_indices": self.selected_indices,
            "entity_versions": self.entity_versions,
            "preview": self.preview,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]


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


class CustomerMessageDraftResponse(BaseModel):
    order_id: int
    order_number: str
    customer_name: str
    message: str
    advisory_only: bool = True


class OrderCommunicationCreate(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class OrderCommunicationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    message: str
    created_by: str
    created_at: datetime


class ShortageInsightItem(BaseModel):
    sku_id: int
    sku_code: str
    sku_name: str
    shortage_qty: int
    projected_shortage_date: str | None = None
    risk_level: str
    causes: list[str]
    affected_warehouses: list[str]
    affected_orders: list[str]
    recommended_actions: list[str]


class ShortageInsightsResponse(BaseModel):
    insights: list[ShortageInsightItem]
    advisory_only: bool = True
