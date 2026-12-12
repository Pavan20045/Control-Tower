from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.core.auth import (
    ReviewerResponse,
    User,
    get_bearer_user,
    get_demo_reader,
    require_reviewer_origin,
)
from app.core.reviewer_sessions import SESSION_COOKIE, SESSION_TTL_SECONDS, ReviewerSessions

router = APIRouter(tags=["auth"])


@router.get("/me", response_model=ReviewerResponse)
def get_me(user: Annotated[User, Depends(get_demo_reader)]) -> ReviewerResponse:
    return ReviewerResponse(role=user.role)


def _set_session_cookie(response: Response, value: str, max_age: int) -> None:
    # Render's site and API are on distinct sites. Partition the cookie to the demo.
    response.headers.append(
        "Set-Cookie",
        f"{SESSION_COOKIE}={value}; Max-Age={max_age}; Path=/; Secure; HttpOnly; "
        "SameSite=None; Partitioned",
    )


@router.post("/reviewer-session", response_model=ReviewerResponse)
def sign_in(
    request: Request, response: Response, user: Annotated[User, Depends(get_bearer_user)]
) -> ReviewerResponse:
    require_reviewer_origin(request)
    sessions: ReviewerSessions = request.app.state.reviewer_sessions
    key = sessions.create(user.role.value, request.cookies.get(SESSION_COOKIE))
    _set_session_cookie(response, key, SESSION_TTL_SECONDS)
    return ReviewerResponse(role=user.role)


@router.delete("/reviewer-session", status_code=204)
def sign_out(request: Request) -> Response:
    require_reviewer_origin(request)
    sessions: ReviewerSessions = request.app.state.reviewer_sessions
    sessions.revoke(request.cookies.get(SESSION_COOKIE))
    response = Response(status_code=204)
    _set_session_cookie(response, "", 0)
    return response
