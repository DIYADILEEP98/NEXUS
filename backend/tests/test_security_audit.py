"""NEXUS - Security audit middleware tests."""

import asyncio
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.middleware.security_audit import SecurityAudit
from app.schemas.audit_event import (
    AuditAction,
    AuditOutcome,
    AuditSeverity,
)


@pytest.mark.parametrize("code", [401, 403, 429])
def test_access_denied_classification(code):
    result = SecurityAudit.classify(code)

    assert result == (
        AuditAction.ACCESS_DENIED,
        AuditOutcome.DENIED,
        AuditSeverity.WARNING,
    )


@pytest.mark.parametrize("code", [500, 502, 503, 504])
def test_server_error_classification(code):
    result = SecurityAudit.classify(code)

    assert result == (
        AuditAction.SYSTEM_ERROR,
        AuditOutcome.FAILURE,
        AuditSeverity.ERROR,
    )


@pytest.mark.parametrize("code", [200, 201, 204, 400, 404, 422])
def test_ignored_status_codes(code):
    assert SecurityAudit.classify(code) is None


def test_unauthorized_request(isolated_security_audit):
    with TestClient(app) as client:
        response = client.get("/api/v1/agents")

    assert response.status_code == 401
    assert len(isolated_security_audit) == 1

    event = isolated_security_audit[0]

    assert event.action == AuditAction.ACCESS_DENIED
    assert event.outcome == AuditOutcome.DENIED
    assert event.status_code == 401
    assert event.actor_id is None

    assert event.request_id == UUID(response.headers["X-Request-ID"])


def test_request_id_uniqueness():
    with TestClient(app) as client:
        first = client.get("/")
        second = client.get("/")

    assert first.headers["X-Request-ID"] != second.headers["X-Request-ID"]


def test_response_duration():
    with TestClient(app) as client:
        response = client.get("/")

    assert float(response.headers["X-Response-Time-Ms"]) >= 0


def test_actor_tracking(isolated_security_audit):
    actor_id = uuid4()

    asyncio.run(
        SecurityAudit.record(
            request_id=uuid4(),
            actor_id=actor_id,
            status_code=403,
            duration_ms=25.5,
        )
    )

    assert len(isolated_security_audit) == 1
    assert isolated_security_audit[0].actor_id == actor_id


def test_successful_request_not_recorded(isolated_security_audit):
    asyncio.run(
        SecurityAudit.record(
            request_id=uuid4(),
            status_code=200,
            duration_ms=10,
        )
    )

    assert isolated_security_audit == []


def test_audit_database_failure():
    with patch(
        "app.middleware.security_audit.AuditLogService.record_independent",
        side_effect=RuntimeError("Database unavailable"),
    ) as mocked:
        asyncio.run(
            SecurityAudit.record(
                request_id=uuid4(),
                status_code=403,
                duration_ms=10,
            )
        )

    mocked.assert_called_once()
