"""
NEXUS - Task Management REST API.

Provides task management, assignment, execution,
approval, cancellation and retry operations.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi import Depends as RBACDepends
from pydantic import BaseModel, ConfigDict, Field, JsonValue
from sqlalchemy.orm import Session

from app.api.permissions import require_permissions
from app.api.v1.auth import CurrentUser
from app.core.permissions import Permission
from app.database.dependencies import get_db
from app.models.enums import TaskPriority, TaskStatus
from app.schemas.task import (
    TaskApproval,
    TaskAssignment,
    TaskCancellation,
    TaskCreate,
    TaskListResponse,
    TaskResponse,
    TaskUpdate,
)
from app.services import TaskLifecycleService
from app.services.scoped_task import ScopedTaskLifecycleService

router = APIRouter(
    prefix="/api/v1/tasks",
    tags=["Tasks"],
    responses={
        404: {"description": "Task not found"},
        409: {"description": "Invalid task operation"},
        422: {"description": "Validation error"},
        503: {"description": "Database unavailable"},
    },
)


# ==========================================
# Request Models
# ==========================================


class TaskExecutionOutput(BaseModel):
    """Structured execution results."""

    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )

    output_data: dict[str, JsonValue] = Field(
        min_length=1,
    )


class TaskFailure(BaseModel):
    """Task failure information."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    error_message: str = Field(
        min_length=1,
        max_length=5000,
    )


# ==========================================
# Service Dependency
# ==========================================


def get_task_service(
    db: Annotated[Session, Depends(get_db)],
    user: CurrentUser,
) -> TaskLifecycleService:
    """Provide task lifecycle service."""

    return ScopedTaskLifecycleService(db, user)


TaskServiceDependency = Annotated[
    TaskLifecycleService,
    Depends(get_task_service),
]


# ==========================================
# 1. Create Task
# ==========================================


@router.post(
    "",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a task",
    dependencies=[RBACDepends(require_permissions(Permission.TASK_CREATE))],
)
def create_task(
    data: TaskCreate,
    service: TaskServiceDependency,
) -> TaskResponse:
    return service.create_task(data)


# ==========================================
# 2. List Tasks
# ==========================================


@router.get(
    "",
    response_model=TaskListResponse,
    summary="List and filter tasks",
    dependencies=[RBACDepends(require_permissions(Permission.TASK_READ))],
)
def list_tasks(
    service: TaskServiceDependency,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    search: Annotated[
        str | None,
        Query(max_length=200),
    ] = None,
    status: TaskStatus | None = None,
    priority: TaskPriority | None = None,
    agent_id: UUID | None = None,
    unassigned_only: bool = False,
) -> TaskListResponse:
    return service.list_tasks(
        page=page,
        page_size=page_size,
        search=search,
        status=status,
        priority=priority,
        agent_id=agent_id,
        unassigned_only=unassigned_only,
    )


# ==========================================
# 3. Retrieve Task
# ==========================================


@router.get(
    "/{task_id}",
    response_model=TaskResponse,
    summary="Retrieve a task",
    dependencies=[RBACDepends(require_permissions(Permission.TASK_READ))],
)
def get_task(
    task_id: UUID,
    service: TaskServiceDependency,
) -> TaskResponse:
    return service.get_task(task_id)


# ==========================================
# 4. Update Task
# ==========================================


@router.patch(
    "/{task_id}",
    response_model=TaskResponse,
    summary="Update a pending task",
    dependencies=[RBACDepends(require_permissions(Permission.TASK_UPDATE))],
)
def update_task(
    task_id: UUID,
    data: TaskUpdate,
    service: TaskServiceDependency,
) -> TaskResponse:
    return service.update_task(task_id, data)


# ==========================================
# 5. Assign Agent
# ==========================================


@router.post(
    "/{task_id}/assign",
    response_model=TaskResponse,
    summary="Assign an AI agent",
    dependencies=[RBACDepends(require_permissions(Permission.TASK_UPDATE))],
)
def assign_agent(
    task_id: UUID,
    data: TaskAssignment,
    service: TaskServiceDependency,
) -> TaskResponse:
    return service.assign_agent(
        task_id,
        data.agent_id,
    )


# ==========================================
# 6. Unassign Agent
# ==========================================


