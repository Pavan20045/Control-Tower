from argparse import ArgumentParser
from collections.abc import Sequence
from datetime import datetime, time, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core.auth import Role, User
from app.core.clock import as_utc_naive, today_business, warehouse_zone
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.database import engine as default_engine
from app.core.db_reset import reset_application_tables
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
from scripts.seed_backup import require_local_seed_target, verify_seed_target, write_seed_backup
from scripts.seed_suppliers import seed_demo_suppliers

SEED_USER = User(username="seed", role=Role.PLANNER)


def _eta_dt(days_offset: int) -> datetime:
    d = today_business() + timedelta(days=days_offset)
    return as_utc_naive(datetime.combine(d, time(12), tzinfo=warehouse_zone()))


def reset_database(db: Session, engine: Engine) -> None:
    """Reset only application tables, not the migration version table."""
    db.rollback()
    reset_application_tables(engine)


def seed_database(db: Session, engine: Engine) -> None:
    """Reset and seed development/test data through the service layer."""
    if settings.environment != "development" or settings.render:
        raise RuntimeError(f"Refusing to seed when environment={settings.environment!r}")

    reset_database(db, engine)
    today = today_business()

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
    for num, name, _uom, lead_days, (bom_q, del_q, blr_q) in SKUS:
        sku = sku_svc.create_sku(
            SkuCreate(sku_code=f"SKU-{num}", name=name, lead_time_days=lead_days),
            SEED_USER,
        )
        skus[num] = sku
        db.flush()
        for loc_code, qty in (("BOM", bom_q), ("DEL", del_q), ("BLR", blr_q)):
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

    seed_demo_suppliers(db)
    db.commit()


def _seed_args() -> ArgumentParser:
    parser = ArgumentParser(description="Reseed a verified local development demo database.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--original-only", action="store_true", help="Seed original operational cases (default)."
    )
    modes.add_argument(
        "--with-history", action="store_true", help="Also generate synthetic demand history."
    )
    parser.add_argument(
        "--days", type=int, default=360, help="Completed historical days (default 360)."
    )
    parser.add_argument("--random-seed", type=int, default=2045)
    parser.add_argument(
        "--confirm-database", help="Exact local target database name; required for existing data."
    )
    parser.add_argument(
        "--backup-dir", type=Path, default=Path(__file__).resolve().parents[2] / ".seed-backups"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    """Run the guarded local seed command, backing up before any destructive step."""
    parser = _seed_args()
    args = parser.parse_args(argv)
    if not 1 <= args.days <= 365:
        parser.error("--days must be between 1 and 365")
    try:
        target = require_local_seed_target(default_engine)
        if args.confirm_database is not None and args.confirm_database != target:
            raise RuntimeError("--confirm-database does not match the selected local database")
        populated = verify_seed_target(default_engine, target)
        if (populated or args.with_history) and args.confirm_database != target:
            raise RuntimeError(f"Reseeding {target} requires --confirm-database {target}")
        if populated:
            backup = write_seed_backup(default_engine, target, args.backup_dir)
            print(f"Verified logical backup saved to {backup}.", flush=True)
        with SessionLocal() as db:
            seed_database(db, default_engine)
            if args.with_history:
                from scripts.seed_historical_demand import append_historical_demand

                count = append_historical_demand(
                    db, as_of=today_business(), days=args.days, seed=args.random_seed
                )
                db.commit()
                print(f"Added {count:,} synthetic historical orders.")
    except RuntimeError as exc:
        parser.exit(1, str(exc) + "\n")
    print("Seeded development database successfully.")


if __name__ == "__main__":
    main()
