"""Preserve case-insensitive application identifiers on PostgreSQL.

Revision ID: 8b920cfae14d
Revises: 6b122e0df955
"""

import sqlalchemy as sa

from alembic import op

revision = "8b920cfae14d"
down_revision = "6b122e0df955"
branch_labels = None
depends_on = None

_INDEXES = (
    ("uq_skus_code_ci", "skus", ("sku_code",)),
    ("uq_locations_code_ci", "locations", ("code",)),
    ("uq_receipts_code_ci", "receipts", ("receipt_code",)),
    ("uq_orders_number_ci", "orders", ("order_number",)),
    ("uq_idempotency_key_endpoint_ci", "idempotency_keys", ("idempotency_key", "endpoint")),
)


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for name, table, columns in _INDEXES:
            op.create_index(name, table, [sa.text(f"lower({c})") for c in columns], unique=True)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for name, table, _ in reversed(_INDEXES):
            op.drop_index(name, table_name=table)
