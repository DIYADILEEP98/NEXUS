"""
NEXUS - AI Agent Database Model

Stores AI agent configurations, execution limits
and operational settings.
"""

from typing import TYPE_CHECKING

import sqlalchemy as ownership_sa
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Enum,
    Float,
    Integer,
    String,
    Text,
    false,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.orm import mapped_column as ownership_column

from app.database.base import Base
from app.database.mixins import TimestampMixin, UUIDMixin
from app.models.enums import AgentStatus, AgentType

if TYPE_CHECKING:
    from app.models.task import Task


class Agent(UUIDMixin, TimestampMixin, Base):
    """Represent a configurable AI agent."""

    __tablename__ = "agents"

    # ==========================================
    # Database Constraints
    # ==========================================

    __table_args__ = (
        CheckConstraint(
            "temperature >= 0 AND temperature <= 2",
            name="valid_temperature",
        ),
        CheckConstraint(
            "max_steps >= 1 AND max_steps <= 100",
            name="valid_max_steps",
        ),
        CheckConstraint(
            "length(trim(name)) > 0",
            name="non_empty_name",
        ),
    )

    # ==========================================
    # Agent Identity
    # ==========================================

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
        index=True,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # ==========================================
    # Agent Classification
    # ==========================================

    agent_type: Mapped[AgentType] = mapped_column(
        Enum(
            AgentType,
            name="agent_type",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
        index=True,
    )

    status: Mapped[AgentStatus] = mapped_column(
        Enum(
            AgentStatus,
            name="agent_status",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        default=AgentStatus.INACTIVE,
        server_default=AgentStatus.INACTIVE.value,
        nullable=False,
        index=True,
    )

    department: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    # ==========================================
    # Language Model Configuration
    # ==========================================

    model_provider: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    model_name: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    system_prompt: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    temperature: Mapped[float] = mapped_column(
        Float,
        default=0.3,
        server_default="0.3",
        nullable=False,
    )

    # ==========================================
    # Execution Controls
    # ==========================================

    max_steps: Mapped[int] = mapped_column(
        Integer,
        default=10,
        server_default="10",
        nullable=False,
    )

    requires_approval: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=true(),
        nullable=False,
    )

    is_archived: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=false(),
        nullable=False,
    )

    # ==========================================
    # Database Relationships
    # ==========================================

    tasks: Mapped[list[Task]] = relationship(
        "Task",
        back_populates="agent",
        passive_deletes=True,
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
