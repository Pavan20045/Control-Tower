import json
import re
from typing import Any, Protocol

import httpx

from app.core.config import settings


class AIProvider(Protocol):
    """Minimal LLM provider interface."""

    def complete(self, system_prompt: str, user_prompt: str) -> str: ...


class ProviderTransientError(Exception):
    """Raised on timeout, network error, 429, or 5xx from the LLM provider."""


class ProviderHTTPError(Exception):
    """An HTTP response failure, without provider bodies, URLs or headers."""

    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        super().__init__(f"Provider HTTP {status_code}")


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


class OpenAIProvider:
    """OpenAI-compatible chat completions provider over HTTPX."""

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str,
        timeout: float,
        secondary_api_key: str | None = None,
    ) -> None:
        self.api_key = api_key
        self._secondary_api_key = secondary_api_key if secondary_api_key != api_key else None
        self.used_secondary = False
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        self.used_secondary = False
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0,
        }
        if not self._secondary_api_key:
            return self._complete_with_key(self.api_key, payload)
        if not self.api_key:
            return self._complete_with_secondary(payload)
        try:
            return self._complete_with_key(self.api_key, payload)
        except (ProviderTransientError, ProviderHTTPError) as primary_error:
            if isinstance(primary_error, ProviderHTTPError) and primary_error.status_code not in (
                401,
                403,
            ):
                raise
            try:
                return self._complete_with_secondary(payload)
            except ProviderHTTPError as secondary_error:
                if isinstance(primary_error, ProviderTransientError) and (
                    secondary_error.status_code in (401, 403)
                ):
                    # The primary may recover under the existing retry policy.
                    raise primary_error from None
                raise secondary_error from None

    def _complete_with_secondary(self, payload: dict[str, Any]) -> str:
        assert self._secondary_api_key is not None
        result = self._complete_with_key(self._secondary_api_key, payload)
        self.used_secondary = True
        return result

    def _complete_with_key(self, api_key: str, payload: dict[str, Any]) -> str:
        headers = {"Authorization": f"Bearer {api_key}"}
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    f"{self.base_url}/chat/completions", headers=headers, json=payload
                )
        except (httpx.TimeoutException, httpx.NetworkError):
            raise ProviderTransientError("Provider network error or timeout") from None

        if resp.status_code == 429 or resp.status_code >= 500:
            raise ProviderTransientError(f"Provider HTTP {resp.status_code}")
        if not resp.is_success:
            raise ProviderHTTPError(resp.status_code)
        data = resp.json()
        return str(data["choices"][0]["message"]["content"])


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


def get_ai_provider() -> AIProvider:
    if settings.ai_provider == "openai":
        return OpenAIProvider(
            api_key=settings.ai_api_key,
            model=settings.ai_model,
            base_url=settings.ai_base_url,
            timeout=settings.ai_timeout_seconds,
            secondary_api_key=(
                settings.ai_secondary_api_key.get_secret_value()
                if settings.ai_secondary_api_key
                else None
            ),
        )
    return MockAIProvider()
