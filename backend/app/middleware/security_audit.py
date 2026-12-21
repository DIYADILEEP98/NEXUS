"""NEXUS - Automatic authentication and security auditing."""

import logging
from uuid import UUID

from starlette.concurrency import run_in_threadpool

from app.schemas.audit_event import (
    AuditAction,
    AuditEvent,
    AuditOutcome,
    AuditSeverity,
)
from app.services.audit_log import AuditLogService

logger = logging.getLogger("uvicorn.error")


class SecurityAudit:
    """Classify and persist application security events."""

    LOGIN_PATH = "/api/v1/auth/login"
    LOGOUT_PATH = "/api/v1/auth/logout"

    @staticmethod
    def classify(status_code: int):
        """Classify general HTTP security events."""

        if status_code in {401, 403, 429}:
            return (
                AuditAction.ACCESS_DENIED,
                AuditOutcome.DENIED,
                AuditSeverity.WARNING,
            )

        if status_code >= 500:
            return (
                AuditAction.SYSTEM_ERROR,
                AuditOutcome.FAILURE,
                AuditSeverity.ERROR,
            )

        return None

    @classmethod
    def classify_request(
        cls,
        *,
        method: str,
        route: str,
        status_code: int,
    ):
        """Classify authentication and security events."""

        method = method.upper()
        route = route.rstrip("/")

        if status_code >= 500 or status_code == 429:
            return cls.classify(status_code)

        if method == "POST" and route == cls.LOGIN_PATH:
            if 200 <= status_code < 300:
                return (
                    AuditAction.LOGIN,
                    AuditOutcome.SUCCESS,
                    AuditSeverity.INFO,
                )

            if status_code in {400, 401, 403}:
                return (
                    AuditAction.LOGIN_FAILED,
                    AuditOutcome.FAILURE,
                    AuditSeverity.WARNING,
                )

        if method == "POST" and route == cls.LOGOUT_PATH and 200 <= status_code < 300:
            return (
                AuditAction.LOGOUT,
                AuditOutcome.SUCCESS,
                AuditSeverity.INFO,
            )

        return cls.classify(status_code)

    @classmethod
    async def record(
        cls,
        *,
        request_id: UUID,
        status_code: int,
        duration_ms: float,
        actor_id: UUID | None = None,
        method: str = "",
        route: str = "",
    ) -> None:
        """Persist classified security events."""

        classification = cls.classify_request(
            method=method,
            route=route,
            status_code=status_code,
        )

        if classification is None:
            return

        action, outcome, severity = classification

        authentication_actions = {
            AuditAction.LOGIN,
            AuditAction.LOGIN_FAILED,
            AuditAction.LOGOUT,
        }

        resource_type = (
            "authentication" if action in authentication_actions else "http_request"
        )

        try:
            event = AuditEvent(
                request_id=request_id,
                actor_id=actor_id,
                action=action,
                outcome=outcome,
                severity=severity,
                resource_type=resource_type,
                status_code=status_code,
                duration_ms=round(duration_ms, 2),
            )

            await run_in_threadpool(
                AuditLogService.record_independent,
                event,
            )

        except Exception:
            logger.error(
                "Audit persistence failed. Request ID: %s",
                request_id,
            )
