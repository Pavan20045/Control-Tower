from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db_identifiers import identifier_matches
from app.models.orders import Allocation, LinePlan, Order, OrderLine, Shipment


class OrderRepository:
    """Database access for orders, lines, plans, allocations, and shipments."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def list_paginated(self, page: int, page_size: int) -> list[Order]:
        offset = (page - 1) * page_size
        stmt = (
            select(Order)
            .order_by(Order.created_at.desc(), Order.id.desc())
            .offset(offset)
            .limit(page_size)
        )
        return list(self.db.scalars(stmt))

    def get_by_id(self, order_id: int) -> Order | None:
        return self.db.get(Order, order_id)

    def get_by_id_for_update(self, order_id: int) -> Order | None:
        return self.db.scalar(
            select(Order)
            .where(Order.id == order_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    def get_by_number(self, order_number: str) -> Order | None:
        """Look up an exact business identifier, not a partial search or primary key."""
        return self.db.scalar(
            select(Order).where(identifier_matches(self.db, Order.order_number, order_number))
        )

    def get_lines(self, order_id: int, active_only: bool = False) -> list[OrderLine]:
        stmt = select(OrderLine).where(OrderLine.order_id == order_id)
        if active_only:
            stmt = stmt.where(OrderLine.canceled_at.is_(None))
        return list(self.db.scalars(stmt.order_by(OrderLine.id.asc())))

    def get_line(self, order_id: int, line_id: int) -> OrderLine | None:
        return self.db.scalar(
            select(OrderLine).where(OrderLine.id == line_id, OrderLine.order_id == order_id)
        )

    def get_line_plans(self, order_id: int) -> dict[int, LinePlan]:
        plans = self.db.scalars(select(LinePlan).where(LinePlan.order_id == order_id))
        return {p.order_line_id: p for p in plans}

    def get_allocations(self, order_id: int) -> dict[int, list[Allocation]]:
        rows = self.db.scalars(
            select(Allocation)
            .where(Allocation.order_id == order_id)
            .order_by(Allocation.available_date.asc(), Allocation.id.asc())
        )
        result: dict[int, list[Allocation]] = {}
        for row in rows:
            result.setdefault(row.order_line_id, []).append(row)
        return result

    def get_shipments(self, order_id: int) -> dict[int, list[Shipment]]:
        rows = self.db.scalars(
            select(Shipment).where(Shipment.order_id == order_id).order_by(Shipment.id.asc())
        )
        result: dict[int, list[Shipment]] = {}
        for row in rows:
            result.setdefault(row.order_line_id, []).append(row)
        return result
