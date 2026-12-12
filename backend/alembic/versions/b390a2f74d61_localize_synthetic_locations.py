"""Localize exact synthetic sample warehouses without re-seeding records.

Revision ID: b390a2f74d61
Revises: 546766cdc4f5
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import context, op

revision: str = "b390a2f74d61"
down_revision: str | None = "546766cdc4f5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

LocationIdentity = tuple[str, str, str]
LocationMapping = tuple[LocationIdentity, LocationIdentity]

_MAPPINGS: tuple[LocationMapping, ...] = (
    (("NJ", "New Jersey DC", "America/New_York"), ("BOM", "Mumbai DC", "Asia/Kolkata")),
    (("TX", "Texas DC", "America/Chicago"), ("DEL", "Delhi DC", "Asia/Kolkata")),
    (("CA", "California DC", "America/Los_Angeles"), ("BLR", "Bengaluru DC", "Asia/Kolkata")),
)

# No ORM onupdate hooks; this migration does not touch version or timestamps.
_locations = sa.table(
    "locations",
    sa.column("id", sa.Integer),
    sa.column("code", sa.String),
    sa.column("name", sa.String),
    sa.column("timezone", sa.String),
)


def _rename_locations(mappings: tuple[LocationMapping, ...]) -> None:
    if context.is_offline_mode():
        raise RuntimeError("Synthetic location migration requires online identity checks")

    conn = op.get_bind()
    codes = tuple(identity[0] for mapping in mappings for identity in mapping)
    rows = conn.execute(
        sa.select(_locations)
        .where(sa.func.upper(_locations.c.code).in_(codes))
        .order_by(_locations.c.id)
        .with_for_update()
    ).all()

    found: dict[str, list[tuple[int, LocationIdentity]]] = {}
    for row in rows:
        found.setdefault(row.code.upper(), []).append((row.id, (row.code, row.name, row.timezone)))

    updates: dict[int, LocationIdentity] = {}
    for old, new in mappings:
        source = found.get(old[0], [])
        target = found.get(new[0], [])
        if len(source) > 1 or len(target) > 1 or (source and target):
            raise RuntimeError(f"Synthetic location collision for {old[0]} / {new[0]}")
        if (source and source[0][1] != old) or (target and target[0][1] != new):
            raise RuntimeError(f"Synthetic location identity mismatch for {old[0]} / {new[0]}")
        if source:
            updates[source[0][0]] = new

    if not updates:
        return

    # One statement after all identities are checked; unique code constraints also
    # reject a concurrent insertion of a target code without partial updates.
    conn.execute(
        sa.update(_locations)
        .where(_locations.c.id.in_(updates))
        .values(
            code=sa.case(
                {row_id: row[0] for row_id, row in updates.items()}, value=_locations.c.id
            ),
            name=sa.case(
                {row_id: row[1] for row_id, row in updates.items()}, value=_locations.c.id
            ),
            timezone=sa.case(
                {row_id: row[2] for row_id, row in updates.items()}, value=_locations.c.id
            ),
        )
    )


def upgrade() -> None:
    _rename_locations(_MAPPINGS)


def downgrade() -> None:
    _rename_locations(tuple((new, old) for old, new in _MAPPINGS))
