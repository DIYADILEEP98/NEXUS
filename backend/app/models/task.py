"""
NEXUS - Business Task Database Model

Stores business requests, task assignments,
execution states and structured results.
"""

from datetime import datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

import sqlalchemy as ownership_sa
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.orm import mapped_column as ownership_column

from app.database.base import Base
from app.database.mixins import TimestampMixin, UUIDMixin
from app.models.enums import TaskPriority, TaskStatus

if TYPE_CHECKING:
    from app.models.agent import Agent


class Task(UUIDMixin, TimestampMixin, Base):
    """Represent a business task in NEXUS."""

    __tablename__ = "tasks"

    __table_args__ = (
        CheckConstraint(
            "length(trim(title)) > 0",
            name="non_empty_title",
        ),
        CheckConstraint(
            "retry_count >= 0",
            name="valid_retry_count",
        ),
        CheckConstraint(
            "completed_at IS NULL OR started_at IS NULL OR completed_at >= started_at",
            name="valid_execution_time",
        ),
    )

    # Task information

    title: Mapped[str] = mapped_column(
        String(250),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # Task classification

    status: Mapped[TaskStatus] = mapped_column(
        Enum(
            TaskStatus,
            name="task_status",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        default=TaskStatus.PENDING,
        server_default=TaskStatus.PENDING.value,
        nullable=False,
        index=True,
    )

    priority: Mapped[TaskPriority] = mapped_column(
        Enum(
            TaskPriority,
            name="task_priority",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        default=TaskPriority.MEDIUM,
        server_default=TaskPriority.MEDIUM.value,
        nullable=False,
        index=True,
    )

    # Agent assignment

    agent_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey(
            "nexus.agents.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    # Structured task data

    input_data: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    output_data: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    # Execution tracking

    retry_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )

    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Relationship

    agent: Mapped[Agent | None] = relationship(
        "Agent",
        back_populates="tasks",
    )

    owner_id = ownership_column(
        ownership_sa.Uuid(),
        ownership_sa.ForeignKey(
            "nexus.users.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    assigned_user_id = ownership_column(
        ownership_sa.Uuid(),
        ownership_sa.ForeignKey(
            "nexus.users.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    department = ownership_column(
        ownership_sa.String(100),
        nullable=True,
        index=True,
    )
