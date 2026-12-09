from datetime import datetime
from enum import Enum
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AiFeature(str, Enum):
    PLANNER_NOTE = "PLANNER_NOTE"
    EXCEPTION_SUMMARY = "EXCEPTION_SUMMARY"


class AiDecision(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    EDITED = "EDITED"
    REJECTED = "REJECTED"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class ProposalStatus(str, Enum):
    PENDING = "PENDING"
    APPLIED = "APPLIED"
    REJECTED = "REJECTED"


class AiInteraction(Base):
    """Audit log of every AI provider call."""

    __tablename__ = "ai_interactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    feature: Mapped[AiFeature] = mapped_column(
        SqlEnum(AiFeature, name="ai_feature"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False)
    input_text: Mapped[str] = mapped_column(Text, nullable=False)
    raw_output: Mapped[str | None] = mapped_column(Text, nullable=True)
    parsed_output: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    decision: Mapped[AiDecision] = mapped_column(
        SqlEnum(AiDecision, name="ai_decision"), nullable=False, default=AiDecision.PENDING
    )
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class AiProposal(Base):
    """Structured planner-note proposal with dry-run preview and version guard."""

    __tablename__ = "ai_proposals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    interaction_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("ai_interactions.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[ProposalStatus] = mapped_column(
        SqlEnum(ProposalStatus, name="ai_proposal_status"),
        nullable=False,
        default=ProposalStatus.PENDING,
    )
    actions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    selected_indices: Mapped[list[int]] = mapped_column(JSON, nullable=False)
    entity_versions: Mapped[dict[str, int]] = mapped_column(JSON, nullable=False)
    preview: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    created_by: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    decided_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
