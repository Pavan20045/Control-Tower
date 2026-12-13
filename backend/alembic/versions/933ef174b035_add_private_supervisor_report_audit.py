"""Add an append-only report audit table without changing legacy AI history."""

import sqlalchemy as sa

from alembic import op

revision = "933ef174b035"
down_revision = "b390a2f74d61"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create only the new private audit storage."""
    op.create_table(
        "supervisor_report_audit",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("provider", sa.String(64), nullable=False),
        sa.Column("model", sa.String(128), nullable=False),
        sa.Column("prompt_version", sa.String(32), nullable=False),
        sa.Column("input_facts", sa.JSON(), nullable=False),
        sa.Column("parsed_output", sa.JSON(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    """Refuse to destroy existing audit records; code rollback can keep the table."""
    if op.get_bind().scalar(sa.text("SELECT COUNT(*) FROM supervisor_report_audit")):
        raise RuntimeError("Cannot downgrade while Supervisor report audit history exists")
    op.drop_table("supervisor_report_audit")
