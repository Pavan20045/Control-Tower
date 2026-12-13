import json
import re
from typing import Any, Protocol

from app.ai.openai_provider import OpenAIProvider as OpenAIProvider
from app.ai.provider_errors import ProviderHTTPError as ProviderHTTPError
from app.ai.provider_errors import ProviderTransientError as ProviderTransientError
from app.core.config import settings


class AIProvider(Protocol):
    """Minimal LLM provider interface."""

    def complete(self, system_prompt: str, user_prompt: str) -> str: ...


class MockAIProvider:
    """Deterministic offline provider for tests and local dev without an API key."""

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        if "Summarize why this order needs attention" in system_prompt:
            return self._summarize_exception(user_prompt)
        return self._parse_planner_note(user_prompt)

    def _parse_planner_note(self, user_prompt: str) -> str:
        note = user_prompt.split("NOTE:\n", 1)[-1]
        actions: list[dict[str, Any]] = []

        if re.search(
            r"\beither\b.*\bor\b|\bdo not know which\b|\bnot sure which\b",
            note,
            re.IGNORECASE,
        ):
            actions.append(
                {
                    "type": "DELAY_RECEIPT",
                    "receipt_code": None,
                    "days": None,
                    "confidence": 0.4,
                    "explanation": (
                        "Clarification needed: ambiguous receipt reference — "
                        "specify which receipt code to update."
                    ),
                }
            )
            return json.dumps({"actions": actions})

        for m in re.finditer(
            r"(?:([\w-]+)\s+slips?|delay\s+(?:receipt\s+)?([\w-]+))\s+by\s+(\d+)\s+days?",
            note,
            re.IGNORECASE,
        ):
            code = m.group(1) or m.group(2)
            actions.append(
                {
                    "type": "DELAY_RECEIPT",
                    "receipt_code": code,
                    "days": int(m.group(3)),
                    "confidence": 0.92,
                    "explanation": f"Delay {code} by {m.group(3)} days",
                }
            )
        for m in re.finditer(
            r"expedite\s+(?:receipt\s+)?([\w-]+)\s+by\s+(\d+)\s+days?", note, re.IGNORECASE
        ):
            actions.append(
                {
                    "type": "EXPEDITE_RECEIPT",
                    "receipt_code": m.group(1),
                    "days": int(m.group(2)),
                    "confidence": 0.9,
                    "explanation": f"Expedite {m.group(1)} by {m.group(2)} days",
                }
            )
        moved_order: str | None = None
        for m in re.finditer(r"move\s+order\s+#?([\w-]+)\s+to\s+([\w-]+)", note, re.IGNORECASE):
            moved_order = m.group(1)
            actions.append(
                {
                    "type": "REASSIGN_LOCATION",
                    "order_number": moved_order,
                    "location_code": m.group(2),
                    "confidence": 0.88,
                    "explanation": f"Move order {moved_order} to {m.group(2)}",
                }
            )
        if re.search(r"\bpartial\b", note, re.IGNORECASE):
            order_match = re.search(r"order\s+#?([\w-]+)", note, re.IGNORECASE)
            ord_num = order_match.group(1) if order_match else moved_order
            if ord_num:
                actions.append(
                    {
                        "type": "SPLIT_SHIPMENT",
                        "order_number": ord_num,
                        "confidence": 0.85,
                        "explanation": f"Split shipment for order {ord_num}",
                    }
                )
        if not actions and re.search(r"\bdelay\b", note, re.IGNORECASE):
            actions.append(
                {
                    "type": "DELAY_RECEIPT",
                    "receipt_code": None,
                    "days": None,
                    "confidence": 0.5,
                    "explanation": (
                        "Clarification needed: specify the receipt code and "
                        "number of days to delay."
                    ),
                }
            )
        elif not actions and re.search(r"\bexpedite\b", note, re.IGNORECASE):
            actions.append(
                {
                    "type": "EXPEDITE_RECEIPT",
                    "receipt_code": None,
                    "days": None,
                    "confidence": 0.5,
                    "explanation": (
                        "Clarification needed: specify the receipt code and "
                        "number of days to expedite."
                    ),
                }
            )
        return json.dumps({"actions": actions})

    def _summarize_exception(self, user_prompt: str) -> str:
        facts = json.loads(user_prompt)
        order_num = facts.get("order", {}).get("order_number", "Order")
        excs = facts.get("open_exceptions", [])
        types = ", ".join(e.get("type", "") for e in excs) or "exceptions"
        return json.dumps(
            {
                "what_happened": f"{order_num} has open exceptions: {types}.",
                "current_plan": f"{len(facts.get('line_plans', []))} line(s) evaluated.",
                "next_best_actions": [
                    "Review inbound receipts or reassign fulfillment location if available."
                ],
            }
        )


def extract_json_object(raw: str) -> dict[str, Any]:
    """Strip markdown code fences and surrounding text, then parse a JSON object."""
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end >= start:
        text = text[start : end + 1]
    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise json.JSONDecodeError("Expected JSON object", text, 0)
    return parsed


def redact_configured_credentials(value: str) -> str:
    """Remove literal configured credentials from persistent or diagnostic text."""
    secondary = settings.ai_secondary_api_key
    keys = (settings.ai_api_key, secondary.get_secret_value() if secondary else "")
    for key in sorted(set(keys) - {""}, key=len, reverse=True):
        value = value.replace(key, "[redacted]")
    return value


def get_ai_provider() -> AIProvider:
    if settings.ai_provider == "openai":
        return OpenAIProvider(
            api_key=settings.ai_api_key,
            model=settings.ai_model,
            base_url=settings.ai_base_url,
            timeout=settings.ai_timeout_seconds,
            max_retries=settings.ai_max_retries,
            secondary_api_key=(
                settings.ai_secondary_api_key.get_secret_value()
                if settings.ai_secondary_api_key
                else None
            ),
        )
    return MockAIProvider()
