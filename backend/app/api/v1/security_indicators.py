"""Administrator-only aggregate monitoring. No event payloads leave this route."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Response
from pydantic import BaseModel
from sqlalchemy import func, select

from app.api.v1.audit_logs import DatabaseSession, require_admin
from app.api.v1.auth import CurrentUser
from app.models.audit_log import AuditLog
from app.services.security_indicators import WINDOW_MINUTES, Counts, Signal, evaluate

router = APIRouter(prefix="/api/v1/security", tags=["Security Analytics"])


class IndicatorReport(BaseModel):
    window_start: datetime
    window_end: datetime
    counts: Counts
    signals: list[Signal]


@router.get("/indicators", response_model=IndicatorReport)
def security_indicators(user: CurrentUser, db: DatabaseSession, response: Response):
    """Review signals across the last 15 minutes of recorded audit events."""
    require_admin(user)
    response.headers["Cache-Control"] = "no-store"
    end = datetime.now(UTC)
    start = end - timedelta(minutes=WINDOW_MINUTES)
    count = func.count()
    statement = select(
        count.filter(AuditLog.action == "login", AuditLog.outcome == "success"),
        count.filter(AuditLog.action == "login_failed", AuditLog.outcome == "failure"),
        count.filter(AuditLog.status_code == 429),
        count.filter(AuditLog.action == "system_error"),
    ).where(AuditLog.timestamp >= start, AuditLog.timestamp < end)
    counts = Counts(*db.execute(statement).one())
    return IndicatorReport(
        window_start=start, window_end=end, counts=counts, signals=evaluate(counts)
    )
