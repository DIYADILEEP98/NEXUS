"""NEXUS - AI Task Execution API."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi import Depends as RBACDepends
from sqlalchemy.orm import Session

from app.api.permissions import require_permissions
from app.api.v1.auth import CurrentUser
from app.core.permissions import Permission
from app.database.dependencies import get_db
from app.llm.prompts.engine import (
    PromptNotFoundError,
    PromptValidationError,
)
from app.schemas.task import TaskResponse
from app.services.scoped_task import ScopedTaskExecutionService

router = APIRouter(
    prefix="/api/v1/tasks",
    tags=["AI Execution"],
)


@router.post(
    "/{task_id}/execute",
    response_model=TaskResponse,
    summary="Execute a queued AI task",
    description="Execute a queued task using its assigned agent, registered prompt and configured AI model.",
    responses={
        400: {"description": "Invalid execution configuration"},
        404: {"description": "Task or prompt not found"},
        409: {"description": "Invalid task state"},
        422: {"description": "Invalid request parameters"},
    },
    dependencies=[RBACDepends(require_permissions(Permission.TASK_EXECUTE))],
)
def execute_task(
    task_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    user: CurrentUser,
) -> TaskResponse:
    """Execute an AI-powered business task."""

    service = ScopedTaskExecutionService(db, user)

    try:
        return service.execute_task(task_id)

    except PromptNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail="Requested prompt was not found.",
        ) from exc

    except PromptValidationError as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid prompt variables.",
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid AI execution configuration.",
        ) from exc
