"""NEXUS task API exception handlers."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.core.task_exceptions import (
    InvalidTaskStateError,
    TaskApprovalError,
    TaskAssignmentError,
    TaskDatabaseError,
    TaskNotFoundError,
    TaskRetryLimitError,
)

TASK_ERROR_MAP = {
    TaskNotFoundError: (404, "TASK_NOT_FOUND"),
    InvalidTaskStateError: (409, "INVALID_TASK_STATE"),
    TaskAssignmentError: (409, "TASK_ASSIGNMENT_ERROR"),
    TaskRetryLimitError: (409, "TASK_RETRY_LIMIT"),
    TaskApprovalError: (409, "TASK_APPROVAL_ERROR"),
    TaskDatabaseError: (503, "TASK_DATABASE_ERROR"),
}


async def handle_task_error(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    """Convert task exceptions into HTTP responses."""

    status_code, error_code = TASK_ERROR_MAP.get(
        type(exc),
        (500, "INTERNAL_ERROR"),
    )

    message = "Task service temporarily unavailable" if status_code >= 500 else str(exc)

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


def register_task_exception_handlers(
    app: FastAPI,
) -> None:
    """Register task-specific exception handlers."""

    for exception_type in TASK_ERROR_MAP:
        app.add_exception_handler(
            exception_type,
            handle_task_error,
        )
