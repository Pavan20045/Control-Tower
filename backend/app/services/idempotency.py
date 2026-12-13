import hashlib
import json
from collections.abc import Callable
from typing import Any

from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import BadRequestError, UnprocessableError
from app.repositories.idempotency import IdempotencyRepository


def compute_request_hash(payload: BaseModel | dict[str, Any] | None) -> str:
    """Compute a deterministic SHA-256 hash of a request payload."""
    if payload is None:
        raw = "{}"
    elif isinstance(payload, BaseModel):
        raw = payload.model_dump_json()
    else:
        raw = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def scope_idempotency_key(actor: str, key: str | None) -> str | None:
    """Scope a request key to its authenticated actor without storing either value."""
    if not key or not key.strip():
        return None
    return hashlib.sha256(f"{actor}:{key.strip()}".encode()).hexdigest()


def run_idempotent(
    db: Session,
    idempotency_key: str | None,
    endpoint: str,
    payload: BaseModel | dict[str, Any] | None,
    status_code: int,
    action: Callable[[], dict[str, Any]],
    *,
    reserve_before_action: bool = False,
) -> JSONResponse:
    """Execute an action idempotently within the current DB transaction."""
    if not idempotency_key or not idempotency_key.strip():
        raise BadRequestError("Idempotency-Key header is required")

    key = idempotency_key.strip()
    req_hash = compute_request_hash(payload)
    repo = IdempotencyRepository(db)

    existing = repo.get(key, endpoint)
    if existing is not None:
        if existing.request_hash != req_hash:
            raise UnprocessableError("Idempotency-Key reused with a different request payload")
        return JSONResponse(status_code=existing.status_code, content=existing.response_body)

    # Reserve an uncommitted unique record before a costly external call. The race
    # loser sees and replays the winning result after the winner commits.
    if reserve_before_action:
        try:
            with db.begin_nested():
                reserved = repo.create(
                    key=key,
                    endpoint=endpoint,
                    request_hash=req_hash,
                    status_code=status_code,
                    response_body={},
                )
                db.flush()
        except IntegrityError:
            # Start a fresh read so this also works with MySQL repeatable-read.
            db.rollback()
            winner = repo.get(key, endpoint)
            if winner is None:
                raise
            if winner.request_hash != req_hash:
                raise UnprocessableError(
                    "Idempotency-Key reused with a different request payload"
                ) from None
            return JSONResponse(status_code=winner.status_code, content=winner.response_body)
        reserved.response_body = action()
        db.commit()
        return JSONResponse(status_code=status_code, content=reserved.response_body)

    response_body = action()
    repo.create(
        key=key,
        endpoint=endpoint,
        request_hash=req_hash,
        status_code=status_code,
        response_body=response_body,
    )
    db.commit()
    return JSONResponse(status_code=status_code, content=response_body)
