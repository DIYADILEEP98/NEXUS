"""NEXUS - Enterprise audit logging service."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.database.session import create_session
from app.repositories.audit_log import AuditLogRepository
from app.schemas.audit_event import AuditEvent


class AuditLogService:
    """Record validated application events."""

    def __init__(self, db: Session):
        self.repository = AuditLogRepository(db)

    def record(self, event: AuditEvent) -> UUID:
        """Record an event within the caller's transaction."""

        record = self.repository.create(event)

        return record.event_id

    @staticmethod
    def record_independent(event: AuditEvent) -> UUID:
        """Persist an event using an independent transaction."""

        with create_session() as db, db.begin():
            repository = AuditLogRepository(db)

            record = repository.create(event)

            return record.event_id
