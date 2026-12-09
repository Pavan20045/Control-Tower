from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check(db: Annotated[Session, Depends(get_db)]) -> JSONResponse:
    """Return service and database health status."""
    db_status = "ok"
    status_code = 200
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        db_status = "unavailable"
        status_code = 503

    return JSONResponse(
        status_code=status_code,
        content={
            "status": "ok" if status_code == 200 else "degraded",
            "db": db_status,
            "environment": settings.environment,
            "ai_provider": settings.ai_provider,
        },
    )
