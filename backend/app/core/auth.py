from dataclasses import dataclass
from enum import Enum
from hmac import compare_digest
from typing import Annotated

from fastapi import Depends, Header, Request
from pydantic import BaseModel

from app.core.config import settings
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.reviewer_sessions import SESSION_COOKIE, ReviewerSessions


class Role(str, Enum):
    """Application user roles."""

    PLANNER = "planner"
    SUPPORT = "support"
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
    if not authorization or not authorization.startswith("Bearer "):
        raise UnauthorizedError("Missing or invalid Authorization header")
    token = authorization.removeprefix("Bearer ").strip()
    if settings.local_demo:
        user = _TOKEN_REGISTRY.get(token)
        if user is not None:
            return user
    elif token not in _TOKEN_REGISTRY and 32 <= len(token) <= 512 and token.isascii():
        supplied = token.encode("ascii")
        for secret, role in (
            (settings.demo_planner_token, Role.PLANNER),
            (settings.demo_support_token, Role.SUPPORT),
        ):
            if secret is not None and compare_digest(
                supplied, secret.get_secret_value().encode("ascii")
            ):
                return User(username=f"{role.value}@reviewer.local", role=role)
    raise UnauthorizedError("Invalid bearer token")


def require_reviewer_origin(request: Request) -> None:
    # CORS blocks reading a response, not sending a simple cross-site request.
    if settings.local_demo or request.headers.get("origin") not in settings.allowed_origins:
        raise ForbiddenError("Untrusted reviewer session origin")


def get_current_user(request: Request, authorization: str | None = Header(default=None)) -> User:
    if authorization is not None:
        return get_bearer_user(authorization)
    key = request.cookies.get(SESSION_COOKIE)
    if key is not None and not settings.local_demo:
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            require_reviewer_origin(request)
        sessions: ReviewerSessions = request.app.state.reviewer_sessions
        role = sessions.get_role(key)
        if role in {Role.PLANNER.value, Role.SUPPORT.value}:
            return User(username=f"{role}@reviewer.local", role=Role(role))
        raise UnauthorizedError("Reviewer session expired")
    return get_bearer_user(None)


def get_demo_reader(request: Request, authorization: str | None = Header(default=None)) -> User:
    """Allow anonymous use only at explicitly opted-in synthetic demo read routes."""
    if (
        authorization is None
        and SESSION_COOKIE not in request.cookies
        and settings.public_demo_read_only
        and not settings.local_demo
    ):
        return User(username="guest@reviewer.local", role=Role.GUEST)
    return get_current_user(request, authorization)


def require_planner(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Ensure the authenticated user has the planner role."""
    if user.role != Role.PLANNER:
        raise ForbiddenError("Planner role required for this operation")
    return user


def require_communication_writer(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Support can save locally; shared hosted communication history is Planner-write only."""
    if not settings.local_demo and user.role != Role.PLANNER:
        raise ForbiddenError("Planner role required to save hosted communications")
    return user
