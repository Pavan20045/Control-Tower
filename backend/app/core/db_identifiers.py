"""Keep case-insensitive identifier lookups consistent with local MySQL."""

from collections.abc import Collection

from sqlalchemy import String, cast, func
from sqlalchemy.orm import InstrumentedAttribute, Session
from sqlalchemy.sql.elements import ColumnElement


def identifier_matches(
    db: Session, column: InstrumentedAttribute[str], value: str
) -> ColumnElement[bool]:
    if db.get_bind().dialect.name == "postgresql":
        return func.lower(column) == func.lower(cast(value, String))
    return column == value


def identifier_in(
    db: Session, column: InstrumentedAttribute[str], values: Collection[str]
) -> ColumnElement[bool]:
    if db.get_bind().dialect.name == "postgresql":
        return func.lower(column).in_([func.lower(cast(value, String)) for value in sorted(values)])
    return column.in_(sorted(values))
