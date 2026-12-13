from typing import Any

from app.schemas.ai import StructuredRecommendation


def _fulfillment_line(ln: dict[str, Any], order: dict[str, Any]) -> dict[str, Any]:
    rem = max(0, ln["requested_qty"] - ln["shipped_qty"])
    oh = ln["on_hand_allocated_qty"]
    inb = ln["inbound_allocated_qty"]
    bo = ln["backordered_qty"]
    denom = rem if rem > 0 else 1
    return {
        "sku_code": ln["sku_code"],
        "product_name": ln["product_name"],
        "requested_qty": ln["requested_qty"],
        "shipped_qty": ln["shipped_qty"],
        "remaining_qty": rem,
        "on_hand_allocated_qty": oh,
        "inbound_allocated_qty": inb,
        "total_allocated_qty": ln["allocated_qty"],
        "backordered_qty": bo,
        "on_hand_pct": round(oh * 100.0 / denom, 1),
        "inbound_pct": round(inb * 100.0 / denom, 1),
        "backordered_pct": round(bo * 100.0 / denom, 1),
        "planned_location": ln["planned_location"],
        "receipt_codes": [s["receipt_code"] for s in ln["inbound_sources"]],
        "expected_arrival_dates": [s["available_date"] for s in ln["inbound_sources"]],
        "requested_ship_date": order["requested_ship_date"],
        "calculated_promised_ship_date": ln["calculated_promised_ship_date"],
        "effective_promised_ship_date": ln["effective_promised_ship_date"],
        "manual_override_reason": ln["manual_override_reason"],
    }


def attach_deterministic_summary_data(validated: Any, facts: dict[str, Any]) -> Any:
    """Populate header, fulfillment_lines, and active_exceptions deterministically from facts."""
    order = facts["order"]
    lines = facts["lines"]
    validated.header = {
        "order_number": order["order_number"],
        "customer_name": order["customer_name"],
        "priority": order["priority"],
        "status": order["status"],
        "products": [f"{ln['product_name']} ({ln['sku_code']})" for ln in lines],
    }
    validated.fulfillment_lines = [_fulfillment_line(ln, order) for ln in lines]
    validated.active_exceptions = [
        {
            "type": e["type"],
            "label": e["type"].replace("_", " ").title(),
            "severity": e["severity"],
            "message": e["message"],
        }
        for e in facts["open_exceptions"]
    ]

    recs = deterministic_recommendations(facts)
    for act in validated.next_best_actions:
        recs.append(
            StructuredRecommendation(
                title=act.split(":", 1)[0].strip()[:80],
                explanation=act,
                expected_benefit="Advisory guidance for planner/customer coordination.",
                limitations="Requires manual external action; no automatic system mutation.",
                category="ADVISORY_ONLY",
            )
        )
    validated.recommendations = recs
    return validated


def _inbound_recommendation(
    r: dict[str, Any], order: dict[str, Any]
) -> StructuredRecommendation | None:
    if r["status"] in ("PLANNED", "IN_TRANSIT"):
        return StructuredRecommendation(
            title=f"Expedite receipt {r['receipt_code']}",
            explanation=(
                f"Receipt {r['receipt_code']} ({r['quantity']} units of {r['sku_code']}) "
                f"is {r['status']} arriving {r['current_arrival_date']}."
            ),
            expected_benefit="Improves promised ship date if supplier can deliver earlier.",
            limitations="Requires confirmed earlier arrival date from supplier.",
            category="NEEDS_INFO",
            action_type="EXPEDITE_RECEIPT",
            params={
                "receipt_code": r["receipt_code"],
                "suggested_reason": (
                    f"AI-assisted expedite of {r['receipt_code']} for {order['order_number']}"
                ),
            },
            missing_fields=["new_expected_arrival_time"],
        )
    elif r["status"] == "CANCELED":
        return StructuredRecommendation(
            title=f"Expedite receipt {r['receipt_code']}",
            explanation=f"Receipt {r['receipt_code']} was canceled.",
            expected_benefit="None — canceled receipts cannot be expedited.",
            limitations="Receipt is in CANCELED status.",
            category="UNAVAILABLE",
            action_type="EXPEDITE_RECEIPT",
            unavailable_reason="Canceled receipts cannot be expedited.",
        )
    return None


def _reassignment_recommendation(
    alt: dict[str, Any], order: dict[str, Any]
) -> StructuredRecommendation:
    return StructuredRecommendation(
        title=f"Reassign fulfillment to {alt['location']}",
        explanation=(
            f"{alt['unallocated_on_hand_qty']} unallocated units of "
            f"{alt['sku_code']} are available at {alt['location']}."
        ),
        expected_benefit="May reduce backordered quantity or improve promised date.",
        limitations=(
            "Subject to single-location-per-line rule and backend strict-improvement check."
        ),
        category="EXECUTABLE",
        action_type="REASSIGN_LOCATION",
        params={
            "suggested_reason": (
                f"AI-assisted reassignment to {alt['location']} for {order['order_number']}"
            )
        },
    )


def deterministic_recommendations(facts: dict[str, Any]) -> list[StructuredRecommendation]:
    """Shared factual recommendations; never invokes the AI provider."""
    order = facts["order"]
    lines = facts["lines"]
    recs: list[StructuredRecommendation] = []
    exc_types = {e["type"] for e in facts["open_exceptions"]}
    total_oh = sum(ln["on_hand_allocated_qty"] for ln in lines)
    if total_oh > 0:
        recs.append(
            StructuredRecommendation(
                title="Ship physically available inventory",
                explanation=(
                    f"{total_oh} units are physically allocated on-hand "
                    "and eligible for immediate shipment."
                ),
                expected_benefit=(
                    "Reduces open demand immediately without waiting for inbound supply."
                ),
                limitations="Remaining backordered or inbound quantities stay open.",
                category="EXECUTABLE",
                action_type="SPLIT_SHIPMENT",
                params={
                    "suggested_reason": f"AI-assisted partial shipment for {order['order_number']}"
                },
            )
        )
    for receipt in facts.get("relevant_receipts", []):
        recommendation = _inbound_recommendation(receipt, order)
        if recommendation is not None:
            recs.append(recommendation)
    if "BACKORDER" in exc_types and facts.get("unallocated_on_hand_elsewhere"):
        recs.append(_reassignment_recommendation(facts["unallocated_on_hand_elsewhere"][0], order))
    return recs
