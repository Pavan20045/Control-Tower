from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.models.exceptions import ExceptionType, OrderException
from app.models.orders import Allocation, LinePlan, Order
from scripts.seed import seed_database


def test_seed_is_repeatable_and_covers_all_exception_types(
    test_engine: Engine, db_session: Session
) -> None:
    seed_database(db_session, test_engine)
    count_1 = (
        len(list(db_session.scalars(select(Order)))),
        len(list(db_session.scalars(select(LinePlan)))),
        len(list(db_session.scalars(select(Allocation)))),
    )

    seed_database(db_session, test_engine)
    count_2 = (
        len(list(db_session.scalars(select(Order)))),
        len(list(db_session.scalars(select(LinePlan)))),
        len(list(db_session.scalars(select(Allocation)))),
    )
    assert count_1 == count_2
    assert count_1[0] == 24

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
