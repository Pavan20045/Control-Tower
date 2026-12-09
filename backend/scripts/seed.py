from datetime import datetime, timedelta

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core.auth import Role, User
from app.core.clock import today_utc
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.database import engine as default_engine
from app.models.orders import Priority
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

SEED_USER = User(username="seed", role=Role.PLANNER)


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

    nj = loc_svc.create_location(
        LocationCreate(code="NJ", name="Newark Hub", timezone="America/New_York"), SEED_USER
    )
    tx = loc_svc.create_location(
        LocationCreate(code="TX", name="Dallas Hub", timezone="America/Chicago"), SEED_USER
    )
    ca = loc_svc.create_location(
        LocationCreate(code="CA", name="LA Hub", timezone="America/Los_Angeles"), SEED_USER
    )
    db.flush()

    skus = [
        sku_svc.create_sku(
            SkuCreate(sku_code=f"SKU-{i:03d}", name=f"Component {i}", lead_time_days=0), SEED_USER
        )
        for i in range(1, 13)
    ]
    db.flush()

    # Uneven on-hand across locations
    stock_plan = [
        (skus[0].id, nj.id, 10),
        (skus[0].id, tx.id, 4),
        (skus[1].id, nj.id, 8),
        (skus[2].id, tx.id, 3),  # HIGH_PRIORITY_SHORTAGE target
        (skus[3].id, ca.id, 20),
        (skus[4].id, nj.id, 15),
        (skus[5].id, tx.id, 12),
        (skus[6].id, ca.id, 6),
        (skus[7].id, nj.id, 5),
        (skus[8].id, tx.id, 10),
        (skus[9].id, ca.id, 10),
    ]
    for sid, lid, qty in stock_plan:
        inv_svc.adjust_inventory(
            InventoryAdjustRequest(
                sku_id=sid, location_id=lid, delta_qty=qty, reason="Initial seed", version=0
            ),
            SEED_USER,
        )

    # 4 Receipts
    r_transit = sup_svc.create_receipt(
        ReceiptCreate(
            receipt_code="R-101",
            sku_id=skus[10].id,
            location_id=nj.id,
            quantity=20,
            expected_arrival_time=datetime.combine(today + timedelta(days=3), datetime.min.time()),
        ),
        SEED_USER,
    )
    sup_svc.ship_in_transit(r_transit.id, ReceiptTransitionRequest(version=1), SEED_USER)

    r_delayed = sup_svc.create_receipt(
        ReceiptCreate(
            receipt_code="R-102",
            sku_id=skus[11].id,
            location_id=tx.id,
            quantity=15,
            expected_arrival_time=datetime.combine(today + timedelta(days=2), datetime.min.time()),
        ),
        SEED_USER,
    )
    sup_svc.update_receipt(
        r_delayed.id,
        ReceiptUpdate(
            expected_arrival_time=datetime.combine(today + timedelta(days=6), datetime.min.time()),
            reason="Vendor delay",
            version=1,
        ),
        SEED_USER,
    )

    r_canceled = sup_svc.create_receipt(
        ReceiptCreate(
            receipt_code="R-103",
            sku_id=skus[6].id,
            location_id=ca.id,
            quantity=10,
            expected_arrival_time=datetime.combine(today + timedelta(days=2), datetime.min.time()),
        ),
        SEED_USER,
    )

    # Overdue receipt (eta before today)
    sup_svc.create_receipt(
        ReceiptCreate(
            receipt_code="R-104",
            sku_id=skus[7].id,
            location_id=nj.id,
            quantity=10,
            expected_arrival_time=datetime.combine(today - timedelta(days=2), datetime.min.time()),
        ),
        SEED_USER,
    )

    def _mk(
        num: str,
        prio: Priority,
        lines: list[tuple[int, int, int | None]],
        req_days: int | None = None,
        confirm: bool = True,
    ) -> int:
        o = ord_svc.create_order(
            OrderCreate(
                order_number=num,
                customer_name=f"Customer {num}",
                priority=prio,
                requested_ship_date=(today + timedelta(days=req_days))
                if req_days is not None
                else None,
                lines=[
                    OrderLineCreate(sku_id=s, requested_qty=q, preferred_location_id=p)
                    for s, q, p in lines
                ],
            ),
            SEED_USER,
        )
        if confirm:
            ord_svc.confirm_order(o.id, 1, SEED_USER)
        return o.id

    # 1-2: Competing for last units of SKU-001 (HIGH vs MED)
    _mk("ORD-001", Priority.MED, [(skus[0].id, 8, nj.id)])
    _mk("ORD-002", Priority.HIGH, [(skus[0].id, 8, nj.id)])

    # 3-4: Same priority tie-break by confirmed_at on SKU-002
    _mk("ORD-003", Priority.MED, [(skus[1].id, 6, None)])
    _mk("ORD-004", Priority.MED, [(skus[1].id, 6, None)])

    # 5: HIGH_PRIORITY_SHORTAGE on SKU-003 (on-hand 3, needs 8)
    _mk("ORD-005", Priority.HIGH, [(skus[2].id, 8, tx.id)])

    # 6: LATE_PROMISE + DELAYED_RECEIPT on SKU-012 (R-102 delayed to day 6, req day 2)
    _mk("ORD-006", Priority.HIGH, [(skus[11].id, 5, None)], req_days=2)

    # 7: CANCELED_RECEIPT on SKU-007 (relies on R-103, then R-103 canceled)
    _mk("ORD-007", Priority.MED, [(skus[6].id, 12, ca.id)])
    sup_svc.cancel_receipt(
        r_canceled.id, ReceiptTransitionRequest(version=1, reason="Supplier canceled"), SEED_USER
    )

    # 8: Manual promised-date override
    o8_id = _mk("ORD-008", Priority.MED, [(skus[10].id, 5, None)], req_days=1)
    o8_detail = ord_svc.get_order_detail(o8_id)
    act_svc.override_promised_date(
        OverridePromisedDateRequest(
            order_id=o8_id,
            order_version=o8_detail.version,
            line_id=o8_detail.lines[0].id,
            promised_date=today + timedelta(days=1),
            reason="Customer agreed",
        ),
        SEED_USER,
    )

    # 9: Released (FULFILLING)
    o9_id = _mk("ORD-009", Priority.MED, [(skus[3].id, 4, None)])
    ord_svc.release_order(o9_id, 2, SEED_USER)

    # 10: PARTIALLY_SHIPPED
    o10_id = _mk("ORD-010", Priority.HIGH, [(skus[4].id, 10, nj.id)])
    ord_svc.release_order(o10_id, 2, SEED_USER)
    db.flush()
    o10_d = ord_svc.get_order_detail(o10_id)
    ord_svc.ship_order(
        o10_id,
        OrderShipRequest(
            version=o10_d.version, lines=[ShipLineItem(line_id=o10_d.lines[0].id, qty=4)]
        ),
        SEED_USER,
    )

    # 11: SHIPPED
    o11_id = _mk("ORD-011", Priority.LOW, [(skus[5].id, 4, tx.id)])
    ord_svc.release_order(o11_id, 2, SEED_USER)
    db.flush()
    ord_svc.ship_order(o11_id, OrderShipRequest(version=3), SEED_USER)

    # 12: CANCELED
    o12_id = _mk("ORD-012", Priority.LOW, [(skus[8].id, 3, None)])
    ord_svc.cancel_order(
        o12_id, OrderCancelRequest(version=2, reason="Customer withdrew"), SEED_USER
    )

    # 13: Multi-SKU order with preferred location
    _mk("ORD-013", Priority.MED, [(skus[8].id, 2, tx.id), (skus[9].id, 2, ca.id)])

    # 14-21: Additional confirmed orders (including backorders)
    for idx in range(14, 22):
        _mk(f"ORD-{idx:03d}", Priority.LOW, [(skus[idx % 10].id, 4, None)])

    # 22-24: 3 DRAFT orders
    for idx in range(22, 25):
        _mk(f"ORD-{idx:03d}", Priority.MED, [(skus[0].id, 2, None)], confirm=False)

    db.commit()


if __name__ == "__main__":
    with SessionLocal() as session:
        seed_database(session, default_engine)
    print("Seed completed successfully.")
