from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db_identifiers import identifier_matches
from app.models.idempotency import IdempotencyKey


class IdempotencyRepository:
    """Database access for idempotency_keys."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, key: str, endpoint: str) -> IdempotencyKey | None:
        stmt = select(IdempotencyKey).where(
            identifier_matches(self.db, IdempotencyKey.idempotency_key, key),
            identifier_matches(self.db, IdempotencyKey.endpoint, endpoint),
        )
        return self.db.scalar(stmt)

    def create(
        self,
        key: str,
        endpoint: str,
        request_hash: str,
        status_code: int,
        response_body: dict[str, Any],
    ) -> IdempotencyKey:
        record = IdempotencyKey(
            idempotency_key=key,
            endpoint=endpoint,
            request_hash=request_hash,
            status_code=status_code,
            response_body=response_body,
        )
        self.db.add(record)
        return record
