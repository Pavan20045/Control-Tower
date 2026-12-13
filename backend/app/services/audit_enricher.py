from typing import Any
from urllib.parse import quote, urlencode

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit import AuditLog
from app.models.catalog import Location, Sku
from app.models.orders import Order, OrderLine
from app.models.supply import Receipt

ACTION_LABELS: dict[str, str] = {
    "ORDER_CREATE": "Order Created",
    "ORDER_CONFIRM": "Order Confirmed",
    "ORDER_RELEASE": "Order Released",
    "ORDER_SHIP": "Order Shipped",
    "ORDER_CANCEL": "Order Canceled",
    "ORDER_UPDATE": "Order Updated",
    "ORDER_LINE_ADD": "Order Line Added",
    "ORDER_LINE_UPDATE": "Order Line Updated",
    "ORDER_LINE_DELETE": "Order Line Removed",
    "INVENTORY_ADJUST": "Inventory Adjusted",
    "RECEIPT_CREATE": "Receipt Created",
    "RECEIPT_UPDATE": "Receipt Updated",
    "RECEIPT_SHIP_IN_TRANSIT": "Receipt Marked In Transit",
    "RECEIPT_RECEIVE": "Receipt Received",
    "PO_RECEIVE": "Purchase Order Receipt Recorded",
    "PO_RECEIPT_ETA": "Purchase Order Receipt ETA Updated",
    "PO_STATUS_CHANGE": "Purchase Order Status Changed",
    "RECEIPT_CANCEL": "Receipt Canceled",
    "EXPEDITE_RECEIPT": "Receipt Expedited",
    "ACTION_EXPEDITE_RECEIPT": "Receipt Expedited",
    "REASSIGN_LOCATION": "Fulfillment Location Reassigned",
    "ACTION_REASSIGN_LOCATION": "Fulfillment Location Reassigned",
    "OVERRIDE_PROMISED_DATE": "Promised Date Overridden",
    "ACTION_OVERRIDE_PROMISED_DATE": "Promised Date Overridden",
    "SPLIT_SHIPMENT": "Partial Shipment Recorded",
    "ACTION_SPLIT_SHIPMENT": "Partial Shipment Recorded",
    "AI_PROPOSAL_CONFIRM": "AI Proposal Approved and Applied",
    "AI_PROPOSAL_REJECT": "AI Proposal Rejected",
    "SKU_CREATE": "SKU Created",
    "SKU_UPDATE": "SKU Updated",
    "LOCATION_CREATE": "Location Created",
    "LOCATION_UPDATE": "Location Updated",
}


def _order_link(order_number: str) -> str:
    if order_number in (".", ".."):
        return f"/orders/by-number?{urlencode({'number': order_number})}"
    by_number = "?by=number" if order_number.isascii() and order_number.isdecimal() else ""
    return f"/orders/{quote(order_number, safe='')}{by_number}"


def enrich_audit_logs(db: Session, rows: list[AuditLog]) -> list[dict[str, Any]]:
    """Batch-resolve business identifiers and deterministic summaries without N+1 queries."""
    if not rows:
        return []

    order_ids = {r.entity_id for r in rows if r.entity_type == "order"}
    receipt_ids = {r.entity_id for r in rows if r.entity_type == "receipt"}
    sku_ids = {r.entity_id for r in rows if r.entity_type == "sku"}
    loc_ids = {r.entity_id for r in rows if r.entity_type == "location"}
    line_ids = {r.entity_id for r in rows if r.entity_type == "order_line"}

    lines = (
        {ln.id: ln for ln in db.scalars(select(OrderLine).where(OrderLine.id.in_(line_ids)))}
        if line_ids
        else {}
    )
    order_ids.update(line.order_id for line in lines.values())
    orders = (
        {o.id: o for o in db.scalars(select(Order).where(Order.id.in_(order_ids)))}
        if order_ids
        else {}
    )
    receipts = (
        {rc.id: rc for rc in db.scalars(select(Receipt).where(Receipt.id.in_(receipt_ids)))}
        if receipt_ids
        else {}
    )
    skus = {s.id: s for s in db.scalars(select(Sku).where(Sku.id.in_(sku_ids)))} if sku_ids else {}
    locs = (
        {loc.id: loc for loc in db.scalars(select(Location).where(Location.id.in_(loc_ids)))}
        if loc_ids
        else {}
    )
    result: list[dict[str, Any]] = []
    for r in rows:
        label = f"{r.entity_type} #{r.entity_id}"
        link: str | None = None
        if r.entity_type == "order" and r.entity_id in orders:
            label = orders[r.entity_id].order_number
            link = _order_link(label)
        elif r.entity_type == "receipt" and r.entity_id in receipts:
            label = receipts[r.entity_id].receipt_code
            link = "/supply?" + urlencode({"tab": "receipts", "receipt": label})
        elif r.entity_type == "sku" and r.entity_id in skus:
            s = skus[r.entity_id]
            label = f"{s.sku_code} — {s.name}"
            link = f"/skus/{r.entity_id}"
        elif r.entity_type == "location" and r.entity_id in locs:
            loc = locs[r.entity_id]
            label = f"{loc.code} — {loc.name}"
            link = f"/locations/{r.entity_id}"
        elif r.entity_type == "order_line" and r.entity_id in lines:
            ln = lines[r.entity_id]
            order = orders.get(ln.order_id)
            if order is not None:
                label = f"Order {order.order_number} / SKU #{ln.sku_id}"
                link = _order_link(order.order_number)
        elif r.entity_type == "ai_proposal":
            label = f"AI Proposal #{r.entity_id}"
            link = "/ai"

        act_label = ACTION_LABELS.get(r.action, r.action.replace("_", " ").title())
        if r.action == "ORDER_SHIP" and (r.after_json or {}).get("status") == "PARTIALLY_SHIPPED":
            act_label = "Partial Dispatch Recorded"
        summary = f"{act_label}: {label}."
        result.append(
            {
                "id": r.id,
                "actor": r.actor,
                "role": r.role,
                "action": r.action,
                "entity_type": r.entity_type,
                "entity_id": r.entity_id,
                "before_json": r.before_json,
                "after_json": r.after_json,
                "reason": r.reason,
                "request_id": r.request_id,
                "created_at": r.created_at,
                "entity_label": label,
                "activity_label": act_label,
                "summary": summary,
                "related_link": link,
            }
        )
    return result
