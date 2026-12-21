"""NEXUS - Append-only audit log repository."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.schemas.audit_event import AuditEvent


class AuditLogRepository:
    """Persist and retrieve audit events."""

    def __init__(self, db: Session):
        self.db = db

    def create(self, event: AuditEvent) -> AuditLog:
        record = AuditLog(
            event_id=event.event_id,
            timestamp=event.timestamp,
            action=event.action.value,
            outcome=event.outcome.value,
            severity=event.severity.value,
            actor_id=event.actor_id,
            resource_id=event.resource_id,
            resource_type=event.resource_type,
            request_id=event.request_id,
            status_code=event.status_code,
            duration_ms=event.duration_ms,
        )

        self.db.add(record)
        self.db.flush()

        return record

    def get_by_id(self, event_id: UUID) -> AuditLog | None:
        return self.db.get(AuditLog, event_id)

    def count(self) -> int:
        statement = select(func.count()).select_from(AuditLog)

        return self.db.execute(statement).scalar_one()

    def list_events(
        self,
        *,
        actor_id: UUID | None = None,
        request_id: UUID | None = None,
        resource_id: UUID | None = None,
        action: str | None = None,
        outcome: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[AuditLog]:
        if offset < 0 or not 1 <= limit <= 100:
            raise ValueError("Invalid pagination.")

        statement = select(AuditLog)

        if actor_id is not None:
            statement = statement.where(AuditLog.actor_id == actor_id)

        if request_id is not None:
            statement = statement.where(AuditLog.request_id == request_id)

        if resource_id is not None:
            statement = statement.where(AuditLog.resource_id == resource_id)

        if action is not None:
            statement = statement.where(AuditLog.action == action)

        if outcome is not None:
            statement = statement.where(AuditLog.outcome == outcome)

        statement = (
            statement.order_by(
                AuditLog.timestamp.desc(),
                AuditLog.event_id.desc(),
            )
            .offset(offset)
            .limit(limit)
        )

        return list(self.db.scalars(statement))
