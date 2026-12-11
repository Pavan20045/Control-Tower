from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.core.logging import logger


class DomainError(Exception):
    """Base class for domain errors mapped to HTTP responses."""

    status_code: int = 400
    code: str = "DOMAIN_ERROR"

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


class NotFoundError(DomainError):
    status_code = 404
    code = "NOT_FOUND"


class ConflictError(DomainError):
    status_code = 409
    code = "CONFLICT"


class UnprocessableError(DomainError):
    status_code = 422
    code = "UNPROCESSABLE_ENTITY"


class BadRequestError(DomainError):
    status_code = 400
    code = "BAD_REQUEST"


class UnauthorizedError(DomainError):
    status_code = 401
    code = "UNAUTHORIZED"


class ForbiddenError(DomainError):
    status_code = 403
    code = "FORBIDDEN"


class RateLimitError(DomainError):
    status_code = 429
    code = "RATE_LIMITED"

    def __init__(self, message: str, retry_after: int = 60) -> None:
        super().__init__(message, details={"retry_after": retry_after})
        self.retry_after = retry_after


class BadGatewayError(DomainError):
    status_code = 502
    code = "BAD_GATEWAY"


class ServiceUnavailableError(DomainError):
    status_code = 503
    code = "SERVICE_UNAVAILABLE"


def register_error_handlers(app: FastAPI) -> None:
    """Register centralized exception handlers on the FastAPI application."""

    @app.exception_handler(DomainError)
    async def handle_domain_error(request: Request, exc: DomainError) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        headers: dict[str, str] = {}
        if isinstance(exc, RateLimitError):
            headers["Retry-After"] = str(exc.retry_after)
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                    "request_id": request_id,
                }
            },
            headers=headers,
        )

    @app.exception_handler(IntegrityError)
    async def handle_integrity_error(request: Request, exc: IntegrityError) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        orig = getattr(exc, "orig", None)
        errno = orig.args[0] if orig is not None and getattr(orig, "args", None) else None

        sqlstate = getattr(orig, "sqlstate", None)

        if errno == 1062 or sqlstate == "23505":
            return JSONResponse(
                status_code=409,
                content={
                    "error": {
                        "code": "CONFLICT",
                        "message": "Resource already exists or violates a unique constraint",
                        "details": None,
                        "request_id": request_id,
                    }
                },
            )
        if errno == 1452 or sqlstate == "23503":
            return JSONResponse(
                status_code=422,
                content={
                    "error": {
                        "code": "UNPROCESSABLE_ENTITY",
                        "message": "Invalid reference: referenced entity does not exist",
                        "details": None,
                        "request_id": request_id,
                    }
                },
            )
        logger.error("unhandled_integrity_error: %s", exc)
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "INTERNAL_SERVER_ERROR",
                    "message": "Database integrity error",
                    "details": None,
                    "request_id": request_id,
                }
            },
        )
