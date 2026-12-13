"""Persist only hashed reviewer cookie keys in a private session table."""

import sqlalchemy as sa

from alembic import op

revision = "75b1f0e419c2"
down_revision = "b64d9c201f8e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add auth-only storage without changing operational records."""
    op.create_table(
        "reviewer_sessions",
        sa.Column("token_digest", sa.String(64), primary_key=True),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_reviewer_sessions_expires_at", "reviewer_sessions", ["expires_at"])
    if op.get_context().dialect.name == "postgresql":
        # PostgREST's browser-facing roles have no RLS policy; only the server owner
        # sees rows. The application continues using its existing server-only DB user.
        op.execute("ALTER TABLE reviewer_sessions ENABLE ROW LEVEL SECURITY")
        op.execute("REVOKE ALL ON TABLE reviewer_sessions FROM PUBLIC")


def downgrade() -> None:
    """Dropping the auth-only table invalidates sessions; no operational data changes."""
    op.drop_table("reviewer_sessions")
