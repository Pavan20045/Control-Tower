from dataclasses import dataclass
from secrets import token_urlsafe
from threading import Lock
from time import monotonic

SESSION_COOKIE = "__Host-deepfabric-reviewer"
LOCAL_SESSION_COOKIE = "deepfabric-local-reviewer"
SESSION_TTL_SECONDS = 8 * 60 * 60
_MAX_SESSIONS = 2048


def reviewer_cookie_name(local_demo: bool) -> str:
    return LOCAL_SESSION_COOKIE if local_demo else SESSION_COOKIE


@dataclass(frozen=True)
class ReviewerSession:
    role: str
    expires_at: float


class ReviewerSessions:
    """Opaque, expiring sessions for the hosted demo's single backend worker."""

    def __init__(self) -> None:
        self._sessions: dict[str, ReviewerSession] = {}
        self._lock = Lock()

    def create(self, role: str, previous: str | None) -> str:
        with self._lock:
            now = monotonic()
            self._sessions = {
                key: value for key, value in self._sessions.items() if value.expires_at > now
            }
            if previous is not None:
                self._sessions.pop(previous, None)
            if len(self._sessions) >= _MAX_SESSIONS:
                self._sessions.pop(next(iter(self._sessions)))
            key = token_urlsafe(32)
            self._sessions[key] = ReviewerSession(role=role, expires_at=now + SESSION_TTL_SECONDS)
            return key

    def get_role(self, key: str) -> str | None:
        with self._lock:
            session = self._sessions.get(key)
            if session is None:
                return None
            if session.expires_at <= monotonic():
                self._sessions.pop(key, None)
                return None
            return session.role

    def revoke(self, key: str | None) -> None:
        if key is not None:
            with self._lock:
                self._sessions.pop(key, None)
