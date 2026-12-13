"""Stable entry points for AI assistance; fact loading and views live separately."""

import json
import time
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.ai.provider import AIProvider, extract_json_object, get_ai_provider
from app.ai.resilience import CircuitBreaker, TokenBucketLimiter, call_with_retry
from app.ai.summary_prompts import CUSTOMER_DRAFT_INTROS as _CUSTOMER_DRAFT_INTROS
from app.ai.summary_prompts import (
    CUSTOMER_MESSAGE_PROMPT_VERSION,
    CUSTOMER_MESSAGE_SYSTEM_PROMPT,
    PROMPT_VERSION,
    SHORTAGE_INSIGHTS_SYSTEM_PROMPT,
    SUMMARY_SYSTEM_PROMPT,
)
from app.core.auth import User
from app.core.config import settings
from app.core.errors import BadGatewayError, NotFoundError, UnprocessableError
from app.models.ai import AiDecision, AiFeature, AiInteraction
from app.repositories import ai_facts as repo
from app.schemas.ai import (
    CustomerMessageDraftResponse,
    ExceptionSummaryResponse,
    ShortageInsightItem,
    ShortageInsightsResponse,
)
from app.services.ai_customer_facts import (
    build_customer_message_facts as _build_customer_message_facts,
)
from app.services.ai_customer_facts import (
    format_customer_message_details as _format_customer_message_details,
)
from app.services.ai_shortage_facts import build_shortage_insights
from app.services.ai_summary_context import attach_deterministic_summary_data, build_summary_facts

ai_breaker = CircuitBreaker()
ai_limiter = TokenBucketLimiter(settings.ai_rate_limit_per_min)


@dataclass
class _AiAttempt:
    input_text: str
    raw: str | None = None
    parsed: dict[str, Any] | None = None
    error: str | None = None


class _AiInsightItem(BaseModel):
    sku_code: str
    recommended_actions: list[str]


class _AiInsightsOutput(BaseModel):
    insights: list[_AiInsightItem]


def _get_summary(
    provider: AIProvider,
    attempt: _AiAttempt,
    prompt: str,
) -> ExceptionSummaryResponse:
    attempt.raw = call_with_retry(
        lambda: provider.complete(SUMMARY_SYSTEM_PROMPT, prompt),
        breaker=ai_breaker,
        max_retries=settings.ai_max_retries,
    )
    attempt.parsed = extract_json_object(attempt.raw)
    return ExceptionSummaryResponse.model_validate(attempt.parsed)


def _validated_summary(provider: AIProvider, attempt: _AiAttempt) -> ExceptionSummaryResponse:
    try:
        return _get_summary(provider, attempt, attempt.input_text)
    except (json.JSONDecodeError, ValidationError) as exc:
        correction_prompt = (
            f"Your previous response was invalid ({exc}). "
            "Return ONLY valid JSON matching: "
            '{"what_happened": "string", "current_plan": "string", '
            '"next_best_actions": ["string"]}.'
        )
        try:
            return _get_summary(provider, attempt, f"{attempt.input_text}\n\n{correction_prompt}")
        except (json.JSONDecodeError, ValidationError) as retry_exc:
            attempt.error = f"Invalid model output: {retry_exc}"
            raise BadGatewayError(
                "AI returned an invalid summary format. Please try again."
            ) from retry_exc


def generate_exception_summary(db: Session, order_id: int, user: User) -> ExceptionSummaryResponse:
    """Generate an advisory AI summary for an order with open exceptions."""
    ai_limiter.consume(user.username)
    order = repo.find_order(db, order_id)
    if not order:
        raise NotFoundError(f"Order {order_id} not found")
    open_excs = repo.open_exceptions(db, order_id)
    if not open_excs:
        raise UnprocessableError("Order has no open exceptions")
    facts = build_summary_facts(db, order, open_excs)
    attempt = _AiAttempt(json.dumps(facts))
    # Close the read transaction before spending time on the external call.
    db.rollback()
    provider = get_ai_provider()
    start = time.perf_counter()
    try:
        validated = _validated_summary(provider, attempt)
        attach_deterministic_summary_data(validated, facts)
        return validated
    except Exception as exc:
        if attempt.error is None:
            attempt.error = str(exc)
        raise
    finally:
        db.add(
            AiInteraction(
                feature=AiFeature.EXCEPTION_SUMMARY,
                provider=settings.ai_provider,
                model=settings.ai_model,
                prompt_version=PROMPT_VERSION,
                input_text=attempt.input_text,
                raw_output=attempt.raw,
                parsed_output=attempt.parsed,
                decision=AiDecision.NOT_APPLICABLE,
                latency_ms=int((time.perf_counter() - start) * 1000),
                error=attempt.error,
                actor=user.username,
            )
        )
        db.commit()


