"""
NEXUS - Task Schema Validation Tests.

Verifies task creation, updates, assignment,
approval, cancellation and response serialization.
"""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.models.enums import TaskPriority, TaskStatus
from app.schemas import (
    TaskApproval,
    TaskAssignment,
    TaskCancellation,
    TaskCreate,
    TaskListResponse,
    TaskResponse,
    TaskSummary,
    TaskUpdate,
)

# ==========================================
# Task Creation
# ==========================================


def test_valid_task_creation():
    task = TaskCreate(
        title="Research UAE companies",
        description="Identify potential B2B customers",
    )

    assert task.title == "Research UAE companies"
    assert task.priority == TaskPriority.MEDIUM
    assert task.agent_id is None
    assert task.input_data is None


def test_task_with_structured_input():
    data = {
        "country": "UAE",
        "maximum_companies": 50,
        "filters": {
            "active": True,
            "regions": ["Dubai", "Abu Dhabi"],
        },
    }

    task = TaskCreate(
        title="Market research",
        input_data=data,
    )

    assert task.input_data == data


# ==========================================
# Priority Validation
# ==========================================


@pytest.mark.parametrize(
    "priority",
    ["low", "medium", "high", "critical"],
)
def test_valid_task_priorities(priority):
    task = TaskCreate(
        title="Priority validation",
        priority=priority,
    )

    assert task.priority.value == priority


# ==========================================
# Invalid Task Creation
# ==========================================


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("title", ""),
        ("title", "   "),
        ("title", "A" * 251),
        ("description", "A" * 10001),
        ("priority", "urgent"),
        ("agent_id", "invalid-uuid"),
        ("input_data", "invalid-data"),
        ("status", "completed"),
        ("retry_count", 10),
    ],
)
def test_invalid_task_creation(field, value):
    payload = {
        "title": "Validation task",
    }

    payload[field] = value

    with pytest.raises(ValidationError) as error:
        TaskCreate.model_validate(payload)

    assert any(item["loc"][0] == field for item in error.value.errors())


# ==========================================
# Task Updates
# ==========================================


def test_valid_task_update():
    update = TaskUpdate(
        title="Updated research task",
        priority=TaskPriority.HIGH,
    )

    result = update.model_dump(exclude_unset=True)

    assert result["title"] == "Updated research task"
    assert result["priority"] == TaskPriority.HIGH
    assert "description" not in result


def test_empty_task_update():
    with pytest.raises(
        ValidationError,
        match="At least one field must be provided",
    ):
        TaskUpdate()


@pytest.mark.parametrize(
    "field",
    ["title", "priority"],
)
def test_null_task_update(field):
    with pytest.raises(
        ValidationError,
        match=f"{field} cannot be null",
    ):
        TaskUpdate.model_validate({field: None})


def test_clear_task_description():
    update = TaskUpdate(description=None)

    assert update.model_dump(exclude_unset=True) == {"description": None}


# ==========================================
# Agent Assignment
# ==========================================


def test_valid_task_assignment():
    agent_id = uuid4()

    assignment = TaskAssignment(agent_id=agent_id)

    assert assignment.agent_id == agent_id


def test_invalid_task_assignment():
    with pytest.raises(ValidationError):
        TaskAssignment.model_validate({"agent_id": "invalid-uuid"})


# ==========================================
# Human Approval
# ==========================================


def test_task_approval():
    decision = TaskApproval(approved=True)

    assert decision.approved is True
    assert decision.comments is None


def test_task_rejection():
    decision = TaskApproval(
        approved=False,
        comments="Insufficient supporting evidence",
    )

    assert decision.approved is False
    assert decision.comments is not None


def test_rejection_without_explanation():
    with pytest.raises(
        ValidationError,
        match="Rejection requires an explanation",
    ):
        TaskApproval(approved=False)


def test_invalid_approval_type():
    with pytest.raises(ValidationError):
        TaskApproval.model_validate({"approved": "yes"})


# ==========================================
# Task Cancellation
# ==========================================


def test_valid_task_cancellation():
    cancellation = TaskCancellation(reason="Business requirements changed")

    assert cancellation.reason == ("Business requirements changed")


def test_empty_cancellation_reason():
    with pytest.raises(ValidationError):
        TaskCancellation(reason="   ")


# ==========================================
# Task Response Serialization
# ==========================================


def test_task_response_serialization():
    task_id = uuid4()
    timestamp = datetime.now(UTC)

    task = TaskResponse(
        id=task_id,
        title="Financial analysis",
        priority=TaskPriority.HIGH,
        status=TaskStatus.COMPLETED,
        retry_count=0,
        created_at=timestamp,
        updated_at=timestamp,
        started_at=timestamp,
        completed_at=timestamp,
        output_data={
            "revenue": 150000,
            "currency": "AED",
        },
    )

    result = task.model_dump(mode="json")

    assert result["id"] == str(task_id)
    assert result["status"] == "completed"
    assert result["output_data"]["currency"] == "AED"

    summary = TaskSummary.model_validate(task)

    assert summary.id == task_id
    assert "output_data" not in summary.model_dump()

    page = TaskListResponse(
        items=[summary],
        total=1,
        page=1,
        page_size=10,
        total_pages=1,
    )

    assert page.total == 1
    assert len(page.items) == 1


# ==========================================
# Pagination Validation
# ==========================================


def test_invalid_task_pagination():
    with pytest.raises(ValidationError):
        TaskListResponse(
            items=[],
            total=0,
            page=0,
            page_size=101,
            total_pages=0,
        )
