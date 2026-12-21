"""NEXUS - Persistent enterprise audit logs."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    Index,
    Integer,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class AuditLog(Base):
    """Persistent application audit event."""

    __tablename__ = "audit_logs"

    __table_args__ = (
        CheckConstraint(
            "duration_ms IS NULL OR duration_ms >= 0",
            name="valid_audit_duration",
        ),
        CheckConstraint(
            "status_code IS NULL OR status_code BETWEEN 100 AND 599",
            name="valid_audit_status_code",
        ),
        CheckConstraint(
            "outcome IN ('success', 'failure', 'denied')",
            name="valid_audit_outcome",
        ),
        CheckConstraint(
            "severity IN ('info', 'warning', 'error', 'critical')",
            name="valid_audit_severity",
        ),
        Index(
            "ix_audit_logs_actor_timestamp",
            "actor_id",
            "timestamp",
        ),
        Index(
            "ix_audit_logs_resource",
            "resource_type",
            "resource_id",
        ),
        Index(
            "ix_audit_logs_action_timestamp",
            "action",
            "timestamp",
        ),
        {"schema": "nexus"},
    )

    event_id: Mapped[UUID] = mapped_column(
        Uuid(),
        primary_key=True,
        default=uuid4,
    )

    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    action: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    outcome: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    severity: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    actor_id: Mapped[UUID | None] = mapped_column(
        Uuid(),
        nullable=True,
    )

    resource_id: Mapped[UUID | None] = mapped_column(
        Uuid(),
        nullable=True,
    )

    resource_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    request_id: Mapped[UUID] = mapped_column(
        Uuid(),
        nullable=False,
        index=True,
    )

    status_code: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    duration_ms: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )
