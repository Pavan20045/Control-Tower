import json
import re
from typing import Any

_AMBIGUOUS_RECEIPT = re.compile(
    r"\beither\b.*\bor\b|\bdo not know which\b|\bnot sure which\b", re.IGNORECASE
)


def _clarify_receipt(
    action_type: str, clarification: str, confidence: float, preface: str = ""
) -> dict[str, Any]:
    return {
        "type": action_type,
        "receipt_code": None,
        "days": None,
        "confidence": confidence,
        "explanation": f"Clarification needed: {preface}{clarification}",
    }


def _timing_actions(note: str) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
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
    return actions


def _routing_actions(note: str) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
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
    return actions


def _incomplete_timing_actions(note: str) -> list[dict[str, Any]]:
    if re.search(r"\bdelay\b", note, re.IGNORECASE):
        return [
            _clarify_receipt(
                "DELAY_RECEIPT", "specify the receipt code and number of days to delay.", 0.5
            )
        ]
    if re.search(r"\bexpedite\b", note, re.IGNORECASE):
        return [
            _clarify_receipt(
                "EXPEDITE_RECEIPT", "specify the receipt code and number of days to expedite.", 0.5
            )
        ]
    return []


class MockAIProvider:
    """Deterministic offline provider for tests and local dev without an API key."""

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        if "Summarize why this order needs attention" in system_prompt:
            return self._summarize_exception(user_prompt)
        return self._parse_planner_note(user_prompt)

    def _parse_planner_note(self, user_prompt: str) -> str:
        note = user_prompt.split("NOTE:\n", 1)[-1]
        actions: list[dict[str, Any]] = []

        if _AMBIGUOUS_RECEIPT.search(note):
            actions.append(
                _clarify_receipt(
                    "DELAY_RECEIPT",
                    "specify which receipt code to update.",
                    0.4,
                    "ambiguous receipt reference — ",
                )
            )
        else:
            actions.extend(_timing_actions(note))
            actions.extend(_routing_actions(note))
            if not actions:
                actions.extend(_incomplete_timing_actions(note))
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
