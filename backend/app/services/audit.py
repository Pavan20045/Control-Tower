from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.auth import User
from app.core.logging import request_id_ctx
from app.models.audit import AuditLog


def record_audit(
    db: Session,
    user: User,
    action: str,
    entity_type: str,
    entity_id: int,
    before_json: dict[str, Any] | None = None,
    after_json: dict[str, Any] | None = None,
    reason: str | None = None,
    *,
    occurred_at: datetime | None = None,
) -> AuditLog:
    """Append an audit_log entry in the caller's active transaction."""
    entry = AuditLog(
        request_id=request_id_ctx.get("") or "system",
        actor=user.username,
        role=user.role.value,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        before_json=before_json,
        after_json=after_json,
        reason=reason,
    )
    if occurred_at is not None:
        entry.created_at = occurred_at
    db.add(entry)
    return entry
