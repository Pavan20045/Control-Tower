from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.auth import User, get_demo_reader
from app.core.database import get_db
from app.schemas.dashboard import DashboardCounts
from app.services.dashboard import get_dashboard_counts

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/counts")
def get_counts(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_demo_reader)],
) -> DashboardCounts:
    """Expose only counts for surfaces already visible to demo readers."""
    return get_dashboard_counts(db)
