from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.core.clock import BUSINESS_TIMEZONE, business_date, today_business
from app.models.catalog import Location
from app.models.exceptions import OrderException
from app.models.orders import Allocation, Order, OrderLine, OrderStatus, Shipment
from app.repositories import ai_facts as repo


@dataclass
class CustomerDraftFacts:
    lines: list[dict[str, Any]] = field(default_factory=list)
    receipt_etas: list[str] = field(default_factory=list)
    active_line_ids: set[int] = field(default_factory=set)
    allocated_on_hand: int = 0
    totals: dict[str, int] = field(
        default_factory=lambda: dict.fromkeys(
            ("ordered", "shipped", "outstanding", "allocated", "backordered", "canceled"), 0
        )
    )


def _historical_shipments(db: Session, shipments: list[Shipment]) -> list[dict[str, Any]]:
    actual_shipments: list[dict[str, Any]] = []
    for shipment in shipments:
        location = repo.find_location(db, shipment.location_id)
        actual_shipments.append(
            {
                "qty": shipment.qty,
                "shipped_date": business_date(
                    shipment.shipped_at, location.timezone if location else BUSINESS_TIMEZONE
                ).isoformat(),
                "location_code": location.code if location else None,
                "location_name": location.name if location else None,
            }
        )
    return actual_shipments


def _inbound_source(
    db: Session,
    allocation: Allocation,
    location: Location | None,
    code: str,
    receipt_id: int,
) -> dict[str, Any]:
    receipt = repo.find_receipt(db, receipt_id)
    eta = (
        business_date(
            receipt.expected_arrival_time,
            location.timezone if location else BUSINESS_TIMEZONE,
        )
        if receipt
        else allocation.available_date
    ).isoformat()
    return {
        "type": "RECEIPT",
        "qty": allocation.qty,
        "location_code": code,
        "location_name": location.name if location else None,
        "receipt_code": receipt.receipt_code if receipt else "receipt not recorded",
        "eta": eta,
    }


def _remaining_supply(db: Session, line_id: int, draft: CustomerDraftFacts) -> list[dict[str, Any]]:
    sources: list[dict[str, Any]] = []
    for allocation in repo.line_allocations(db, line_id):
        location = repo.find_location(db, allocation.location_id)
        code = location.code if location else "warehouse not recorded"
        if allocation.source_type.value == "ON_HAND":
            draft.allocated_on_hand += allocation.qty
            sources.append(
                {
                    "type": "ON_HAND",
                    "qty": allocation.qty,
                    "location_code": code,
                    "location_name": location.name if location else None,
                    "date": allocation.available_date.isoformat(),
                }
            )
        elif allocation.receipt_id is not None:
            source = _inbound_source(db, allocation, location, code, allocation.receipt_id)
            draft.receipt_etas.append(source["eta"])
            sources.append(source)
    return sources


def _add_line(
    db: Session,
    order: Order,
    line: OrderLine,
    shipments: list[Shipment],
    draft: CustomerDraftFacts,
) -> None:
    sku = repo.find_sku(db, line.sku_id)
    actual_shipments = _historical_shipments(db, shipments)
    shipped = sum(shipment.qty for shipment in shipments)
    unshipped = max(0, line.requested_qty - shipped)
    canceled = unshipped if line.canceled_at or order.status == OrderStatus.CANCELED else 0
    outstanding = unshipped - canceled
    plan = repo.line_plan(db, line.id) if outstanding else None
    sources: list[dict[str, Any]] = []
    if outstanding:
        draft.active_line_ids.add(line.id)
        sources = _remaining_supply(db, line.id, draft)
    quantities = {
        "ordered": line.requested_qty,
        "shipped": shipped,
        "outstanding": outstanding,
        "allocated": plan.allocated_qty if plan else 0,
        "backordered": plan.backordered_qty if plan else 0,
        "canceled": canceled,
    }
    for key, qty in quantities.items():
        draft.totals[key] += qty
    promise = (line.manual_promised_date or plan.promised_ship_date) if plan else None
    draft.lines.append(
        {
            "sku_code": sku.sku_code if sku else "SKU not recorded",
            "product_name": sku.name if sku else None,
            **quantities,
            "shipments": actual_shipments,
            "remaining_promised_date": promise.isoformat() if promise else None,
            "remaining_supply": sources,
        }
    )


