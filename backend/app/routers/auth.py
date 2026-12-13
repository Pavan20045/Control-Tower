from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response

from app.core.auth import (
    ReviewerResponse,
    User,
    get_demo_reader,
    get_reviewer_user,
    require_reviewer_origin,
    session_cookie_name,
)
from app.core.errors import UnauthorizedError
from app.core.reviewer_sessions import LOCAL_SESSION_COOKIE, SESSION_TTL_SECONDS, ReviewerSessions

router = APIRouter(tags=["auth"])
ReviewerRole = Literal["supervisor", "planner", "support"]


@router.get("/me", response_model=ReviewerResponse)
def get_me(user: Annotated[User, Depends(get_demo_reader)]) -> ReviewerResponse:
    return ReviewerResponse(role=user.role)


def _set_session_cookie(response: Response, value: str, max_age: int) -> None:
    name = session_cookie_name()
    # Render's frontend and API are on distinct sites; partition the hosted cookie.
    attributes = (
        "SameSite=Lax" if name == LOCAL_SESSION_COOKIE else "Secure; SameSite=None; Partitioned"
    )
    response.headers.append(
        "Set-Cookie", f"{name}={value}; Max-Age={max_age}; Path=/; HttpOnly; {attributes}"
    )


def _existing_session(request: Request) -> str | None:
    return request.cookies.get(session_cookie_name())


@router.post("/reviewer-session", response_model=ReviewerResponse)
def sign_in(
    request: Request,
    response: Response,
    user: Annotated[User, Depends(get_reviewer_user)],
    role: ReviewerRole | None = None,
) -> ReviewerResponse:
    require_reviewer_origin(request)
    if role is not None and user.role.value != role:
        raise UnauthorizedError("Incorrect password for the selected role")
    sessions: ReviewerSessions = request.app.state.reviewer_sessions
    key = sessions.create(user.role.value, _existing_session(request))
    _set_session_cookie(response, key, SESSION_TTL_SECONDS)
    return ReviewerResponse(role=user.role)


@router.delete("/reviewer-session", status_code=204)
def sign_out(request: Request) -> Response:
    require_reviewer_origin(request)
    sessions: ReviewerSessions = request.app.state.reviewer_sessions
    sessions.revoke(_existing_session(request))
    response = Response(status_code=204)
    _set_session_cookie(response, "", 0)
    return response
