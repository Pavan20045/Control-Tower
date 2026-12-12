from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel

from app.core.auth import Role, User, get_current_user

router = APIRouter(tags=["auth"])


class ReviewerResponse(BaseModel):
    role: Role


@router.get("/me", response_model=ReviewerResponse)
def get_me(
    response: Response, user: Annotated[User, Depends(get_current_user)]
) -> ReviewerResponse:
    response.headers["Cache-Control"] = "no-store"
    return ReviewerResponse(role=user.role)
