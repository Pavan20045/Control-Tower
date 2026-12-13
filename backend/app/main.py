from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, settings
from app.core.database import SessionLocal
from app.core.errors import register_error_handlers
from app.core.logging import RequestIdMiddleware
from app.core.reviewer_attempts import ReviewerAttemptLimiter
from app.core.reviewer_sessions import ReviewerSessions, reviewer_cookie_name
from app.routers import (
    ai,
    auth,
    dashboard,
    exceptions,
    forecasting,
    health,
    locations,
    order_communications,
    order_lines,
    orders,
    outbound,
    procurement,
    skus,
    supervisor,
    supply,
)


def _disable_reviewer_response_caching(app: FastAPI, cookie_name: str) -> None:
    @app.middleware("http")
    async def prevent_session_caching(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        if cookie_name in request.cookies or request.url.path in {
            "/api/v1/me",
            "/api/v1/reviewer-session",
        }:
            response.headers["Cache-Control"] = "no-store"
        return response


def create_app(
    config: Settings = settings, *, reviewer_session_factory: sessionmaker[Session] = SessionLocal
) -> FastAPI:
    config.validate_reviewer_credentials()
    app = FastAPI(
        title="Supply Chain Order Promising & Inventory Control Tower",
        version="0.1.0",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )
    app.state.reviewer_sessions = ReviewerSessions(reviewer_session_factory)
    app.state.reviewer_attempts = ReviewerAttemptLimiter()

    _disable_reviewer_response_caching(app, reviewer_cookie_name(config.local_demo))
    app.add_middleware(RequestIdMiddleware)
    register_error_handlers(app)
    for router in (
        health.router,
        auth.router,
        dashboard.router,
        skus.router,
        locations.router,
        supply.router,
        procurement.router,
        orders.router,
        order_lines.router,
        order_communications.router,
        outbound.router,
        supervisor.router,
        exceptions.router,
        forecasting.router,
        ai.router,
    ):
        app.include_router(router, prefix="/api/v1")
    return app


app = create_app()
