from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import BUSINESS_TIMEZONE, business_date
from app.engine.reasons import current_location_reason
from app.engine.types import SourceType
from app.models.catalog import Location, Sku
from app.models.exceptions import OrderException
from app.models.orders import Allocation, LinePlan, Order, OrderLine, OrderStatus
from app.models.supply import InventoryBalance, Receipt, ReceiptStatus

ACTIVE_STATUSES = (
    OrderStatus.CONFIRMED,
    OrderStatus.FULFILLING,
    OrderStatus.PARTIALLY_SHIPPED,
)


def build_summary_facts(
    db: Session, order: Order, open_excs: list[OrderException]
) -> dict[str, Any]:
    """Build business-friendly, ID-free facts for AI exception summary."""
    lines = list(
        db.scalars(
            select(OrderLine).where(OrderLine.order_id == order.id, OrderLine.canceled_at.is_(None))
        )
    )
    sku_ids = {ln.sku_id for ln in lines}
    skus = {s.id: s for s in db.scalars(select(Sku).where(Sku.id.in_(sku_ids)))} if sku_ids else {}
    locs = {loc.id: loc for loc in db.scalars(select(Location))}

    plans = {
        p.order_line_id: p
        for p in db.scalars(select(LinePlan).where(LinePlan.order_id == order.id))
    }
    allocs = list(db.scalars(select(Allocation).where(Allocation.order_id == order.id)))

    # Relevant receipts: allocated receipts + any PLANNED/IN_TRANSIT/CANCELED for these SKUs
    sku_receipts = (
        list(
            db.scalars(
                select(Receipt).where(
                    Receipt.sku_id.in_(sku_ids),
                    Receipt.status.in_(
                        [ReceiptStatus.PLANNED, ReceiptStatus.IN_TRANSIT, ReceiptStatus.CANCELED]
                    ),
                )
            )
        )
        if sku_ids
        else []
    )
    rec_by_id = {r.id: r for r in sku_receipts}

    line_items = []
    for ln in lines:
        sku = skus.get(ln.sku_id)
        plan = plans.get(ln.id)
        ln_allocs = [a for a in allocs if a.order_line_id == ln.id]
        on_hand_qty = sum(a.qty for a in ln_allocs if a.source_type == SourceType.ON_HAND)
        inbound_qty = sum(a.qty for a in ln_allocs if a.source_type == SourceType.RECEIPT)
        on_hand_dates = [
            a.available_date.isoformat() for a in ln_allocs if a.source_type == SourceType.ON_HAND
        ]
        loc = locs.get(plan.planned_location_id) if plan and plan.planned_location_id else None
        calc_date = (
            plan.promised_ship_date.isoformat() if plan and plan.promised_ship_date else None
        )
        eff_date = ln.manual_promised_date.isoformat() if ln.manual_promised_date else calc_date
        line_items.append(
            {
                "sku_code": sku.sku_code if sku else "UNKNOWN",
                "product_name": sku.name if sku else "Unknown Product",
                "requested_qty": ln.requested_qty,
                "shipped_qty": ln.shipped_qty,
                "allocated_qty": plan.allocated_qty if plan else 0,
                "on_hand_allocated_qty": on_hand_qty,
                "inbound_allocated_qty": inbound_qty,
                "backordered_qty": plan.backordered_qty if plan else 0,
                "immediately_shippable_qty": on_hand_qty,
                "planned_location": (f"{loc.code} — {loc.name}" if loc else "Unassigned"),
                "earliest_available_shipment_date": min(on_hand_dates) if on_hand_dates else None,
                "calculated_promised_ship_date": calc_date or "Unavailable — insufficient supply",
                "effective_promised_ship_date": eff_date or "Unavailable — insufficient supply",
                "manual_promised_date": (
                    ln.manual_promised_date.isoformat() if ln.manual_promised_date else None
                ),
                "manual_override_reason": ln.manual_override_reason,
                "promise_reason": current_location_reason(
                    plan.promise_reason, loc.code if loc else None
                )
                if plan
                else None,
                "inbound_sources": [
                    {
                        "receipt_code": rec_by_id[a.receipt_id].receipt_code,
                        "qty": a.qty,
                        "available_date": a.available_date.isoformat(),
                    }
                    for a in ln_allocs
                    if a.receipt_id and a.receipt_id in rec_by_id
                ],
            }
        )

    # Competing demand on same SKUs
    competing: list[dict[str, Any]] = []
    if sku_ids:
        other_lines = list(
            db.execute(
                select(OrderLine, Order, LinePlan)
                .join(Order, Order.id == OrderLine.order_id)
                .outerjoin(LinePlan, LinePlan.order_line_id == OrderLine.id)
                .where(
                    OrderLine.sku_id.in_(sku_ids),
                    OrderLine.order_id != order.id,
                    OrderLine.canceled_at.is_(None),
                    Order.status.in_(ACTIVE_STATUSES),
                )
                .order_by(Order.priority, Order.confirmed_at, Order.order_number)
                .limit(15)
            ).all()
        )
        for o_ln, o_ord, o_plan in other_lines:
            sku = skus.get(o_ln.sku_id)
            competing.append(
                {
                    "order_number": o_ord.order_number,
                    "priority": o_ord.priority.value,
                    "confirmed_at": o_ord.confirmed_at.isoformat() if o_ord.confirmed_at else None,
                    "sku_code": sku.sku_code if sku else "UNKNOWN",
                    "requested_qty": o_ln.requested_qty,
                    "allocated_qty": o_plan.allocated_qty if o_plan else 0,
                    "backordered_qty": o_plan.backordered_qty if o_plan else 0,
                }
            )

    # Unallocated on-hand at all locations for these SKUs
    alt_supply: list[dict[str, Any]] = []
    if sku_ids:
        balances = list(
            db.scalars(select(InventoryBalance).where(InventoryBalance.sku_id.in_(sku_ids)))
        )
        all_oh_allocs = list(
            db.scalars(
                select(Allocation).where(
                    Allocation.sku_id.in_(sku_ids),
                    Allocation.source_type == SourceType.ON_HAND,
                )
            )
        )
        alloc_by_sku_loc: dict[tuple[int, int], int] = {}
        for a in all_oh_allocs:
            key = (a.sku_id, a.location_id)
            alloc_by_sku_loc[key] = alloc_by_sku_loc.get(key, 0) + a.qty
        for bal in balances:
            unalloc = max(
                0, bal.on_hand_qty - alloc_by_sku_loc.get((bal.sku_id, bal.location_id), 0)
            )
            if unalloc > 0:
                loc = locs.get(bal.location_id)
                sku = skus.get(bal.sku_id)
                alt_supply.append(
                    {
                        "sku_code": sku.sku_code if sku else "UNKNOWN",
                        "location": f"{loc.code} — {loc.name}" if loc else "Unknown",
                        "unallocated_on_hand_qty": unalloc,
                    }
                )

    receipt_info = []
    for r in sku_receipts:
        sku = skus.get(r.sku_id)
        loc = locs.get(r.location_id)
        zone = loc.timezone if loc else BUSINESS_TIMEZONE
        orig_d = business_date(r.original_expected_arrival_time, zone)
        curr_d = business_date(r.expected_arrival_time, zone)
        receipt_info.append(
            {
                "receipt_code": r.receipt_code,
                "sku_code": sku.sku_code if sku else "UNKNOWN",
                "product_name": sku.name if sku else "Unknown Product",
                "quantity": r.quantity,
                "location": f"{loc.code} — {loc.name}" if loc else "Unknown",
                "status": r.status.value,
                "original_arrival_date": orig_d.isoformat(),
                "current_arrival_date": curr_d.isoformat(),
                "delay_days": max(0, (curr_d - orig_d).days),
            }
        )

    return {
        "order": {
            "order_number": order.order_number,
            "customer_name": order.customer_name,
            "priority": order.priority.value,
            "status": order.status.value,
            "requested_ship_date": (
                order.requested_ship_date.isoformat() if order.requested_ship_date else None
            ),
        },
        "lines": line_items,
        "relevant_receipts": receipt_info,
        "competing_demand": competing,
        "unallocated_on_hand_elsewhere": alt_supply,
        "open_exceptions": [
            {
                "type": e.exception_type.value,
                "severity": e.severity.value,
                "message": e.message,
            }
            for e in open_excs
        ],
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
    fulfillment_lines = []
    for ln in lines:
        rem = max(0, ln["requested_qty"] - ln["shipped_qty"])
        oh = ln["on_hand_allocated_qty"]
        inb = ln["inbound_allocated_qty"]
        bo = ln["backordered_qty"]
        denom = rem if rem > 0 else 1
        fulfillment_lines.append(
            {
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
        )
    validated.fulfillment_lines = fulfillment_lines
    validated.active_exceptions = [
        {
            "type": e["type"],
            "label": e["type"].replace("_", " ").title(),
            "severity": e["severity"],
            "message": e["message"],
        }
        for e in facts["open_exceptions"]
    ]

    from app.schemas.ai import StructuredRecommendation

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
    for r in facts.get("relevant_receipts", []):
        if r["status"] in ("PLANNED", "IN_TRANSIT"):
            recs.append(
                StructuredRecommendation(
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
                            f"AI-assisted expedite of {r['receipt_code']} "
                            f"for {order['order_number']}"
                        ),
                    },
                    missing_fields=["new_expected_arrival_time"],
                )
            )
        elif r["status"] == "CANCELED":
            recs.append(
                StructuredRecommendation(
                    title=f"Expedite receipt {r['receipt_code']}",
                    explanation=f"Receipt {r['receipt_code']} was canceled.",
                    expected_benefit="None — canceled receipts cannot be expedited.",
                    limitations="Receipt is in CANCELED status.",
                    category="UNAVAILABLE",
                    action_type="EXPEDITE_RECEIPT",
                    unavailable_reason="Canceled receipts cannot be expedited.",
                )
            )
    if "BACKORDER" in exc_types and facts.get("unallocated_on_hand_elsewhere"):
        alt = facts["unallocated_on_hand_elsewhere"][0]
        recs.append(
            StructuredRecommendation(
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
        )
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
