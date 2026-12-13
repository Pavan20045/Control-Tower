from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.auth import User, require_supervisor
from app.core.database import get_db
from app.core.errors import UnprocessableError
from app.models.exceptions import Severity
from app.models.orders import Priority
from app.schemas.supervisor_report import SupervisorReportRequest
from app.services.idempotency import run_idempotent, scope_idempotency_key
from app.services.supervisor import DashboardFilters, dashboard_snapshot
from app.services.supervisor_report import generate_report

router = APIRouter(prefix="/supervisor", tags=["supervisor"])


@router.get("/dashboard")
def get_supervisor_dashboard(
    db: Annotated[Session, Depends(get_db)],
    _user: Annotated[User, Depends(require_supervisor)],
    location_id: Annotated[int | None, Query(ge=1)] = None,
    sku_id: Annotated[int | None, Query(ge=1)] = None,
    severity: Severity | None = None,
    min_risk: Annotated[int | None, Query(ge=0, le=100)] = None,
    priority: Priority | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    issue_page: Annotated[int, Query(ge=1)] = 1,
    issue_page_size: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict[str, Any]:
    if date_from is not None and date_to is not None and date_from > date_to:
        raise UnprocessableError("date_from must be on or before date_to")
    return dashboard_snapshot(
        db,
        DashboardFilters(
            location_id,
            sku_id,
            severity,
            min_risk,
            priority,
            date_from,
            date_to,
            issue_page,
            issue_page_size,
        ),
    )


@router.post("/reports")
def post_supervisor_report(
    payload: SupervisorReportRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_supervisor)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", max_length=128)] = None,
) -> JSONResponse:
    def action() -> dict[str, Any]:
        return dict(jsonable_encoder(generate_report(db, user, payload)))

    return run_idempotent(
        db,
        scope_idempotency_key(user.username, idempotency_key),
        "POST /api/v1/supervisor/reports",
        payload,
        200,
        action,
        reserve_before_action=True,
    )
