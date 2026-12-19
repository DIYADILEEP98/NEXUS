"""
NEXUS - Task Service Integration Tests.

Verifies task management, lifecycle transitions,
approval workflows, retries and database recovery.
"""

from unittest.mock import patch
from uuid import uuid4

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.core.exceptions import InvalidPaginationError
from app.core.task_exceptions import (
    InvalidTaskStateError,
    TaskApprovalError,
    TaskAssignmentError,
    TaskDatabaseError,
    TaskNotFoundError,
    TaskRetryLimitError,
)
from app.models.enums import (
    AgentType,
    TaskPriority,
    TaskStatus,
)
from app.schemas import (
    AgentCreate,
    TaskApproval,
    TaskCancellation,
    TaskCreate,
    TaskUpdate,
)
from app.services import AgentService, TaskLifecycleService

# ==========================================
# Shared Fixtures
# ==========================================


@pytest.fixture
def service(db_session):
    return TaskLifecycleService(db_session)


@pytest.fixture
def agent_service(db_session):
    return AgentService(db_session)


@pytest.fixture
def active_agent(agent_service):
    agent = agent_service.create_agent(
        AgentCreate(
            name=f"Research Agent {uuid4().hex}",
            agent_type=AgentType.RESEARCH,
            requires_approval=False,
        )
    )

    return agent_service.activate_agent(agent.id)


@pytest.fixture
def approval_agent(agent_service):
    agent = agent_service.create_agent(
        AgentCreate(
            name=f"Approval Agent {uuid4().hex}",
            agent_type=AgentType.FINANCE,
            requires_approval=True,
        )
    )

    return agent_service.activate_agent(agent.id)


@pytest.fixture
def task(service, active_agent):
    return service.create_task(
        TaskCreate(
            title=f"Research Task {uuid4().hex}",
            agent_id=active_agent.id,
            priority=TaskPriority.HIGH,
            input_data={
                "country": "UAE",
                "industry": "Manufacturing",
            },
        )
    )


@pytest.fixture
def running_task(service, task):
    service.queue_task(task.id)

    return service.start_task(task.id)


@pytest.fixture
def approval_task(service, approval_agent):
    task = service.create_task(
        TaskCreate(
            title="Financial analysis",
            agent_id=approval_agent.id,
        )
    )

    service.queue_task(task.id)
    service.start_task(task.id)

    return service.request_approval(
        task.id,
        {"revenue": 150000, "currency": "AED"},
    )


# ==========================================
# Task Creation and Retrieval
# ==========================================


def test_create_unassigned_task(service):
    result = service.create_task(TaskCreate(title="Unassigned task"))

    assert result.id is not None
    assert result.agent_id is None
    assert result.status == TaskStatus.PENDING


def test_create_assigned_task(task, active_agent):
    assert task.agent_id == active_agent.id
    assert task.priority == TaskPriority.HIGH
    assert task.status == TaskStatus.PENDING


def test_get_task(service, task):
    result = service.get_task(task.id)

    assert result.id == task.id
    assert result.title == task.title


def test_missing_task(service):
    with pytest.raises(TaskNotFoundError):
        service.get_task(uuid4())


def test_update_task(service, task):
    result = service.update_task(
        task.id,
        TaskUpdate(
            title="Updated business research",
            priority=TaskPriority.CRITICAL,
        ),
    )

    assert result.title == "Updated business research"
    assert result.priority == TaskPriority.CRITICAL


def test_update_running_task_rejected(
    service,
    running_task,
):
    with pytest.raises(InvalidTaskStateError):
        service.update_task(
            running_task.id,
            TaskUpdate(title="Blocked update"),
        )


# ==========================================
# Assignment Validation
# ==========================================


def test_assign_agent(service, active_agent):
    task = service.create_task(TaskCreate(title="Assignment test"))

    result = service.assign_agent(
        task.id,
        active_agent.id,
    )

    assert result.agent_id == active_agent.id


def test_unassign_agent(service, task):
    result = service.unassign_agent(task.id)

    assert result.agent_id is None


def test_missing_agent_assignment(service):
    with pytest.raises(TaskAssignmentError):
        service.create_task(
            TaskCreate(
                title="Invalid agent",
                agent_id=uuid4(),
            )
        )


@pytest.mark.parametrize(
    "operation",
    [
        "deactivate_agent",
        "disable_agent",
        "archive_agent",
    ],
)
def test_unavailable_agent_assignment(
    service,
    agent_service,
    active_agent,
    operation,
):
    getattr(agent_service, operation)(active_agent.id)

    with pytest.raises(TaskAssignmentError):
        service.create_task(
            TaskCreate(
                title="Unavailable agent",
                agent_id=active_agent.id,
            )
        )


