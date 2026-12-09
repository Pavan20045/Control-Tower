from dataclasses import dataclass
from enum import Enum
from typing import Annotated

from fastapi import Depends, Header

from app.core.errors import ForbiddenError, UnauthorizedError


class Role(str, Enum):
    """Application user roles."""

    PLANNER = "planner"
    SUPPORT = "support"


@dataclass(frozen=True)
class User:
    """Authenticated user context."""

    username: str
    role: Role


# Stub token registry; replace with JWT/OAuth2 introspection in production.
_TOKEN_REGISTRY: dict[str, User] = {
    "planner-token": User(username="planner@controltower.local", role=Role.PLANNER),
    "support-token": User(username="support@controltower.local", role=Role.SUPPORT),
}


def get_current_user(authorization: str | None = Header(default=None)) -> User:
    """Validate Bearer token and return the authenticated User."""
    if not authorization or not authorization.startswith("Bearer "):
        raise UnauthorizedError("Missing or invalid Authorization header")
    token = authorization.removeprefix("Bearer ").strip()
    user = _TOKEN_REGISTRY.get(token)
    if not user:
        raise UnauthorizedError("Invalid bearer token")
    return user


def require_planner(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Ensure the authenticated user has the planner role."""
    if user.role != Role.PLANNER:
        raise ForbiddenError("Planner role required for this operation")
    return user
