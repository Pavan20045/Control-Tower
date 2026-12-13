"""Persist existing advisory AI history and emit safe structured provenance."""

import time
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.ai.credential_audit import AiCapability, credential_route, record_credential_outcome
from app.ai.provider import AIProvider
from app.core.auth import User
from app.models.ai import AiFeature, AiInteraction


@dataclass
class AdvisoryAttempt:
    input_text: str
    raw: str | None = None
    parsed: dict[str, Any] | None = None
    error: str | None = None
    fallback: bool = False


def log_advisory(
    db: Session,
    user: User,
    provider: AIProvider,
    attempt: AdvisoryAttempt,
    feature: AiCapability,
    version: str,
    started: float,
) -> None:
    record_credential_outcome(feature, credential_route(provider, fallback=attempt.fallback))
    db.add(
        AiInteraction(
            actor=user.username,
            feature=AiFeature.EXCEPTION_SUMMARY,
            provider=getattr(provider, "name", type(provider).__name__),
            model=getattr(provider, "model", "mock"),
            prompt_version=version,
            input_text=attempt.input_text,
            raw_output=attempt.raw,
            parsed_output=attempt.parsed,
            error=attempt.error,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
    )
    db.commit()