# ==========================================
# Pagination and Filtering
# ==========================================


def test_list_tasks(service, task):
    result = service.list_tasks(
        search=task.title,
        priority=TaskPriority.HIGH,
        page=1,
        page_size=10,
    )

    assert result.total == 1
    assert result.total_pages == 1
    assert result.items[0].id == task.id


@pytest.mark.parametrize(
    ("page", "size"),
    [
        (0, 10),
        (1, 0),
        (1, 101),
    ],
)
def test_invalid_pagination(service, page, size):
    with pytest.raises(InvalidPaginationError):
        service.list_tasks(
            page=page,
            page_size=size,
        )


def test_conflicting_filters(service):
    with pytest.raises(TaskAssignmentError):
        service.list_tasks(
            agent_id=uuid4(),
            unassigned_only=True,
        )


# ==========================================
# Execution Eligibility
# ==========================================


def test_queue_task(service, task):
    result = service.queue_task(task.id)

    assert result.status == TaskStatus.QUEUED


def test_queue_unassigned_task(service):
    task = service.create_task(TaskCreate(title="Unassigned execution"))

    with pytest.raises(TaskAssignmentError):
        service.queue_task(task.id)


def test_duplicate_queue_rejected(service, task):
    service.queue_task(task.id)

    with pytest.raises(InvalidTaskStateError):
        service.queue_task(task.id)


def test_start_pending_task_rejected(service, task):
    with pytest.raises(InvalidTaskStateError):
        service.start_task(task.id)


def test_start_task(running_task):
    assert running_task.status == TaskStatus.RUNNING
    assert running_task.started_at is not None


def test_disabled_agent_execution_rejected(
    service,
    agent_service,
    active_agent,
    task,
):
    service.queue_task(task.id)

    agent_service.disable_agent(active_agent.id)

    with pytest.raises(TaskAssignmentError):
        service.start_task(task.id)


# ==========================================
# Successful Execution
# ==========================================


def test_complete_task(service, running_task):
    output = {
        "companies_found": 100,
        "qualified_leads": 35,
    }

    result = service.complete_task(
        running_task.id,
        output,
    )

    assert result.status == TaskStatus.COMPLETED
    assert result.output_data == output
    assert result.completed_at is not None


def test_completed_task_cannot_restart(
    service,
    running_task,
):
    service.complete_task(
        running_task.id,
        {"success": True},
    )

    with pytest.raises(InvalidTaskStateError):
        service.start_task(running_task.id)


# ==========================================
# Human Approval
# ==========================================


def test_approval_required(service, approval_agent):
    task = service.create_task(
        TaskCreate(
            title="Approval required",
            agent_id=approval_agent.id,
        )
    )

    service.queue_task(task.id)
    service.start_task(task.id)

    with pytest.raises(TaskApprovalError):
        service.complete_task(
            task.id,
            {"result": "Unapproved"},
        )

    saved = service.get_task(task.id)

    assert saved.status == TaskStatus.RUNNING


def test_approval_request(approval_task):
    assert approval_task.status == TaskStatus.AWAITING_APPROVAL
    assert approval_task.output_data["currency"] == "AED"


def test_empty_approval_output(service, running_task):
    with pytest.raises(TaskApprovalError):
        service.request_approval(
            running_task.id,
            {},
        )


def test_approve_task(service, approval_task):
    result = service.approve_task(
        approval_task.id,
        TaskApproval(
            approved=True,
            comments="Financial results verified",
        ),
    )

    assert result.status == TaskStatus.COMPLETED
    assert result.output_data["revenue"] == 150000
    assert result.completed_at is not None


def test_reject_task(service, approval_task):
    result = service.reject_task(
        approval_task.id,
        TaskApproval(
            approved=False,
            comments="Insufficient evidence",
        ),
    )

    assert result.status == TaskStatus.CANCELLED
    assert result.error_message == "Insufficient evidence"
    assert result.output_data is None


def test_invalid_approval_state(service, task):
    with pytest.raises(TaskApprovalError):
        service.approve_task(
            task.id,
            TaskApproval(approved=True),
        )


def test_invalid_rejection_state(service, task):
    with pytest.raises(TaskApprovalError):
        service.reject_task(
            task.id,
            TaskApproval(
                approved=False,
                comments="Rejected",
            ),
        )