@router.post(
    "/{task_id}/unassign",
    response_model=TaskResponse,
    summary="Remove agent assignment",
    dependencies=[RBACDepends(require_permissions(Permission.TASK_UPDATE))],
)
def unassign_agent(
    task_id: UUID,
    service: TaskServiceDependency,
) -> TaskResponse:
    return service.unassign_agent(task_id)


# ==========================================
# 7. Queue Task
# ==========================================


@router.post(
    "/{task_id}/queue",
    response_model=TaskResponse,
    summary="Queue a task",
    dependencies=[RBACDepends(require_permissions(Permission.TASK_EXECUTE))],
)
def queue_task(
    task_id: UUID,
    service: TaskServiceDependency,
) -> TaskResponse:
    return service.queue_task(task_id)


# ==========================================
# 8. Start Task
# ==========================================


@router.post(
    "/{task_id}/start",
    response_model=TaskResponse,
    summary="Mark a task as running",
    dependencies=[RBACDepends(require_permissions(Permission.TASK_EXECUTE))],
)
def start_task(
    task_id: UUID,
    service: TaskServiceDependency,
) -> TaskResponse:
    return service.start_task(task_id)


# ==========================================
# 9. Request Approval
# ==========================================


@router.post(
    "/{task_id}/request-approval",
    response_model=TaskResponse,
    summary="Submit results for human approval",
    dependencies=[RBACDepends(require_permissions(Permission.TASK_EXECUTE))],
)
def request_approval(
    task_id: UUID,
    data: TaskExecutionOutput,
    service: TaskServiceDependency,
) -> TaskResponse:
    return service.request_approval(
        task_id,
        data.output_data,
    )


# ==========================================
# 10. Approve Task
# ==========================================


@router.post(
    "/{task_id}/approve",
    response_model=TaskResponse,
    summary="Approve proposed task results",
    dependencies=[RBACDepends(require_permissions(Permission.TASK_APPROVE))],
)
def approve_task(
    task_id: UUID,
    data: TaskApproval,
    service: TaskServiceDependency,
) -> TaskResponse:
    return service.approve_task(
        task_id,
        data,
    )


# ==========================================
# 11. Reject Task
# ==========================================


@router.post(
    "/{task_id}/reject",
    response_model=TaskResponse,
    summary="Reject proposed task results",
    dependencies=[RBACDepends(require_permissions(Permission.TASK_APPROVE))],
)
def reject_task(
    task_id: UUID,
    data: TaskApproval,
    service: TaskServiceDependency,
) -> TaskResponse:
    return service.reject_task(
        task_id,
        data,
    )


# ==========================================
# 12. Complete Task
# ==========================================


@router.post(
    "/{task_id}/complete",
    response_model=TaskResponse,
    summary="Record successful execution results",
    dependencies=[RBACDepends(require_permissions(Permission.TASK_APPROVE))],
)
def complete_task(
    task_id: UUID,
    data: TaskExecutionOutput,
    service: TaskServiceDependency,
) -> TaskResponse:
    return service.complete_task(
        task_id,
        data.output_data,
    )


# ==========================================
# 13. Fail Task
# ==========================================


@router.post(
    "/{task_id}/fail",
    response_model=TaskResponse,
    summary="Record execution failure",
    dependencies=[RBACDepends(require_permissions(Permission.TASK_UPDATE))],
)
def fail_task(
    task_id: UUID,
    data: TaskFailure,
    service: TaskServiceDependency,
) -> TaskResponse:
    return service.fail_task(
        task_id,
        data.error_message,
    )


# ==========================================
# 14. Retry Task
# ==========================================


@router.post(
    "/{task_id}/retry",
    response_model=TaskResponse,
    summary="Retry a failed task",
    dependencies=[RBACDepends(require_permissions(Permission.TASK_EXECUTE))],
)
def retry_task(
    task_id: UUID,
    service: TaskServiceDependency,
) -> TaskResponse:
    return service.retry_task(task_id)


# ==========================================
# 15. Cancel Task
# ==========================================


@router.post(
    "/{task_id}/cancel",
    response_model=TaskResponse,
    summary="Cancel an eligible task",
    dependencies=[RBACDepends(require_permissions(Permission.TASK_CANCEL))],
)
def cancel_task(
    task_id: UUID,
    data: TaskCancellation,
    service: TaskServiceDependency,
) -> TaskResponse:
    return service.cancel_task(
        task_id,
        data,
    )
