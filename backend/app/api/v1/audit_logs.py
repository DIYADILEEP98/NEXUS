"""NEXUS - Administrator audit history API."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api.v1.auth import CurrentUser
from app.database.dependencies import get_db
from app.models.user import UserRole
from app.repositories.audit_log import AuditLogRepository
from app.schemas.audit_event import AuditAction, AuditEvent, AuditOutcome

router = APIRouter(
    prefix="/api/v1/audit-logs",
    tags=["Audit Logs"],
)

DatabaseSession = Annotated[Session, Depends(get_db)]


def require_admin(user: CurrentUser) -> None:
    """Restrict audit history to verified administrators."""

    if user.role != UserRole.ADMIN or not user.is_active or not user.is_verified:
        raise HTTPException(
            status_code=403,
            detail="Administrator access required.",
        )


@router.get(
    "",
    response_model=list[AuditEvent],
    summary="Retrieve audit history",
)
def list_audit_logs(
    user: CurrentUser,
    db: DatabaseSession,
    response: Response,
    actor_id: UUID | None = None,
    request_id: UUID | None = None,
    resource_id: UUID | None = None,
    action: AuditAction | None = None,
    outcome: AuditOutcome | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    require_admin(user)

    response.headers["Cache-Control"] = "no-store"

    repository = AuditLogRepository(db)

    records = repository.list_events(
        actor_id=actor_id,
        request_id=request_id,
        resource_id=resource_id,
        action=action.value if action else None,
        outcome=outcome.value if outcome else None,
        offset=offset,
        limit=limit,
    )

    return [
        AuditEvent.model_validate(record, from_attributes=True) for record in records
    ]


@router.get(
    "/count",
    response_model=dict[str, int],
    summary="Count recorded audit events",
)
def count_audit_logs(
    user: CurrentUser,
    db: DatabaseSession,
    response: Response,
):
    require_admin(user)

    response.headers["Cache-Control"] = "no-store"

    return {
        "total_events": AuditLogRepository(db).count(),
    }


@router.get(
    "/{event_id}",
    response_model=AuditEvent,
    summary="Retrieve an individual audit event",
)
def get_audit_log(
    event_id: UUID,
    user: CurrentUser,
    db: DatabaseSession,
    response: Response,
):
    require_admin(user)

    response.headers["Cache-Control"] = "no-store"

    record = AuditLogRepository(db).get_by_id(event_id)

    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Audit event not found.",
        )

    return AuditEvent.model_validate(
        record,
        from_attributes=True,
    )
