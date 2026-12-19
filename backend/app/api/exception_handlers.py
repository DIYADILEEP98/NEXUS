"""NEXUS centralized API exception handling."""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.core.exceptions import (
    AgentArchivedError,
    AgentDatabaseError,
    AgentNotFoundError,
    InvalidAgentStateError,
    InvalidPaginationError,
    NexusError,
)


def register_exception_handlers(app: FastAPI) -> None:
    """Register application-level exception handlers."""

    @app.exception_handler(NexusError)
    async def handle_nexus_error(
        request: Request,
        exc: NexusError,
    ) -> JSONResponse:
        """Convert business exceptions into HTTP responses."""

        if isinstance(exc, AgentNotFoundError):
            status_code = status.HTTP_404_NOT_FOUND
            error_code = "AGENT_NOT_FOUND"
            message = str(exc)

        elif isinstance(exc, AgentArchivedError):
            status_code = status.HTTP_409_CONFLICT
            error_code = "AGENT_ARCHIVED"
            message = str(exc)

        elif isinstance(exc, InvalidAgentStateError):
            status_code = status.HTTP_409_CONFLICT
            error_code = "INVALID_AGENT_STATE"
            message = str(exc)

        elif isinstance(exc, InvalidPaginationError):
            status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
            error_code = "INVALID_PAGINATION"
            message = str(exc)

        elif isinstance(exc, AgentDatabaseError):
            status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            error_code = "DATABASE_UNAVAILABLE"
            message = "Database temporarily unavailable"

        else:
            status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
            error_code = "INTERNAL_ERROR"
            message = "An unexpected application error occurred"

        return JSONResponse(
            status_code=status_code,
            content={
                "error": {
                    "code": error_code,
                    "message": message,
                    "path": request.url.path,
                }
            },
        )
