from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from hashlib import sha256
from secrets import token_urlsafe

from sqlalchemy.exc import DBAPIError, TimeoutError
from sqlalchemy.orm import Session, sessionmaker

from app.core.clock import now_utc
from app.core.errors import ServiceUnavailableError
from app.models.reviewer_session import ReviewerSession
from app.repositories.reviewer_sessions import active_role, delete_session, purge_expired

SESSION_COOKIE = "__Host-deepfabric-reviewer"
LOCAL_SESSION_COOKIE = "deepfabric-local-reviewer"
SESSION_TTL_SECONDS = 8 * 60 * 60


def reviewer_cookie_name(local_demo: bool) -> str:
    return LOCAL_SESSION_COOKIE if local_demo else SESSION_COOKIE


def _digest(key: str) -> str:
    return sha256(key.encode("utf-8")).hexdigest()


class ReviewerSessions:
    """Shared storage for the existing opaque browser session cookie."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    @contextmanager
    def _request(self, *, write: bool = False) -> Iterator[Session]:
        try:
            with self._sessions.begin() if write else self._sessions() as db:
                yield db
        except (DBAPIError, TimeoutError) as exc:
            # Infrastructure failures are not an invalid cookie or a revocation.
            raise ServiceUnavailableError(
                "Session verification is temporarily unavailable"
            ) from exc

    def create(self, role: str, previous: str | None) -> str:
        """Issue a new session and revoke the old cookie in one transaction."""
        key = token_urlsafe(32)
        now = now_utc()
        with self._request(write=True) as db:
            purge_expired(db, now)
            if previous is not None:
                delete_session(db, _digest(previous))
            db.add(
                ReviewerSession(
                    token_digest=_digest(key),
                    role=role,
                    expires_at=now + timedelta(seconds=SESSION_TTL_SECONDS),
                )
            )
        return key

    def get_role(self, key: str) -> str | None:
        """Verify the server-side cookie without extending its original expiry."""
        with self._request() as db:
            return active_role(db, _digest(key), now_utc())

    def revoke(self, key: str | None) -> None:
        """Revoke the session before the browser receives a cookie deletion."""
        if key is not None:
            with self._request(write=True) as db:
                delete_session(db, _digest(key))
