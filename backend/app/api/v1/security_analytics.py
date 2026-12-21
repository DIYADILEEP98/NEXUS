"""NEXUS - Administrator security analytics API."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel

from app.api.v1.audit_logs import DatabaseSession, require_admin
from app.api.v1.auth import CurrentUser
from app.services.security_analytics import SecurityAnalyticsService

router = APIRouter(
    prefix="/api/v1/security",
    tags=["Security Analytics"],
)


class SecuritySummary(BaseModel):
    monitoring_period_hours: int
    generated_at: datetime
    total_events: int
    successful_logins: int
    failed_logins: int
    login_failure_percentage: float
    access_denied: int
    system_errors: int
    rate_limit_events: int
    critical_events: int
    unique_recorded_users: int
    average_audit_latency_ms: float


@router.get(
    "/summary",
    response_model=SecuritySummary,
    summary="Retrieve enterprise security dashboard metrics",
)
def security_summary(
    user: CurrentUser,
    db: DatabaseSession,
    response: Response,
    hours: Annotated[int, Query(ge=1, le=720)] = 24,
):
    require_admin(user)

    response.headers["Cache-Control"] = "no-store"

    service = SecurityAnalyticsService(db)

    return service.summary(hours)
