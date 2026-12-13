"""Record AI credential provenance without prompts, secrets or provider errors."""

from typing import Literal

from app.ai.provider import AIProvider, MockAIProvider
from app.core.logging import logger

CredentialRoute = Literal["primary", "secondary", "fallback", "not_used"]
AiCapability = Literal[
    "planner_note",
    "exception_summary",
    "customer_message_draft",
    "shortage_insights",
    "supervisor_warehouse_report",
]


def credential_route(provider: AIProvider, *, fallback: bool = False) -> CredentialRoute:
    """Report the source of the accepted result rather than attempted credentials."""
    if fallback or isinstance(provider, MockAIProvider):
        return "fallback"
    used = getattr(provider, "credential_used", None)
    if used == "primary":
        return "primary"
    if used == "secondary" or getattr(provider, "used_secondary", False) is True:
        return "secondary"
    return "not_used"


def record_credential_outcome(capability: AiCapability, route: CredentialRoute) -> None:
    """Only fixed, application-defined labels are supplied to structured logs."""
    logger.info(
        "ai_credential_outcome",
        extra={"ai_feature": capability, "credential_source": route},
    )