def test_incorrect_approval_decision(
    service,
    approval_task,
):
    with pytest.raises(TaskApprovalError):
        service.approve_task(
            approval_task.id,
            TaskApproval(
                approved=False,
                comments="Rejected",
            ),
        )


def test_incorrect_rejection_decision(
    service,
    approval_task,
):
    with pytest.raises(TaskApprovalError):
        service.reject_task(
            approval_task.id,
            TaskApproval(approved=True),
        )


# ==========================================
# Failure and Retry Management
# ==========================================


def test_failed_task(service, running_task):
    result = service.fail_task(
        running_task.id,
        "Temporary API failure",
    )

    assert result.status == TaskStatus.FAILED
    assert result.error_message == "Temporary API failure"


def test_empty_failure_message(service, running_task):
    with pytest.raises(ValueError):
        service.fail_task(
            running_task.id,
            "   ",
        )


def test_retry_failed_task(service, running_task):
    service.fail_task(
        running_task.id,
        "Temporary failure",
    )

    result = service.retry_task(running_task.id)

    assert result.status == TaskStatus.QUEUED
    assert result.retry_count == 1
    assert result.error_message is None
    assert result.started_at is None


def test_retry_non_failed_task(service, task):
    with pytest.raises(InvalidTaskStateError):
        service.retry_task(task.id)


def test_retry_limit(service, running_task):
    task_id = running_task.id

    for attempt in range(3):
        service.fail_task(
            task_id,
            "Temporary failure",
        )

        retried = service.retry_task(task_id)

        assert retried.retry_count == attempt + 1

        service.start_task(task_id)

    service.fail_task(
        task_id,
        "Final execution failure",
    )

    with pytest.raises(TaskRetryLimitError):
        service.retry_task(task_id)

    saved = service.get_task(task_id)

    assert saved.retry_count == 3
    assert saved.status == TaskStatus.FAILED


# ==========================================
# Cancellation
# ==========================================


def test_cancel_task(service, task):
    result = service.cancel_task(
        task.id,
        TaskCancellation(
            reason="Business requirements changed",
        ),
    )

    assert result.status == TaskStatus.CANCELLED
    assert result.completed_at is not None


def test_cancel_completed_task(service, running_task):
    service.complete_task(
        running_task.id,
        {"success": True},
    )

    with pytest.raises(InvalidTaskStateError):
        service.cancel_task(
            running_task.id,
            TaskCancellation(reason="Invalid cancellation"),
        )


# ==========================================
# Database Failure Recovery
# ==========================================


def test_task_creation_database_failure(
    service,
    db_session,
):
    with (
        patch.object(
            service.repository,
            "create",
            side_effect=SQLAlchemyError("Database failure"),
        ),
        patch.object(
            db_session,
            "rollback",
            wraps=db_session.rollback,
        ) as rollback,
        pytest.raises(TaskDatabaseError),
    ):
        service.create_task(TaskCreate(title="Failure simulation"))

    rollback.assert_called_once()


def test_retrieval_database_failure(service):
    with (
        patch.object(
            service.repository,
            "get_by_id",
            side_effect=SQLAlchemyError("Database unavailable"),
        ),
        pytest.raises(TaskDatabaseError),
    ):
        service.get_task(uuid4())


def test_listing_database_failure(service):
    with (
        patch.object(
            service.repository,
            "list_tasks",
            side_effect=SQLAlchemyError("Database unavailable"),
        ),
        pytest.raises(TaskDatabaseError),
    ):
        service.list_tasks()


def test_task_commit_rollback(service, db_session):
    marker = uuid4().hex

    with (
        patch.object(
            db_session,
            "commit",
            side_effect=SQLAlchemyError("Commit failure"),
        ),
        pytest.raises(TaskDatabaseError),
    ):
        service.create_task(TaskCreate(title=f"Rollback {marker}"))

    result = service.list_tasks(search=marker)

    assert result.total == 0


# ==========================================
# End-to-End Workflow
# ==========================================


def test_complete_recovery_workflow(service, task):
    service.queue_task(task.id)

    service.start_task(task.id)

    service.fail_task(
        task.id,
        "Temporary model timeout",
    )

    service.retry_task(task.id)

    service.start_task(task.id)

    service.complete_task(
        task.id,
        {
            "qualified_leads": 25,
            "success": True,
        },
    )

    result = service.get_task(task.id)

    assert result.status == TaskStatus.COMPLETED
    assert result.retry_count == 1
    assert result.output_data["qualified_leads"] == 25
    assert result.error_message is None
