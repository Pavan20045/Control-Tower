from typing import Any

from sqlalchemy.orm import Session

from app.core.clock import BUSINESS_TIMEZONE, business_date
from app.engine.reasons import current_location_reason
from app.engine.types import SourceType
from app.models.catalog import Location, Sku
from app.models.exceptions import OrderException
from app.models.orders import Allocation, LinePlan, Order, OrderLine
from app.models.supply import InventoryBalance, Receipt, ReceiptStatus
from app.repositories import ai_facts as repo
from app.services.ai_exception_advice import (
    attach_deterministic_summary_data as attach_deterministic_summary_data,
)
from app.services.ai_exception_advice import (
    deterministic_recommendations as deterministic_recommendations,
)


def _line_fact(
    ln: OrderLine,
    sku: Sku | None,
    plan: LinePlan | None,
    allocs: list[Allocation],
    locs: dict[int, Location],
    rec_by_id: dict[int, Receipt],
) -> dict[str, Any]:
    ln_allocs = [a for a in allocs if a.order_line_id == ln.id]
    on_hand_qty = sum(a.qty for a in ln_allocs if a.source_type == SourceType.ON_HAND)
    inbound_qty = sum(a.qty for a in ln_allocs if a.source_type == SourceType.RECEIPT)
    on_hand_dates = [
        a.available_date.isoformat() for a in ln_allocs if a.source_type == SourceType.ON_HAND
    ]
    loc = locs.get(plan.planned_location_id) if plan and plan.planned_location_id else None
    calc_date = plan.promised_ship_date.isoformat() if plan and plan.promised_ship_date else None
    eff_date = ln.manual_promised_date.isoformat() if ln.manual_promised_date else calc_date
    return {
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
        "promise_reason": current_location_reason(plan.promise_reason, loc.code if loc else None)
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


def _competing_demand(
    records: list[tuple[OrderLine, Order, LinePlan | None]],
    skus: dict[int, Sku],
) -> list[dict[str, Any]]:
    competing = []
    for o_ln, o_ord, o_plan in records:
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
    return competing


def _alternate_supply(
    balances: list[InventoryBalance],
    allocs: list[Allocation],
    skus: dict[int, Sku],
    locs: dict[int, Location],
) -> list[dict[str, Any]]:
    alt_supply = []
    alloc_by_sku_loc: dict[tuple[int, int], int] = {}
    for a in allocs:
        key = (a.sku_id, a.location_id)
        alloc_by_sku_loc[key] = alloc_by_sku_loc.get(key, 0) + a.qty
    for bal in balances:
        unalloc = max(0, bal.on_hand_qty - alloc_by_sku_loc.get((bal.sku_id, bal.location_id), 0))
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
    return alt_supply


def _receipt_fact_quantity(receipt: Receipt) -> int:
    if receipt.status == ReceiptStatus.RECEIVED:
        return receipt.received_qty
    if receipt.status == ReceiptStatus.CANCELED:
        return receipt.unreceived_qty
    return receipt.remaining_qty


def _receipt_info(
    sku_receipts: list[Receipt],
    skus: dict[int, Sku],
    locs: dict[int, Location],
) -> list[dict[str, Any]]:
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
                "quantity": _receipt_fact_quantity(r),
                "received_qty": r.received_qty,
                "remaining_qty": r.remaining_qty,
                "location": f"{loc.code} — {loc.name}" if loc else "Unknown",
                "status": r.status.value,
                "original_arrival_date": orig_d.isoformat(),
                "current_arrival_date": curr_d.isoformat(),
                "delay_days": max(0, (curr_d - orig_d).days),
            }
        )
    return receipt_info


def build_summary_facts(
    db: Session, order: Order, open_excs: list[OrderException]
) -> dict[str, Any]:
    """Build business-friendly, ID-free facts for AI exception summary."""
    lines = repo.summary_lines(db, order.id)
    sku_ids = {line.sku_id for line in lines}
    skus, locs = repo.summary_catalog(db, sku_ids)
    plans = repo.summary_plans(db, order.id)
    allocs = repo.summary_allocations(db, order.id)
    sku_receipts = repo.summary_receipts(db, sku_ids)
    rec_by_id = {r.id: r for r in sku_receipts}
    line_items = [
        _line_fact(line, skus.get(line.sku_id), plans.get(line.id), allocs, locs, rec_by_id)
        for line in lines
    ]
    competing = _competing_demand(repo.competing_records(db, order.id, sku_ids), skus)
    alt_supply = (
        _alternate_supply(
            repo.balances_for(db, sku_ids), repo.on_hand_allocations(db, sku_ids), skus, locs
        )
        if sku_ids
        else []
    )
    receipt_info = _receipt_info(sku_receipts, skus, locs)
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
