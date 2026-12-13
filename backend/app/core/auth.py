from dataclasses import dataclass
from enum import Enum
from hmac import compare_digest
from typing import Annotated

from fastapi import Depends, Header, Request
from pydantic import BaseModel

from app.core.config import settings
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.reviewer_attempts import ReviewerAttemptLimiter
from app.core.reviewer_sessions import ReviewerSessions, reviewer_cookie_name


class Role(str, Enum):
    """Application user roles."""

    PLANNER = "planner"
    SUPPORT = "support"
    SUPERVISOR = "supervisor"
    GUEST = "guest"


@dataclass(frozen=True)
class User:
    """Authenticated user context."""

    username: str
    role: Role


class ReviewerResponse(BaseModel):
    role: Role


# Legacy credentials are accepted only in explicit local modes.
_TOKEN_REGISTRY: dict[str, User] = {
    "planner-token": User(username="planner@controltower.local", role=Role.PLANNER),
    "support-token": User(username="support@controltower.local", role=Role.SUPPORT),
}


def get_bearer_user(authorization: str | None = Header(default=None)) -> User:
    """Validate Bearer token and return the authenticated User."""
    token = _bearer_token(authorization)
    if settings.local_demo:
        user = _TOKEN_REGISTRY.get(token)
        if user is not None:
            return user
    return _configured_reviewer(token)


def get_reviewer_user(request: Request, authorization: str | None = Header(default=None)) -> User:
    """Exchange configured credentials only, not the legacy local API tokens."""
    require_reviewer_origin(request)
    limiter: ReviewerAttemptLimiter = request.app.state.reviewer_attempts
    limiter.consume(request.client.host if request.client is not None else "unknown")
    return _configured_reviewer(_bearer_token(authorization), session_exchange=True)


def _bearer_token(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise UnauthorizedError("Missing or invalid Authorization header")
    return authorization.removeprefix("Bearer ").strip()


def _configured_reviewer(token: str, *, session_exchange: bool = False) -> User:
    if not (1 <= len(token) <= 512 and token.isascii() and token not in _TOKEN_REGISTRY):
        raise UnauthorizedError("Invalid bearer token")
    supplied = token.encode("ascii")
    for secret, role in (
        (settings.demo_planner_token, Role.PLANNER),
        (settings.demo_support_token, Role.SUPPORT),
        (settings.demo_supervisor_token, Role.SUPERVISOR),
    ):
        minimum = settings.reviewer_credential_minimum(
            role.value, session_exchange=session_exchange
        )
        if len(token) < minimum:
            continue
        if secret is not None and compare_digest(supplied, secret.get_secret_value().encode()):
            return User(username=f"{role.value}@reviewer.local", role=role)
    raise UnauthorizedError("Invalid bearer token")


def require_reviewer_origin(request: Request) -> None:
    # CORS blocks reading a response, not sending a simple cross-site request.
    if request.headers.get("origin") not in settings.allowed_origins:
        raise ForbiddenError("Untrusted reviewer session origin")


_AUTHENTICATED_ROLES = {Role.PLANNER.value, Role.SUPPORT.value, Role.SUPERVISOR.value}
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def session_cookie_name() -> str:
    """Use the hosted cookie unless the server is in explicit local mode."""
    return reviewer_cookie_name(settings.local_demo)


def get_current_user(request: Request, authorization: str | None = Header(default=None)) -> User:
    if authorization is not None:
        return get_bearer_user(authorization)
    key = request.cookies.get(session_cookie_name())
    if key is not None:
        if request.method not in _SAFE_METHODS:
            require_reviewer_origin(request)
        sessions: ReviewerSessions = request.app.state.reviewer_sessions
        role = sessions.get_role(key)
        if role in _AUTHENTICATED_ROLES:
            return User(username=f"{role}@reviewer.local", role=Role(role))
        raise UnauthorizedError("Reviewer session expired")
    return get_bearer_user(None)


def get_demo_reader(request: Request, authorization: str | None = Header(default=None)) -> User:
    """Allow anonymous use only at explicitly opted-in synthetic demo read routes."""
    if (
        authorization is None
        and session_cookie_name() not in request.cookies
        and settings.public_demo_read_only
    ):
        return User(username="guest@reviewer.local", role=Role.GUEST)
    return get_current_user(request, authorization)


def has_planner_access(role: Role) -> bool:
    """Supervisors inherit Planner permissions without losing their identity."""
    return role in {Role.PLANNER, Role.SUPERVISOR}


def require_planner(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Ensure the authenticated user has Planner permissions."""
    if not has_planner_access(user.role):
        raise ForbiddenError("Planner role required for this operation")
    return user


def require_supervisor(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Restrict supervision-only metrics to an authenticated Supervisor."""
    if user.role != Role.SUPERVISOR:
        raise ForbiddenError("Supervisor role required for this operation")
    return user


def require_communication_writer(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Support can save locally; hosted writes need Planner permissions."""
    if not settings.local_demo and not has_planner_access(user.role):
        raise ForbiddenError("Planner role required to save hosted communications")
    return user