def _log_advisory(
    db: Session,
    user: User,
    provider: AIProvider,
    attempt: _AiAttempt,
    version: str,
    started: float,
) -> None:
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


def _draft_tone(provider: AIProvider, facts: dict[str, Any], attempt: _AiAttempt) -> str:
    default_tone = (
        "apologetic"
        if facts["risk"]
        else ("reassuring" if facts["totals"]["shipped"] else "neutral")
    )
    if type(provider).__name__ == "MockAIProvider":
        attempt.raw = json.dumps({"tone": default_tone})
    else:
        attempt.raw = call_with_retry(
            lambda: provider.complete(CUSTOMER_MESSAGE_SYSTEM_PROMPT, attempt.input_text),
            ai_breaker,
        )
    try:
        attempt.parsed = extract_json_object(attempt.raw)
    except json.JSONDecodeError:
        attempt.parsed = {}
    selected = attempt.parsed.get("tone")
    # The provider may select tone but not add shipment claims.
    if isinstance(selected, str) and selected in _CUSTOMER_DRAFT_INTROS:
        return selected
    return default_tone


def generate_customer_message(
    db: Session, order_id: int, user: User
) -> CustomerMessageDraftResponse:
    order = repo.find_order(db, order_id)
    if not order:
        raise NotFoundError(f"Order {order_id} not found")
    facts = _build_customer_message_facts(db, order)
    attempt = _AiAttempt(json.dumps(facts, default=str), raw="")
    provider = get_ai_provider()
    started = time.perf_counter()
    try:
        tone = _draft_tone(provider, facts, attempt)
        message = (
            f"Hello {order.customer_name},\n\n"
            f"{_CUSTOMER_DRAFT_INTROS[tone]}\n\n" + _format_customer_message_details(facts)
        )
        _log_advisory(db, user, provider, attempt, CUSTOMER_MESSAGE_PROMPT_VERSION, started)
        return CustomerMessageDraftResponse(
            order_id=order.id,
            order_number=order.order_number,
            customer_name=order.customer_name,
            message=message,
            advisory_only=True,
        )
    except Exception as exc:
        attempt.error = str(exc)
        attempt.raw = attempt.raw or str(exc)
        attempt.parsed = None
        _log_advisory(db, user, provider, attempt, CUSTOMER_MESSAGE_PROMPT_VERSION, started)
        raise


def _clarify_shortage_actions(
    provider: AIProvider,
    deterministic_items: list[ShortageInsightItem],
    attempt: _AiAttempt,
) -> None:
    if type(provider).__name__ == "MockAIProvider" or not deterministic_items:
        return
    try:
        attempt.raw = call_with_retry(
            lambda: provider.complete(SHORTAGE_INSIGHTS_SYSTEM_PROMPT, attempt.input_text),
            ai_breaker,
        )
        parsed = _AiInsightsOutput.model_validate(extract_json_object(attempt.raw))
        by_code = {item.sku_code: item.recommended_actions for item in parsed.insights}
        for item in deterministic_items:
            if item.sku_code in by_code and by_code[item.sku_code]:
                item.recommended_actions = by_code[item.sku_code]
        attempt.parsed = parsed.model_dump()
    except Exception as exc:
        attempt.error = str(exc)
        attempt.raw = attempt.raw or attempt.error
        attempt.parsed = None


def generate_shortage_insights(
    db: Session, user: User, sku_id: int | None = None
) -> ShortageInsightsResponse:
    items = build_shortage_insights(db, sku_id)
    provider = get_ai_provider()
    started = time.perf_counter()
    payload = json.dumps([item.model_dump() for item in items], default=str)
    attempt = _AiAttempt(payload, raw=payload, parsed={"count": len(items)})
    _clarify_shortage_actions(provider, items, attempt)
    _log_advisory(db, user, provider, attempt, "shortage_insights_v1", started)
    return ShortageInsightsResponse(insights=items, advisory_only=True)
