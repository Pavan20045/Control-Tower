from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel

from app.core.auth import Role, User, get_demo_reader

router = APIRouter(tags=["auth"])


class ReviewerResponse(BaseModel):
    role: Role


@router.get("/me", response_model=ReviewerResponse)
def get_me(response: Response, user: Annotated[User, Depends(get_demo_reader)]) -> ReviewerResponse:
    response.headers["Cache-Control"] = "no-store"
    return ReviewerResponse(role=user.role)
