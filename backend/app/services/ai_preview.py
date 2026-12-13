import json
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import User
from app.core.clock import BUSINESS_TIMEZONE, warehouse_days_later, warehouse_time
from app.core.db_identifiers import identifier_in, identifier_matches
from app.models.catalog import Location, Sku
from app.models.exceptions import OrderException
from app.models.orders import LinePlan, Order, OrderLine, OrderStatus
from app.models.supply import InventoryBalance, Receipt, ReceiptStatus
from app.schemas.actions import (
    ExpediteReceiptRequest,
    OverridePromisedDateRequest,
    ReassignLocationRequest,
    SplitShipmentRequest,
)
from app.schemas.ai import AIActionRaw, AIActionType
from app.schemas.supply import ReceiptUpdate
from app.services.actions import PlannerActionService
from app.services.supply import SupplyService


def build_planner_context(db: Session, note: str) -> str:
    """Build JSON context of locations, active receipts, and mentioned + active orders."""
    locations = list(db.scalars(select(Location).order_by(Location.code)))
    locs = [loc.code for loc in locations]
    zone_for_location = {loc.id: loc.timezone for loc in locations}
    mentioned = {m.lstrip("#") for m in re.findall(r"#?([A-Za-z0-9_-]+)", note)}
    named_receipts = (
        list(db.scalars(select(Receipt).where(identifier_in(db, Receipt.receipt_code, mentioned))))
        if mentioned
        else []
    )
    active_receipts = list(
        db.scalars(
            select(Receipt)
            .where(Receipt.status.in_([ReceiptStatus.PLANNED, ReceiptStatus.IN_TRANSIT]))
            .limit(100)
        )
    )
    seen_rec_ids: set[int] = set()
    recs = []
    for r in [*named_receipts, *active_receipts]:
        if r.id not in seen_rec_ids:
            seen_rec_ids.add(r.id)
            recs.append(
                {
                    "receipt_code": r.receipt_code,
                    "status": r.status.value,
                    "eta": warehouse_time(
                        r.expected_arrival_time,
                        zone_for_location.get(r.location_id, BUSINESS_TIMEZONE),
                    ).isoformat(),
                }
            )
    named_orders = (
        list(db.scalars(select(Order).where(identifier_in(db, Order.order_number, mentioned))))
        if mentioned
        else []
    )
    active_orders = list(
        db.scalars(
            select(Order)
            .where(
                Order.status.in_(
                    [OrderStatus.CONFIRMED, OrderStatus.FULFILLING, OrderStatus.PARTIALLY_SHIPPED]
                )
            )
            .limit(100)
        )
    )
    seen_ids: set[int] = set()
    combined: list[Order] = []
    for o in [*named_orders, *active_orders]:
        if o.id not in seen_ids:
            seen_ids.add(o.id)
            combined.append(o)

    sku_map = {s.id: s.sku_code for s in db.scalars(select(Sku))}
    orders_ctx = []
    for o in combined:
        lines = list(
            db.scalars(
                select(OrderLine).where(OrderLine.order_id == o.id, OrderLine.canceled_at.is_(None))
            )
        )
        orders_ctx.append(
            {
                "order_number": o.order_number,
                "status": o.status.value,
                "sku_codes": [sku_map.get(ln.sku_id, "") for ln in lines],
            }
        )
    return (
        f"CONTEXT:\n{json.dumps({'locations': locs, 'receipts': recs, 'orders': orders_ctx})}\n"
        f"NOTE:\n{note}"
    )


