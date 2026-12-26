"""Domain exceptions and safe FastAPI exception handlers."""

import logging

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


class FinResearchError(Exception):
    """Base application exception with HTTP status and safe user-facing message."""

    status_code: int = status.HTTP_400_BAD_REQUEST
    error_code: str = "application_error"

    def __init__(self, message: str, status_code: int | None = None, error_code: str | None = None):
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if error_code is not None:
            self.error_code = error_code


class NotFoundError(FinResearchError):
    """Raised when a requested resource does not exist."""

    status_code = status.HTTP_404_NOT_FOUND
    error_code = "not_found"


class ValidationError(FinResearchError):
    """Raised when user input or uploaded data fails validation."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    error_code = "validation_error"


class StorageError(FinResearchError):
    """Raised when file storage operations fail."""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code = "storage_error"


class ExternalServiceError(FinResearchError):
    """Raised when an LLM provider or external news feed fails."""

    status_code = status.HTTP_502_BAD_GATEWAY
    error_code = "external_service_error"


def register_exception_handlers(app: FastAPI) -> None:
    """Attach safe exception handlers so internal traces are never exposed to clients."""

    @app.exception_handler(FinResearchError)
    async def handle_domain_error(_request: Request, exc: FinResearchError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "error_code": exc.error_code},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": "An internal server error occurred. Please check server logs.",
                "error_code": "internal_error",
            },
        )
