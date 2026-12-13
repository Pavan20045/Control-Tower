from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from app.core.clock import BUSINESS_TIMEZONE, business_date
from app.repositories import ai_facts as repo
from app.schemas.ai import ShortageInsightItem


def _shortages_by_sku(db: Session, sku_id: int | None) -> dict[int, dict[str, Any]]:
    by_sku: dict[int, dict[str, Any]] = {}
    for plan, line, order, sku in repo.shortage_lines(db, sku_id):
        entry = by_sku.setdefault(
            sku.id,
            {
                "sku_id": sku.id,
                "sku_code": sku.sku_code,
                "sku_name": sku.name,
                "shortage_qty": 0,
                "dates": [],
                "orders": set(),
                "warehouses": set(),
                "line_ids": set(),
                "high_priority": False,
            },
        )
        entry["shortage_qty"] += plan.backordered_qty
        entry["orders"].add(order.order_number)
        entry["line_ids"].add(line.id)
        if order.priority.value == "HIGH":
            entry["high_priority"] = True
        dt = order.requested_ship_date or plan.promised_ship_date
        if dt is not None:
            entry["dates"].append(dt)
        if order.preferred_location_id:
            loc = repo.find_location(db, order.preferred_location_id)
            if loc:
                entry["warehouses"].add(f"{loc.name} ({loc.code})")
    return by_sku


def _mitigations(db: Session, entry: dict[str, Any], min_date: date | None) -> list[str]:
    sid = entry["sku_id"]
    recs: list[str] = []
    for rec in repo.open_receipts(db, sid):
        location = repo.find_location(db, rec.location_id)
        eta = business_date(
            rec.expected_arrival_time, location.timezone if location else BUSINESS_TIMEZONE
        )
        if min_date is not None and eta > min_date:
            recs.append(
                f"Pull forward receipt {rec.receipt_code} "
                f"({rec.remaining_qty} units, ETA {eta.isoformat()}) "
                f"before {min_date.isoformat()}."
            )
    for bal in repo.balances_for(db, [sid]):
        alloc_at_loc = sum(a.qty for a in repo.sku_allocations_at(db, sid, bal.location_id))
        remaining = bal.on_hand_qty - alloc_at_loc
        if remaining > 0:
            loc = repo.find_location(db, bal.location_id)
            loc_label = loc.code if loc else f"LOC-{bal.location_id}"
            recs.append(f"Rebalance {remaining} available units from {loc_label}.")
    if entry["high_priority"] and repo.lower_priority_allocation(db, sid) is not None:
        recs.append("Reprioritize supply currently allocated to lower-priority orders.")
    if not recs:
        recs.append(
            f"Initiate procurement or check alternate supply for {entry['shortage_qty']} units."
        )
    return recs


def _insight_item(db: Session, entry: dict[str, Any]) -> ShortageInsightItem:
    causes = repo.line_exception_types(db, entry["line_ids"]) or ["INSUFFICIENT_SUPPLY"]
    min_date = min(entry["dates"]) if entry["dates"] else None
    risk = (
        "CRITICAL"
        if entry["high_priority"] or entry["shortage_qty"] >= 20
        else "HIGH"
        if entry["shortage_qty"] >= 5
        else "MEDIUM"
    )
    return ShortageInsightItem(
        sku_id=entry["sku_id"],
        sku_code=entry["sku_code"],
        sku_name=entry["sku_name"],
        shortage_qty=entry["shortage_qty"],
        projected_shortage_date=min_date.isoformat() if min_date else None,
        risk_level=risk,
        causes=causes,
        affected_warehouses=sorted(entry["warehouses"]),
        affected_orders=sorted(entry["orders"]),
        recommended_actions=_mitigations(db, entry, min_date),
    )


def build_shortage_insights(db: Session, sku_id: int | None) -> list[ShortageInsightItem]:
    return [_insight_item(db, entry) for entry in _shortages_by_sku(db, sku_id).values()]
