from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core.clock import today_business
from app.models.exceptions import ExceptionType, OrderException
from app.models.orders import Allocation, LinePlan, Order, OrderLine, OrderStatus
from app.models.supply import InventoryBalance, InventoryTransaction, Receipt, ReceiptStatus
from scripts.seed import seed_database


def _order_by_num(db: Session, num: str) -> Order:
    o = db.scalar(select(Order).where(Order.order_number == num))
    assert o is not None
    return o


def _lines(db: Session, order_id: int) -> list[OrderLine]:
    return list(
        db.scalars(select(OrderLine).where(OrderLine.order_id == order_id).order_by(OrderLine.id))
    )


def _plan(db: Session, line_id: int) -> LinePlan | None:
    return db.scalar(select(LinePlan).where(LinePlan.order_line_id == line_id))


def _open_exc_types(db: Session, line_id: int) -> set[ExceptionType]:
    return {
        e.exception_type
        for e in db.scalars(
            select(OrderException).where(
                OrderException.order_line_id == line_id,
                OrderException.resolved_at.is_(None),
            )
        )
    }


def test_seed_is_repeatable_and_covers_all_exception_types(
    test_engine: Engine, db_session: Session
) -> None:
    seed_database(db_session, test_engine)
    count_1 = (
        len(list(db_session.scalars(select(Order)))),
        len(list(db_session.scalars(select(OrderLine)))),
        len(list(db_session.scalars(select(LinePlan)))),
        len(list(db_session.scalars(select(Allocation)))),
    )

    seed_database(db_session, test_engine)
    count_2 = (
        len(list(db_session.scalars(select(Order)))),
        len(list(db_session.scalars(select(OrderLine)))),
        len(list(db_session.scalars(select(LinePlan)))),
        len(list(db_session.scalars(select(Allocation)))),
    )
    assert count_1 == count_2
    assert count_1[0] == 28
    assert count_1[1] == 34

    t = today_business()

    # O-2002: alloc 6 from on-hand, promised T, no exception
    ln2002 = _lines(db_session, _order_by_num(db_session, "O-2002").id)[0]
    lp2002 = _plan(db_session, ln2002.id)
    assert lp2002 is not None and lp2002.allocated_qty == 6
    assert lp2002.promised_ship_date == t
    assert _open_exc_types(db_session, ln2002.id) == set()

    # O-2001: alloc 6 (4 on-hand + 2 from R-101), promised T+5, LATE_PROMISE
    ln2001 = _lines(db_session, _order_by_num(db_session, "O-2001").id)[0]
    lp2001 = _plan(db_session, ln2001.id)
    assert lp2001 is not None and lp2001.allocated_qty == 6
    assert lp2001.promised_ship_date == t + timedelta(days=5)
    assert _open_exc_types(db_session, ln2001.id) == {ExceptionType.LATE_PROMISE}

    # O-2003: alloc 8 from R-101, promised T+5, no exception,
    # reason "Waiting for inbound R-101 arriving ..."
    ln2003 = _lines(db_session, _order_by_num(db_session, "O-2003").id)[0]
    lp2003 = _plan(db_session, ln2003.id)
    assert lp2003 is not None and lp2003.allocated_qty == 8
    assert lp2003.promised_ship_date == t + timedelta(days=5)
    assert lp2003.promise_reason.startswith("Waiting for inbound R-101 arriving ")
    assert _open_exc_types(db_session, ln2003.id) == set()

    # O-2004: alloc 30, backordered 5, promised null, BACKORDER + LATE_PROMISE
    ln2004 = _lines(db_session, _order_by_num(db_session, "O-2004").id)[0]
    lp2004 = _plan(db_session, ln2004.id)
    assert lp2004 is not None and lp2004.allocated_qty == 30 and lp2004.backordered_qty == 5
    assert lp2004.promised_ship_date is None
    assert _open_exc_types(db_session, ln2004.id) == {
        ExceptionType.BACKORDER,
        ExceptionType.LATE_PROMISE,
    }

    # O-3001: alloc 3. O-3002: alloc 1, backordered 2, BACKORDER
    ln3001 = _lines(db_session, _order_by_num(db_session, "O-3001").id)[0]
    ln3002 = _lines(db_session, _order_by_num(db_session, "O-3002").id)[0]
    lp3001 = _plan(db_session, ln3001.id)
    lp3002 = _plan(db_session, ln3002.id)
    assert lp3001 is not None and lp3001.allocated_qty == 3
    assert lp3002 is not None and lp3002.allocated_qty == 1 and lp3002.backordered_qty == 2
    assert _open_exc_types(db_session, ln3002.id) == {ExceptionType.BACKORDER}

    # O-4001: alloc 4 on-hand, no exception
    ln4001 = _lines(db_session, _order_by_num(db_session, "O-4001").id)[0]
    lp4001 = _plan(db_session, ln4001.id)
    assert lp4001 is not None and lp4001.allocated_qty == 4
    assert _open_exc_types(db_session, ln4001.id) == set()

    # O-4003: alloc 1, backordered 11,
    # open: CANCELED_RECEIPT, HIGH_PRIORITY_SHORTAGE, BACKORDER, LATE_PROMISE
    ln4003 = _lines(db_session, _order_by_num(db_session, "O-4003").id)[0]
    lp4003 = _plan(db_session, ln4003.id)
    assert lp4003 is not None and lp4003.allocated_qty == 1 and lp4003.backordered_qty == 11
    assert _open_exc_types(db_session, ln4003.id) == {
        ExceptionType.CANCELED_RECEIPT,
        ExceptionType.HIGH_PRIORITY_SHORTAGE,
        ExceptionType.BACKORDER,
        ExceptionType.LATE_PROMISE,
    }

    # O-4002: alloc 0, backordered 4,
    # open: CANCELED_RECEIPT, BACKORDER (+ LATE_PROMISE: req=T+14, promise=NULL)
    ln4002 = _lines(db_session, _order_by_num(db_session, "O-4002").id)[0]
    lp4002 = _plan(db_session, ln4002.id)
    assert lp4002 is not None and lp4002.allocated_qty == 0 and lp4002.backordered_qty == 4
    assert _open_exc_types(db_session, ln4002.id) == {
        ExceptionType.CANCELED_RECEIPT,
        ExceptionType.BACKORDER,
        ExceptionType.LATE_PROMISE,
    }

    # O-5001: planned at DEL, alloc 20 from R-102, promised T+16, LATE_PROMISE + DELAYED_RECEIPT
    ln5001 = _lines(db_session, _order_by_num(db_session, "O-5001").id)[0]
    lp5001 = _plan(db_session, ln5001.id)
    assert lp5001 is not None and lp5001.allocated_qty == 20
    assert lp5001.promised_ship_date == t + timedelta(days=16)
    assert _open_exc_types(db_session, ln5001.id) == {
        ExceptionType.LATE_PROMISE,
        ExceptionType.DELAYED_RECEIPT,
    }

    # O-5002: planned at BLR (preferred), alloc 5, no exception
    ln5002 = _lines(db_session, _order_by_num(db_session, "O-5002").id)[0]
    lp5002 = _plan(db_session, ln5002.id)
    assert lp5002 is not None and lp5002.allocated_qty == 5
    assert _open_exc_types(db_session, ln5002.id) == set()

    # O-6001: planned at DEL, alloc 15 (8 on-hand + 7 from R-104), promised T, DELAYED_RECEIPT
    ln6001 = _lines(db_session, _order_by_num(db_session, "O-6001").id)[0]
    lp6001 = _plan(db_session, ln6001.id)
    assert lp6001 is not None and lp6001.allocated_qty == 15 and lp6001.promised_ship_date == t
    assert _open_exc_types(db_session, ln6001.id) == {ExceptionType.DELAYED_RECEIPT}

    # O-7001: alloc 20, backordered 5, effective promised date T+3,
    # BACKORDER open, LATE_PROMISE resolved
    ln7001 = _lines(db_session, _order_by_num(db_session, "O-7001").id)[0]
    lp7001 = _plan(db_session, ln7001.id)
    assert lp7001 is not None and lp7001.allocated_qty == 20 and lp7001.backordered_qty == 5
    assert ln7001.manual_promised_date == t + timedelta(days=3)
    assert _open_exc_types(db_session, ln7001.id) == {ExceptionType.BACKORDER}

    # O-8001: alloc 15, backordered 25, HIGH_PRIORITY_SHORTAGE + BACKORDER + LATE_PROMISE
    ln8001 = _lines(db_session, _order_by_num(db_session, "O-8001").id)[0]
    lp8001 = _plan(db_session, ln8001.id)
    assert lp8001 is not None and lp8001.allocated_qty == 15 and lp8001.backordered_qty == 25
    assert _open_exc_types(db_session, ln8001.id) == {
        ExceptionType.HIGH_PRIORITY_SHORTAGE,
        ExceptionType.BACKORDER,
        ExceptionType.LATE_PROMISE,
    }

    # Statuses
    assert _order_by_num(db_session, "O-1004").status == OrderStatus.FULFILLING
    assert _order_by_num(db_session, "O-1005").status == OrderStatus.PARTIALLY_SHIPPED
    assert _order_by_num(db_session, "O-1006").status == OrderStatus.SHIPPED
    assert _order_by_num(db_session, "O-1007").status == OrderStatus.CANCELED
    for d_num in ("O-9001", "O-9002", "O-9003"):
        d_ord = _order_by_num(db_session, d_num)
        assert d_ord.status == OrderStatus.DRAFT
        for ln in _lines(db_session, d_ord.id):
            assert _plan(db_session, ln.id) is None

    # Receipt statuses
    for r_code, expected_st in (
        ("R-101", ReceiptStatus.IN_TRANSIT),
        ("R-102", ReceiptStatus.PLANNED),
        ("R-103", ReceiptStatus.CANCELED),
        ("R-104", ReceiptStatus.IN_TRANSIT),
    ):
        rec = db_session.scalar(select(Receipt).where(Receipt.receipt_code == r_code))
        assert rec is not None and rec.status == expected_st

    # All 5 open exception types exist
    open_types = {
        e.exception_type
        for e in db_session.scalars(
            select(OrderException).where(OrderException.resolved_at.is_(None))
        )
    }
    assert open_types == {
        ExceptionType.LATE_PROMISE,
        ExceptionType.BACKORDER,
        ExceptionType.DELAYED_RECEIPT,
        ExceptionType.CANCELED_RECEIPT,
        ExceptionType.HIGH_PRIORITY_SHORTAGE,
    }


def test_seed_ledger_matches_on_hand(test_engine: Engine, db_session: Session) -> None:
    seed_database(db_session, test_engine)
    balances = list(db_session.scalars(select(InventoryBalance)))
    assert len(balances) > 0
    for bal in balances:
        ledger_sum = db_session.scalar(
            select(func.coalesce(func.sum(InventoryTransaction.delta_qty), 0)).where(
                InventoryTransaction.sku_id == bal.sku_id,
                InventoryTransaction.location_id == bal.location_id,
            )
        )
        assert ledger_sum == bal.on_hand_qty
