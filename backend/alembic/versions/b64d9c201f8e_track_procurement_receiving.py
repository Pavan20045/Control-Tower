"""Track partial receipt progress separately from the inbound quantity."""

from alembic import op
import sqlalchemy as sa

revision = "b64d9c201f8e"
down_revision = "933ef174b035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "receipts", sa.Column("received_qty", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column("purchase_order_lines", sa.Column("confirmed_qty", sa.Integer(), nullable=True))
    op.add_column(
        "purchase_orders", sa.Column("cancellation_reason", sa.String(500), nullable=True)
    )
    # The previous RECEIVED transition was full only. Do not modify on-hand,
    # original documents, ledgers, PO received quantities, dates, or statuses.
    op.execute("UPDATE receipts SET received_qty = quantity WHERE status = 'RECEIVED'")
    op.execute(
        "UPDATE purchase_order_lines SET confirmed_qty = "
        "(SELECT receipts.quantity FROM receipts "
        "WHERE receipts.id = purchase_order_lines.receipt_id) "
        "WHERE receipt_id IS NOT NULL"
    )


def downgrade() -> None:
    raise RuntimeError(
        "Do not discard partial receiving state. Restore the verified pre-upgrade "
        "backup or roll forward; a code-only rollback is unsafe after partial receiving."
    )