def _describe_customer_risk(
    order: Order,
    draft: CustomerDraftFacts,
    open_exceptions: list[OrderException],
) -> dict[str, Any]:
    active_line_ids = draft.active_line_ids
    totals = draft.totals
    allocated_on_hand = draft.allocated_on_hand
    receipt_etas = draft.receipt_etas
    line_facts = draft.lines
    current_exceptions = [e for e in open_exceptions if e.order_line_id in active_line_ids]
    risk = list(dict.fromkeys(e.message for e in current_exceptions if e.message))
    if not risk and totals["backordered"]:
        risk.append("Some outstanding units do not have allocated supply yet.")
    options: list[str] = []
    if allocated_on_hand:
        options.append(
            f"Ask whether a separate dispatch of the {allocated_on_hand} remaining "
            "on-hand allocated units would help. They have not shipped yet."
        )
    if receipt_etas:
        options.append("Wait for the incoming stock and confirm dispatch once it is available.")
    if not options and totals["outstanding"]:
        options.append(
            "Ask the planning team to check alternative supply before committing to a date."
        )
    today = today_business()
    upcoming = [eta for eta in receipt_etas if eta >= today.isoformat()]
    next_update_date = (
        min(upcoming, default=(today + timedelta(days=1)).isoformat())
        if totals["outstanding"]
        else None
    )
    return {
        "order_number": order.order_number,
        "customer_name": order.customer_name,
        "order_status": order.status.value,
        "requested_ship_date": (
            order.requested_ship_date.isoformat() if order.requested_ship_date else None
        ),
        "totals": totals,
        "open_exception_types": sorted({e.exception_type.value for e in current_exceptions}),
        "risk": risk,
        "options": options,
        "next_update_date": next_update_date,
        "lines": line_facts,
    }


def build_customer_message_facts(db: Session, order: Order) -> dict[str, Any]:
    lines = repo.all_order_lines(db, order.id)
    open_exceptions = repo.open_exceptions(db, order.id, ordered=True)
    shipments_by_line: dict[int, list[Shipment]] = {}
    for shipment in repo.order_shipments(db, order.id):
        shipments_by_line.setdefault(shipment.order_line_id, []).append(shipment)
    draft = CustomerDraftFacts()
    for line in lines:
        _add_line(db, order, line, shipments_by_line.get(line.id, []), draft)
    return _describe_customer_risk(order, draft, open_exceptions)


def _describe_line(line: dict[str, Any]) -> list[str]:
    parts: list[str] = []
    sku = line["sku_code"]
    product = f"{line['product_name']} ({sku})" if line["product_name"] else sku
    parts.append(
        f"- {product}: ordered {line['ordered']}, shipped {line['shipped']}, "
        f"outstanding {line['outstanding']}, allocated {line['allocated']}, "
        f"backordered {line['backordered']}."
    )
    for shipment in line["shipments"]:
        code, name = shipment["location_code"], shipment["location_name"]
        location = f"{code} ({name})" if code and name else code or name or "warehouse not recorded"
        parts.append(
            f"  Shipped {shipment['qty']} {'unit' if shipment['qty'] == 1 else 'units'} "
            f"from {location} on {shipment['shipped_date']}."
        )
    if not line["outstanding"]:
        return parts
    for source in line["remaining_supply"]:
        code = source["location_code"]
        if source["type"] == "ON_HAND":
            desc = f"{source['qty']} on-hand at {code} (available {source['date']})"
        else:
            desc = f"{source['qty']} from {source['receipt_code']} at {code} (ETA {source['eta']})"
        if source["location_name"]:
            desc += f" — {source['location_name']}"
        parts.append(f"  Remaining allocated supply (not shipped): {desc}.")
    if line["remaining_promised_date"]:
        parts.append(
            f"  Current ship promise for outstanding units: {line['remaining_promised_date']}."
        )
    else:
        parts.append("  No confirmed ship date for the outstanding units yet.")
    return parts


def format_customer_message_details(facts: dict[str, Any]) -> str:
    totals = facts["totals"]
    parts = [
        "Details:",
        f"Order {facts['order_number']} status:",
        f"Order quantities: ordered {totals['ordered']}, shipped {totals['shipped']}, "
        f"outstanding {totals['outstanding']}; allocated for remaining dispatch "
        f"{totals['allocated']}, backordered {totals['backordered']}.",
    ]
    if facts["requested_ship_date"]:
        parts.append(f"Requested ship date: {facts['requested_ship_date']}.")
    if totals["canceled"]:
        parts.append(f"Canceled and no longer outstanding: {totals['canceled']} units.")
    for line in facts["lines"]:
        parts.extend(_describe_line(line))
    if facts["risk"]:
        parts.append("Risk: " + " ".join(facts["risk"]))
    if facts["options"]:
        parts.append("Options: " + " ".join(facts["options"]))
    if facts["next_update_date"]:
        parts.append(f"Next update: {facts['next_update_date']}.")
    return "\n".join(parts)
