"""
NEXUS - Task API Schemas.

Defines validation and serialization for task creation,
assignment, updates and execution management.
"""

from datetime import datetime
from typing import Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    model_validator,
)

from app.models.enums import TaskPriority, TaskStatus

# ==========================================
# Base Task Schema
# ==========================================


class TaskBase(BaseModel):
    """Shared task configuration fields."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
    )

    title: str = Field(
        min_length=1,
        max_length=250,
    )

    description: str | None = Field(
        default=None,
        max_length=10000,
    )

    priority: TaskPriority = TaskPriority.MEDIUM

    agent_id: UUID | None = None

    input_data: dict[str, JsonValue] | None = None


# ==========================================
# Task Creation
# ==========================================


class TaskCreate(TaskBase):
    """Validate new task requests."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "title": "Research UAE manufacturing companies",
                    "description": (
                        "Identify potential B2B customers "
                        "and evaluate business opportunities."
                    ),
                    "priority": "high",
                    "agent_id": None,
                    "input_data": {
                        "country": "UAE",
                        "industry": "Manufacturing",
                        "maximum_companies": 50,
                        "minimum_score": 75,
                        "regions": [
                            "Dubai",
                            "Abu Dhabi",
                        ],
                    },
                }
            ]
        }
    )


# ==========================================
# Task Update
# ==========================================


class TaskUpdate(BaseModel):
    """Validate partial task updates."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
    )

    title: str | None = Field(
        default=None,
        min_length=1,
        max_length=250,
    )

    description: str | None = Field(
        default=None,
        max_length=10000,
    )

    priority: TaskPriority | None = None

    input_data: dict[str, JsonValue] | None = None

    @model_validator(mode="after")
    def validate_update(self) -> Self:
        """Prevent invalid task updates."""

        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")

        required_fields = {"title", "priority"}

        for field in self.model_fields_set:
            if field in required_fields and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")

        return self


# ==========================================
# Agent Assignment
# ==========================================


class TaskAssignment(BaseModel):
    """Assign a task to an AI agent."""

    model_config = ConfigDict(
        extra="forbid",
    )

    agent_id: UUID


# ==========================================
# Task Cancellation
# ==========================================


class TaskCancellation(BaseModel):
    """Validate task cancellation requests."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    reason: str = Field(
        min_length=1,
        max_length=1000,
    )


# ==========================================
# Task Approval
# ==========================================


class TaskApproval(BaseModel):
    """Validate human approval decisions."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    approved: bool = Field(strict=True)

    comments: str | None = Field(
        default=None,
        max_length=2000,
    )

    @model_validator(mode="after")
    def validate_decision(self) -> Self:
        """Require an explanation for rejected tasks."""

        if not self.approved and not self.comments:
            raise ValueError("Rejection requires an explanation")

        return self


# ==========================================
# Task Response
# ==========================================


class TaskResponse(TaskBase):
    """Complete task representation."""

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID

    status: TaskStatus

    output_data: dict[str, JsonValue] | None = None

    retry_count: int = Field(ge=0)

    error_message: str | None = None

    started_at: datetime | None = None

    completed_at: datetime | None = None

    created_at: datetime

    updated_at: datetime


# ==========================================
# Task Summary
# ==========================================


class TaskSummary(BaseModel):
    """Lightweight task representation."""

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID

    title: str

    status: TaskStatus

    priority: TaskPriority

    agent_id: UUID | None

    retry_count: int = Field(ge=0)

    started_at: datetime | None = None

    completed_at: datetime | None = None

    created_at: datetime

    updated_at: datetime


# ==========================================
# Paginated Task Response
# ==========================================


class TaskListResponse(BaseModel):
    """Paginated collection of tasks."""

    items: list[TaskSummary]

    total: int = Field(ge=0)

    page: int = Field(ge=1)

    page_size: int = Field(
        ge=1,
        le=100,
    )

    total_pages: int = Field(ge=0)
