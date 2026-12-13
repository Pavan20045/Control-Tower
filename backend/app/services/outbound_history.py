from datetime import date, timedelta, timezone
from typing import Literal

from sqlalchemy.orm import Session

from app.core.clock import business_midnight_utc
from app.core.errors import UnprocessableError
from app.models.audit import AuditLog
from app.models.catalog import Location, Sku
from app.models.orders import OrderStatus, Priority, Shipment
from app.repositories.outbound import (
    ShipmentAuditIndex,
    ShipmentRow,
    read_shipment_audit,
    read_shipment_rows,
    shipment_rows_query,
)
from app.schemas.outbound import OutboundProgress, OutboundShipment, OutboundShipmentHistory


def _shipment_metadata(
    shipment: Shipment, sku: Sku, location: Location, events: list[AuditLog]
) -> tuple[str | None, str | None, Literal["FULL", "PARTIAL"] | None]:
    """Attach only matching, attributable audit metadata; do not guess for old rows."""
    generic = [event for event in events if event.action == "ORDER_SHIP"]
    splits = [event for event in events if event.action == "ACTION_SPLIT_SHIPMENT"]
    if len(generic) != 1 or len(splits) > 1:
        return None, None, None
    snapshot = generic[0].after_json or {}
    lines = snapshot.get("shipment_lines")
    if not isinstance(lines, list) or not any(
        isinstance(line, dict)
        and line.get("sku_code") == sku.sku_code
        and line.get("warehouse_code") == location.code
        and line.get("shipped_qty") == shipment.qty
        for line in lines
    ):
        return None, None, None
    status = snapshot.get("status")
    shipment_type: Literal["FULL", "PARTIAL"] | None
    if status == OrderStatus.SHIPPED.value:
        shipment_type = "FULL"
    elif status == OrderStatus.PARTIALLY_SHIPPED.value:
        shipment_type = "PARTIAL"
    else:
        shipment_type = None
    if splits:
        if splits[0].after_json != snapshot:
            return None, None, None
        return splits[0].reason, splits[0].action, shipment_type
    return generic[0].reason, generic[0].action, shipment_type


def _display_shipment(row: ShipmentRow, audit: ShipmentAuditIndex) -> OutboundShipment:
    shipment, order, line, sku, location = row
    reason, action, shipment_type = _shipment_metadata(
        shipment,
        sku,
        location,
        audit.get((shipment.order_id, shipment.shipped_at, shipment.actor), []),
    )
    return OutboundShipment(
        id=shipment.id,
        order_id=order.id,
        order_number=order.order_number,
        customer_name=order.customer_name,
        priority=order.priority,
        progress=(
            OutboundProgress.SHIPPED
            if order.status == OrderStatus.SHIPPED
            else OutboundProgress.PARTIALLY_SHIPPED
        ),
        line_id=line.id,
        sku_code=sku.sku_code,
        product_name=sku.name,
        warehouse_id=location.id,
        warehouse_code=location.code,
        warehouse_name=location.name,
        qty=shipment.qty,
        shipped_at=shipment.shipped_at.replace(tzinfo=timezone.utc),
        actor=shipment.actor,
        reason=reason,
        action_type=action,
        shipment_type=shipment_type,
    )


def get_outbound_shipments(
    db: Session,
    *,
    q: str | None,
    location_id: int | None,
    sku_id: int | None,
    priority: Priority | None,
    progress: OutboundProgress | None,
    order_id: int | None,
    date_from: date | None,
    date_to: date | None,
    page: int,
    page_size: int,
) -> OutboundShipmentHistory:
    """Read shipment history without deriving dates or quantities from allocations."""
    if date_from and date_to and date_from > date_to:
        raise UnprocessableError("date_from must be on or before date_to")
    if progress == OutboundProgress.NOT_SHIPPED:
        return OutboundShipmentHistory(shipments=[], total=0, page=page, page_size=page_size)

    try:
        from_utc = business_midnight_utc(date_from) if date_from is not None else None
        until_utc = (
            business_midnight_utc(date_to + timedelta(days=1))
            if date_to is not None and date_to < date.max
            else None
        )
    except (OverflowError, ValueError) as error:
        raise UnprocessableError("Shipment date is outside the supported range") from error
    stmt = shipment_rows_query(
        q=q,
        location_id=location_id,
        sku_id=sku_id,
        priority=priority,
        progress=progress,
        order_id=order_id,
        from_utc=from_utc,
        until_utc=until_utc,
    )
    total, rows = read_shipment_rows(db, stmt, page, page_size)
    audit = read_shipment_audit(db, rows)
    history = [_display_shipment(row, audit) for row in rows]
    return OutboundShipmentHistory(shipments=history, total=total, page=page, page_size=page_size)
