"""Persist optional synthetic demand on an otherwise untouched local demo dataset."""

from collections import Counter
from datetime import date, timedelta
from itertools import groupby
from operator import attrgetter

from sqlalchemy import select
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import Session

from app.core.clock import today_business
from app.models.catalog import Location, Sku
from app.models.orders import Order, OrderStatus
from app.models.supply import Receipt
from scripts.historical_demand import (
    HISTORICAL_ORDER_PREFIX as HISTORY_ORDER_PREFIX,
)
from scripts.historical_demand import HistoricalOrder, generate_historical_orders
from scripts.seed_backup import require_local_seed_target
from scripts.seed_history_ledger import HISTORY_RECEIPT_PREFIX, ArchiveLedger
from scripts.seed_history_orders import persist_history_order


def _check_archive_target(db: Session) -> None:
    bind = db.get_bind()
    engine = bind.engine if isinstance(bind, Connection) else bind
    if not isinstance(engine, Engine):
        raise RuntimeError("Synthetic history requires a database engine")
    require_local_seed_target(engine)


def _check_archive_empty(db: Session) -> None:
    orders = select(Order.id).where(Order.order_number.startswith(HISTORY_ORDER_PREFIX)).limit(1)
    receipts = (
        select(Receipt.id).where(Receipt.receipt_code.startswith(HISTORY_RECEIPT_PREFIX)).limit(1)
    )
    if db.scalar(orders) is not None or db.scalar(receipts) is not None:
        raise ValueError("Synthetic history already exists; refusing to duplicate or mix seed runs")


def _validate_order(spec: HistoricalOrder, start: date, end: date) -> None:
    if not spec.number.startswith(HISTORY_ORDER_PREFIX) or not start <= spec.day < end:
        raise ValueError("Synthetic order must have a reserved identifier and completed date")
    if not spec.lines or len({line.sku_code for line in spec.lines}) != len(spec.lines):
        raise ValueError("Synthetic order must have nonempty lines with distinct SKUs")
    if any(
        not 0 <= line.shipped_qty <= line.requested_qty or line.requested_qty <= 0
        for line in spec.lines
    ):
        raise ValueError("Synthetic order contains invalid quantities")
    shipped = sum(line.shipped_qty for line in spec.lines)
    requested = sum(line.requested_qty for line in spec.lines)
    match OrderStatus(spec.status):
        case OrderStatus.SHIPPED if shipped == requested:
            return
        case OrderStatus.CANCELED if shipped < requested:
            return
        case OrderStatus.DRAFT if shipped == 0:
            return
        case _:
            raise ValueError("Synthetic order status does not match historical quantities")


def _persist_day(
    db: Session,
    day: date,
    orders: list[HistoricalOrder],
    skus: dict[str, Sku],
    locations: dict[str, Location],
) -> None:
    ledger = ArchiveLedger(db, day)
    # Validate and aggregate the actual dispatch quantity, not unfulfilled/canceled demand.
    supply: Counter[tuple[str, str]] = Counter()
    for order in orders:
        supply.update(
            {
                (line.sku_code, order.warehouse_code): line.shipped_qty
                for line in order.lines
                if line.shipped_qty
            }
        )
    for (sku_code, loc_code), quantity in sorted(supply.items()):
        ledger.receive((skus[sku_code].id, locations[loc_code].id), sku_code, loc_code, quantity)
    for spec in orders:
        persisted, dispatches = persist_history_order(
            db, spec, skus, locations[spec.warehouse_code]
        )
        for dispatch in dispatches:
            ledger.ship(persisted.id, dispatch)
    ledger.verify_closed()


def append_historical_demand(
    db: Session,
    *,
    as_of: date,
    days: int = 360,
    seed: int = 2045,
) -> int:
    """Append one dated archive in the caller's transaction, without changing operational plans."""
    _check_archive_target(db)
    if as_of > today_business() or days < 1:
        raise ValueError("Synthetic history must cover completed calendar days only")
    specs = generate_historical_orders(as_of, days=days, seed=seed)
    start = as_of - timedelta(days=days)
    for spec in specs:
        _validate_order(spec, start, as_of)
    if len({spec.number for spec in specs}) != len(specs):
        raise ValueError("Synthetic history contains duplicate order identifiers")
    with db.begin_nested():
        # Lock the unchanged seeded catalog in its canonical order. Concurrent appenders
        # serialize, and the database uniqueness constraints also prevent duplicate IDs.
        skus = {s.sku_code: s for s in db.scalars(select(Sku).order_by(Sku.id).with_for_update())}
        locations = {c.code: c for c in db.scalars(select(Location))}
        _check_archive_empty(db)
        for day, group in groupby(
            sorted(specs, key=lambda s: (s.day, s.number)), attrgetter("day")
        ):
            _persist_day(db, day, list(group), skus, locations)
    return len(specs)
