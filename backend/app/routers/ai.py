from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import User, get_demo_operator, require_planner
from app.core.database import get_db
from app.core.errors import NotFoundError
from app.models.ai import AiInteraction, AiProposal
from app.schemas.ai import (
    AIInteractionResponse,
    AIProposalResponse,
    CustomerMessageDraftResponse,
    ExceptionSummaryResponse,
    PlannerNoteRequest,
    ProposalConfirmRequest,
    ProposalPreviewRequest,
    ShortageInsightsResponse,
)
from app.services.ai_proposals import (
    confirm_proposal,
    create_proposal,
    preview_proposal,
    reject_proposal,
)
from app.services.ai_summary import generate_exception_summary
from app.services.idempotency import run_idempotent

router = APIRouter(prefix="/ai", tags=["ai"])


@router.post("/proposals", response_model=AIProposalResponse, status_code=201)
def post_proposal(
    payload: PlannerNoteRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        p = create_proposal(db, payload.note, user)
        db.flush()
        db.refresh(p)
        return dict(jsonable_encoder(AIProposalResponse.model_validate(p)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint="POST /api/v1/ai/proposals",
        payload=payload,
        status_code=201,
        action=_action,
    )


@router.get("/proposals", response_model=list[AIProposalResponse])
def list_proposals(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_planner)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> list[AIProposalResponse]:
    stmt = (
        select(AiProposal)
        .order_by(AiProposal.created_at.desc(), AiProposal.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return [AIProposalResponse.model_validate(p) for p in db.scalars(stmt)]


@router.get("/proposals/{proposal_id}", response_model=AIProposalResponse)
def get_proposal(
    proposal_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_planner)],
) -> AIProposalResponse:
    p = db.get(AiProposal, proposal_id)
    if not p:
        raise NotFoundError(f"Proposal {proposal_id} not found")
    return AIProposalResponse.model_validate(p)


@router.post("/proposals/{proposal_id}/preview", response_model=AIProposalResponse)
def post_proposal_preview(
    proposal_id: int,
    payload: ProposalPreviewRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        p = preview_proposal(db, proposal_id, payload.action_indices, user)
        return dict(jsonable_encoder(AIProposalResponse.model_validate(p)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint=f"POST /api/v1/ai/proposals/{proposal_id}/preview",
        payload=payload,
        status_code=200,
        action=_action,
    )


@router.post("/proposals/{proposal_id}/confirm", response_model=AIProposalResponse)
def post_proposal_confirm(
    proposal_id: int,
    body: ProposalConfirmRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        p = confirm_proposal(
            db,
            proposal_id,
            user,
            expected_indices=body.action_indices,
            expected_preview_hash=body.preview_hash,
        )
        db.flush()
        db.refresh(p)
        return dict(jsonable_encoder(AIProposalResponse.model_validate(p)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint=f"POST /api/v1/ai/proposals/{proposal_id}/confirm",
        payload=body,
        status_code=200,
        action=_action,
    )


@router.post("/proposals/{proposal_id}/reject", response_model=AIProposalResponse)
def post_proposal_reject(
    proposal_id: int,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_planner)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        p = reject_proposal(db, proposal_id, user)
        db.flush()
        db.refresh(p)
        return dict(jsonable_encoder(AIProposalResponse.model_validate(p)))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint=f"POST /api/v1/ai/proposals/{proposal_id}/reject",
        payload={},
        status_code=200,
        action=_action,
    )


@router.post("/orders/{order_id}/exception-summary", response_model=ExceptionSummaryResponse)
def post_exception_summary(
    order_id: int,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_demo_operator)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    def _action() -> dict[str, Any]:
        summary = generate_exception_summary(db, order_id, user)
        return dict(jsonable_encoder(summary))

    return run_idempotent(
        db=db,
        idempotency_key=idempotency_key,
        endpoint=f"POST /api/v1/ai/orders/{order_id}/exception-summary",
        payload={},
        status_code=200,
        action=_action,
    )


@router.get("/interactions", response_model=list[AIInteractionResponse])
def list_interactions(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_planner)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> list[AIInteractionResponse]:
    stmt = (
        select(AiInteraction)
        .order_by(AiInteraction.created_at.desc(), AiInteraction.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return [AIInteractionResponse.model_validate(i) for i in db.scalars(stmt)]


@router.post("/orders/{order_id}/customer-message", response_model=CustomerMessageDraftResponse)
def generate_order_customer_message(
    order_id: int,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_demo_operator)],
) -> CustomerMessageDraftResponse:
    from app.services.ai_summary import generate_customer_message

    return generate_customer_message(db, order_id, user)


@router.post("/shortage-insights", response_model=ShortageInsightsResponse)
def get_shortage_insights(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_demo_operator)],
    sku_id: int | None = Query(default=None),
) -> ShortageInsightsResponse:
    from app.services.ai_summary import generate_shortage_insights

    return generate_shortage_insights(db, user, sku_id=sku_id)
