"""NEXUS - Enterprise security analytics."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.schemas.audit_event import AuditAction


class SecurityAnalyticsService:
    """Aggregate recorded security events."""

    def __init__(self, db: Session):
        self.db = db

    def summary(self, hours: int = 24) -> dict:
        if not 1 <= hours <= 720:
            raise ValueError("Invalid monitoring period.")

        end = datetime.now(UTC)
        start = end - timedelta(hours=hours)

        statement = select(
            func.count().label("total_events"),
            func.count()
            .filter(AuditLog.action == AuditAction.LOGIN.value)
            .label("successful_logins"),
            func.count()
            .filter(AuditLog.action == AuditAction.LOGIN_FAILED.value)
            .label("failed_logins"),
            func.count()
            .filter(AuditLog.action == AuditAction.ACCESS_DENIED.value)
            .label("access_denied"),
            func.count()
            .filter(AuditLog.action == AuditAction.SYSTEM_ERROR.value)
            .label("system_errors"),
            func.count().filter(AuditLog.status_code == 429).label("rate_limit_events"),
            func.count()
            .filter(AuditLog.severity == "critical")
            .label("critical_events"),
            func.count(func.distinct(AuditLog.actor_id)).label("unique_recorded_users"),
            func.avg(AuditLog.duration_ms).label("average_latency_ms"),
        ).where(
            AuditLog.timestamp >= start,
            AuditLog.timestamp <= end,
        )

        row = self.db.execute(statement).mappings().one()

        successful = row["successful_logins"]
        failed = row["failed_logins"]

        attempts = successful + failed

        failure_rate = round(failed / attempts * 100, 2) if attempts else 0.0

        return {
            "monitoring_period_hours": hours,
            "generated_at": end,
            "total_events": row["total_events"],
            "successful_logins": successful,
            "failed_logins": failed,
            "login_failure_percentage": failure_rate,
            "access_denied": row["access_denied"],
            "system_errors": row["system_errors"],
            "rate_limit_events": row["rate_limit_events"],
            "critical_events": row["critical_events"],
            "unique_recorded_users": row["unique_recorded_users"],
            "average_audit_latency_ms": round(float(row["average_latency_ms"] or 0), 2),
        }
