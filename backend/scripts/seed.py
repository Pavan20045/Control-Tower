from datetime import datetime, time, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core.auth import Role, User
from app.core.clock import today_utc
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.database import engine as default_engine
from app.models.orders import Order, OrderLine, Priority
from app.schemas.actions import OverridePromisedDateRequest
from app.schemas.catalog import LocationCreate, SkuCreate
from app.schemas.orders import (
    OrderCancelRequest,
    OrderCreate,
    OrderLineCreate,
    OrderShipRequest,
    ShipLineItem,
)
from app.schemas.supply import (
    InventoryAdjustRequest,
    ReceiptCreate,
    ReceiptTransitionRequest,
    ReceiptUpdate,
)
from app.services.actions import PlannerActionService
from app.services.catalog import LocationService, SkuService
from app.services.inventory import InventoryService
from app.services.orders import OrderService
from app.services.supply import SupplyService
from scripts.sample_data import LOCATIONS, ORDERS, RECEIPTS, SKUS

SEED_USER = User(username="seed", role=Role.PLANNER)


def _eta_dt(days_offset: int) -> datetime:
    d = today_utc() + timedelta(days=days_offset)
    return datetime.combine(d, time(12, 0), tzinfo=timezone.utc)


def reset_database(db: Session, engine: Engine) -> None:
    """Truncate all tables except alembic_version."""
    db.rollback()
    with engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        tables = conn.execute(text("SHOW TABLES")).scalars().all()
        for table in tables:
            if table != "alembic_version":
                conn.execute(text(f"TRUNCATE TABLE `{table}`"))
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))


def seed_database(db: Session, engine: Engine) -> None:
    """Reset and seed development/test data through the service layer."""
    if settings.environment != "development":
        raise RuntimeError(f"Refusing to seed when environment={settings.environment!r}")

    reset_database(db, engine)
    today = today_utc()

    loc_svc = LocationService(db)
    sku_svc = SkuService(db)
    inv_svc = InventoryService(db)
    sup_svc = SupplyService(db)
    ord_svc = OrderService(db)
    act_svc = PlannerActionService(db)

    locs = {}
    for code, name, tz in LOCATIONS:
        locs[code] = loc_svc.create_location(
            LocationCreate(code=code, name=name, timezone=tz), SEED_USER
        )
    db.flush()

    skus = {}
    for num, name, _uom, lead_days, (nj_q, tx_q, ca_q) in SKUS:
        sku = sku_svc.create_sku(
            SkuCreate(sku_code=f"SKU-{num}", name=name, lead_time_days=lead_days),
            SEED_USER,
        )
        skus[num] = sku
        db.flush()
        for loc_code, qty in (("NJ", nj_q), ("TX", tx_q), ("CA", ca_q)):
            if qty > 0:
                inv_svc.adjust_inventory(
                    InventoryAdjustRequest(
                        sku_id=sku.id,
                        location_id=locs[loc_code].id,
                        delta_qty=qty,
                        reason="Initial stock",
                        version=0,
                    ),
                    SEED_USER,
                )

    receipts = {}
    for code, sku_num, loc_code, qty, offset, in_transit in RECEIPTS:
        r = sup_svc.create_receipt(
            ReceiptCreate(
                receipt_code=code,
                sku_id=skus[sku_num].id,
                location_id=locs[loc_code].id,
                quantity=qty,
                expected_arrival_time=_eta_dt(offset),
            ),
            SEED_USER,
        )
        if in_transit:
            r = sup_svc.ship_in_transit(
                r.id, ReceiptTransitionRequest(version=r.version), SEED_USER
            )
        receipts[code] = r

    order_map: dict[str, Order] = {}
    for onum, cust, prio, req_off, raw_lines, _confirm, order_pref in ORDERS:
        lines_spec: list[tuple[int, int, str | None]] = raw_lines  # type: ignore[assignment]
        o = ord_svc.create_order(
            OrderCreate(
                order_number=onum,
                customer_name=cust,
                priority=Priority(prio),
                requested_ship_date=(
                    (today + timedelta(days=req_off)) if req_off is not None else None
                ),
                preferred_location_id=locs[order_pref].id if order_pref else None,
                lines=[
                    OrderLineCreate(
                        sku_id=skus[s_num].id,
                        requested_qty=q,
                        preferred_location_id=locs[l_pref].id if l_pref else None,
                    )
                    for s_num, q, l_pref in lines_spec
                ],
            ),
            SEED_USER,
        )
        order_map[onum] = o

    for onum, _cust, _prio, _req_off, _lines, confirm, _order_pref in ORDERS:
        if confirm:
            order_map[onum] = ord_svc.confirm_order(
                order_map[onum].id, order_map[onum].version, SEED_USER
            )

    # 1. Release O-1004, O-1005, O-1006
    for onum in ("O-1004", "O-1005", "O-1006"):
        order_map[onum] = ord_svc.release_order(
            order_map[onum].id, order_map[onum].version, SEED_USER
        )
    db.flush()

    # 2. Ship O-1005 line for SKU 1010 only (qty 20), ship O-1006 completely
    o1005_line = db.scalar(
        select(OrderLine).where(
            OrderLine.order_id == order_map["O-1005"].id,
            OrderLine.sku_id == skus[1010].id,
        )
    )
    assert o1005_line is not None
    order_map["O-1005"] = ord_svc.ship_order(
        order_map["O-1005"].id,
        OrderShipRequest(
            version=order_map["O-1005"].version,
            lines=[ShipLineItem(line_id=o1005_line.id, qty=20)],
        ),
        SEED_USER,
    )
    order_map["O-1006"] = ord_svc.ship_order(
        order_map["O-1006"].id,
        OrderShipRequest(version=order_map["O-1006"].version),
        SEED_USER,
    )

    # 3. Cancel O-1007
    order_map["O-1007"] = ord_svc.cancel_order(
        order_map["O-1007"].id,
        OrderCancelRequest(version=order_map["O-1007"].version, reason="Customer canceled"),
        SEED_USER,
    )

    # 4. Edit R-102 expected arrival to T+16
    r102 = receipts["R-102"]
    receipts["R-102"] = sup_svc.update_receipt(
        r102.id,
        ReceiptUpdate(
            version=r102.version,
            expected_arrival_time=_eta_dt(16),
            reason="Vendor delay notice",
        ),
        SEED_USER,
    )

    # 5. Cancel R-103
    r103 = receipts["R-103"]
    receipts["R-103"] = sup_svc.cancel_receipt(
        r103.id,
        ReceiptTransitionRequest(version=r103.version, reason="Supplier canceled PO"),
        SEED_USER,
    )

    # 6. Override promised date on O-7001's line (1002) to T+3
    o7001 = order_map["O-7001"]
    o7001_line = db.scalar(select(OrderLine).where(OrderLine.order_id == o7001.id))
    assert o7001_line is not None
    act_svc.override_promised_date(
        OverridePromisedDateRequest(
            order_id=o7001.id,
            order_version=o7001.version,
            line_id=o7001_line.id,
            promised_date=today + timedelta(days=3),
            reason="Air freight arranged with customer",
        ),
        SEED_USER,
    )

    db.commit()


def main() -> None:
    with SessionLocal() as db:
        seed_database(db, default_engine)
    print("Seeded development database successfully.")


if __name__ == "__main__":
    main()
