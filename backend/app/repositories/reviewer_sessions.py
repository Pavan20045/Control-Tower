from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.reviewer_session import ReviewerSession


def active_role(db: Session, token_digest: str, now: datetime) -> str | None:
    """Read only a live session matching the cookie digest."""
    return db.scalar(
        select(ReviewerSession.role).where(
            ReviewerSession.token_digest == token_digest,
            ReviewerSession.expires_at > now,
        )
    )


def delete_session(db: Session, token_digest: str) -> None:
    """Remove a specific session from every worker's view."""
    db.execute(delete(ReviewerSession).where(ReviewerSession.token_digest == token_digest))


def purge_expired(db: Session, now: datetime) -> None:
    """Prune expired rows during a successful credential exchange."""
    db.execute(delete(ReviewerSession).where(ReviewerSession.expires_at <= now))