def resolve_action(db: Session, raw: AIActionRaw) -> dict[str, Any]:
    """Resolve entity codes against the DB; flag unknown/ambiguous/low-confidence actions."""
    out: dict[str, Any] = raw.model_dump(mode="json")
    out["applicable"] = True
    out["reason_unapplicable"] = None

    if raw.confidence < 0.5:
        out["applicable"] = False
        out["reason_unapplicable"] = "Confidence below 0.5"
        return out

    if raw.type in (AIActionType.DELAY_RECEIPT, AIActionType.EXPEDITE_RECEIPT):
        rec = (
            db.scalar(
                select(Receipt).where(
                    identifier_matches(db, Receipt.receipt_code, raw.receipt_code)
                )
            )
            if raw.receipt_code
            else None
        )
        if not rec:
            out["applicable"] = False
            out["reason_unapplicable"] = f"Unknown receipt_code: {raw.receipt_code}"
            return out
        out["receipt_id"] = rec.id
        out["sku_id"] = rec.sku_id
        return out

    ord_num = raw.order_number.lstrip("#") if raw.order_number else None
    order = (
        db.scalar(select(Order).where(identifier_matches(db, Order.order_number, ord_num)))
        if ord_num
        else None
    )
    if not order:
        out["applicable"] = False
        out["reason_unapplicable"] = f"Unknown order_number: {raw.order_number}"
        return out
    out["order_id"] = order.id

    lines = list(
        db.scalars(
            select(OrderLine).where(OrderLine.order_id == order.id, OrderLine.canceled_at.is_(None))
        )
    )
    if raw.type == AIActionType.SPLIT_SHIPMENT:
        out["sku_ids"] = [ln.sku_id for ln in lines]
        return out

    target_line: OrderLine | None = None
    if raw.sku_code:
        sku = db.scalar(select(Sku).where(identifier_matches(db, Sku.sku_code, raw.sku_code)))
        if sku:
            matching_lines = [line for line in lines if line.sku_id == sku.id]
            if len(matching_lines) == 1:
                target_line = matching_lines[0]
    elif len(lines) == 1:
        target_line = lines[0]

    if not target_line:
        out["applicable"] = False
        out["reason_unapplicable"] = "Ambiguous or unknown order line"
        return out

    out["line_id"] = target_line.id
    out["sku_id"] = target_line.sku_id

    if raw.type == AIActionType.REASSIGN_LOCATION:
        loc = (
            db.scalar(
                select(Location).where(identifier_matches(db, Location.code, raw.location_code))
            )
            if raw.location_code
            else None
        )
        if not loc:
            out["applicable"] = False
            out["reason_unapplicable"] = f"Unknown location_code: {raw.location_code}"
            return out
        out["location_id"] = loc.id
    return out


def apply_one_action(db: Session, act: dict[str, Any], user: User, proposal_id: int | None) -> None:
    """Apply a single resolved AI action through the real service layer without committing."""
    prefix = f"AI proposal #{proposal_id}: " if proposal_id else "AI preview: "
    reason = f"{prefix}{act['explanation']}"
    atype = AIActionType(act["type"])

    if atype == AIActionType.DELAY_RECEIPT:
        rec = db.get(Receipt, act["receipt_id"])
        assert rec is not None
        loc = db.get(Location, rec.location_id)
        new_eta = warehouse_days_later(
            rec.expected_arrival_time,
            int(act.get("days") or 0),
            loc.timezone if loc else BUSINESS_TIMEZONE,
        )
        SupplyService(db).update_receipt(
            rec.id,
            ReceiptUpdate(expected_arrival_time=new_eta, reason=reason, version=rec.version),
            user=user,
        )
    elif atype == AIActionType.EXPEDITE_RECEIPT:
        rec = db.get(Receipt, act["receipt_id"])
        assert rec is not None
        loc = db.get(Location, rec.location_id)
        new_eta = warehouse_days_later(
            rec.expected_arrival_time,
            -int(act.get("days") or 0),
            loc.timezone if loc else BUSINESS_TIMEZONE,
        )
        PlannerActionService(db).expedite_receipt(
            ExpediteReceiptRequest(
                receipt_id=rec.id,
                receipt_version=rec.version,
                new_expected_arrival_time=new_eta,
                reason=reason,
            ),
            user=user,
        )
    elif atype == AIActionType.REASSIGN_LOCATION:
        order = db.get(Order, act["order_id"])
        assert order is not None
        PlannerActionService(db).reassign_location(
            ReassignLocationRequest(
                order_id=order.id,
                order_version=order.version,
                line_id=act["line_id"],
                location_id=act["location_id"],
                reason=reason,
            ),
            user=user,
        )
    elif atype == AIActionType.OVERRIDE_PROMISED_DATE:
        order = db.get(Order, act["order_id"])
        assert order is not None
        PlannerActionService(db).override_promised_date(
            OverridePromisedDateRequest(
                order_id=order.id,
                order_version=order.version,
                line_id=act["line_id"],
                promised_date=act.get("date"),
                reason=reason,
            ),
            user=user,
        )
    elif atype == AIActionType.SPLIT_SHIPMENT:
        order = db.get(Order, act["order_id"])
        assert order is not None
        PlannerActionService(db).split_shipment(
            SplitShipmentRequest(order_id=order.id, order_version=order.version, reason=reason),
            user=user,
        )
    db.flush()


