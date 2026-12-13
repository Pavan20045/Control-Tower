"""Database rules for identifying ledger-backed receiving events."""

from sqlalchemy import or_
from sqlalchemy.sql.elements import ColumnElement

from app.models.supply import ReceiptEvent


def is_receiving_event() -> ColumnElement[bool]:
    """Match terminal and partial receiving events, not unrelated receipt transitions."""
    return or_(
        ReceiptEvent.event_type == "RECEIVED",
        ReceiptEvent.event_type.startswith("PARTIAL_", autoescape=True),
    )