def collect_sku_ids(actions: list[dict[str, Any]]) -> set[int]:
    sku_ids: set[int] = set()
    for a in actions:
        if not a.get("applicable"):
            continue
        if "sku_id" in a:
            sku_ids.add(int(a["sku_id"]))
        for sid in a.get("sku_ids", []):
            sku_ids.add(int(sid))
    return sku_ids


def snapshot_versions_and_plans(
    db: Session, actions: list[dict[str, Any]], extra_sku_ids: set[int] | None = None
) -> tuple[dict[str, int], dict[int, dict[str, Any]]]:
    """Capture versions of affected orders/receipts/balances and current line plans."""
    versions: dict[str, int] = {}
    sku_ids = collect_sku_ids(actions) | (extra_sku_ids or set())
    for a in actions:
        if not a.get("applicable"):
            continue
        if "receipt_id" in a:
            r = db.get(Receipt, a["receipt_id"])
            if r:
                versions[f"receipt:{r.id}"] = r.version
        if "order_id" in a:
            o = db.get(Order, a["order_id"])
            if o:
                versions[f"order:{o.id}"] = o.version
    if sku_ids:
        for bal in db.scalars(select(InventoryBalance).where(InventoryBalance.sku_id.in_(sku_ids))):
            versions[f"balance:{bal.id}"] = bal.version

    plans: dict[int, dict[str, Any]] = {}
    if sku_ids:
        for lp in db.scalars(select(LinePlan).where(LinePlan.sku_id.in_(sku_ids))):
            excs = sorted(
                db.scalars(
                    select(OrderException.exception_type).where(
                        OrderException.order_line_id == lp.order_line_id,
                        OrderException.resolved_at.is_(None),
                    )
                ),
                key=lambda e: e.value,
            )
            plans[lp.order_line_id] = {
                "line_id": lp.order_line_id,
                "location_id": lp.planned_location_id,
                "allocated": lp.allocated_qty,
                "backordered": lp.backordered_qty,
                "promised_date": (
                    lp.promised_ship_date.isoformat() if lp.promised_ship_date else None
                ),
                "exceptions": [e.value for e in excs],
            }
    return versions, plans


def diff_plans(
    before_plans: dict[int, dict[str, Any]], after_plans: dict[int, dict[str, Any]]
) -> list[dict[str, Any]]:
    preview = []
    for lid in sorted(set(before_plans) | set(after_plans)):
        b = before_plans.get(lid)
        a = after_plans.get(lid)
        if b != a:
            preview.append({"line_id": lid, "before": b, "after": a})
    return preview


def run_preview_savepoint(
    db: Session, actions: list[dict[str, Any]], indices: list[int], user: User
) -> tuple[dict[str, int], list[dict[str, Any]]]:
    """Run selected actions inside a rolled-back savepoint and return versions + diff preview."""
    all_skus = collect_sku_ids(actions)
    _, before_plans = snapshot_versions_and_plans(db, actions, extra_sku_ids=all_skus)

    sp = db.begin_nested()
    try:
        for idx in indices:
            if idx < 0 or idx >= len(actions):
                continue
            act = actions[idx]
            if not act.get("applicable"):
                continue
            try:
                apply_one_action(db, act, user, proposal_id=None)
            except Exception as exc:
                act["applicable"] = False
                act["reason_unapplicable"] = str(exc)
        _, after_plans = snapshot_versions_and_plans(db, actions, extra_sku_ids=all_skus)
    finally:
        sp.rollback()

    versions, _ = snapshot_versions_and_plans(db, actions)
    return versions, diff_plans(before_plans, after_plans)
