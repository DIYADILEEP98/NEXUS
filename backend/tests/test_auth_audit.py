"""NEXUS - Authentication audit tests."""

import asyncio
from uuid import uuid4

import pytest

from app.main import app
from app.middleware.security_audit import SecurityAudit
from app.schemas.audit_event import (
    AuditAction,
    AuditOutcome,
    AuditSeverity,
)


@pytest.mark.parametrize(
    ("route", "code", "action", "outcome", "severity"),
    [
        (
            "/api/v1/auth/login",
            200,
            AuditAction.LOGIN,
            AuditOutcome.SUCCESS,
            AuditSeverity.INFO,
        ),
        (
            "/api/v1/auth/login",
            401,
            AuditAction.LOGIN_FAILED,
            AuditOutcome.FAILURE,
            AuditSeverity.WARNING,
        ),
        (
            "/api/v1/auth/login",
            403,
            AuditAction.LOGIN_FAILED,
            AuditOutcome.FAILURE,
            AuditSeverity.WARNING,
        ),
        (
            "/api/v1/auth/logout",
            200,
            AuditAction.LOGOUT,
            AuditOutcome.SUCCESS,
            AuditSeverity.INFO,
        ),
        (
            "/api/v1/auth/logout",
            204,
            AuditAction.LOGOUT,
            AuditOutcome.SUCCESS,
            AuditSeverity.INFO,
        ),
        (
            "/api/v1/auth/login",
            500,
            AuditAction.SYSTEM_ERROR,
            AuditOutcome.FAILURE,
            AuditSeverity.ERROR,
        ),
        (
            "/api/v1/auth/login",
            429,
            AuditAction.ACCESS_DENIED,
            AuditOutcome.DENIED,
            AuditSeverity.WARNING,
        ),
        (
            "/api/v1/agents",
            403,
            AuditAction.ACCESS_DENIED,
            AuditOutcome.DENIED,
            AuditSeverity.WARNING,
        ),
    ],
)
def test_authentication_classification(route, code, action, outcome, severity):
    result = SecurityAudit.classify_request(
        method="POST",
        route=route,
        status_code=code,
    )

    assert result == (action, outcome, severity)


@pytest.mark.parametrize(
    "route",
    [
        "/api/v1/auth/login",
        "/api/v1/auth/logout",
    ],
)
def test_authentication_routes_registered(route):
    paths = app.openapi()["paths"]

    assert route in paths
    assert "post" in paths[route]


def test_successful_login_event(isolated_security_audit):
    actor_id = uuid4()
    request_id = uuid4()

    asyncio.run(
        SecurityAudit.record(
            request_id=request_id,
            actor_id=actor_id,
            method="POST",
            route="/api/v1/auth/login",
            status_code=200,
            duration_ms=25.5,
        )
    )

    assert len(isolated_security_audit) == 1

    event = isolated_security_audit[0]

    assert event.actor_id == actor_id
    assert event.request_id == request_id
    assert event.action == AuditAction.LOGIN
    assert event.outcome == AuditOutcome.SUCCESS
    assert event.resource_type == "authentication"


def test_failed_login_event(isolated_security_audit):
    asyncio.run(
        SecurityAudit.record(
            request_id=uuid4(),
            method="POST",
            route="/api/v1/auth/login",
            status_code=401,
            duration_ms=15,
        )
    )

    assert len(isolated_security_audit) == 1

    event = isolated_security_audit[0]

    assert event.action == AuditAction.LOGIN_FAILED
    assert event.actor_id is None
    assert event.severity == AuditSeverity.WARNING


def test_logout_event(isolated_security_audit):
    asyncio.run(
        SecurityAudit.record(
            request_id=uuid4(),
            actor_id=uuid4(),
            method="POST",
            route="/api/v1/auth/logout",
            status_code=204,
            duration_ms=12,
        )
    )

    assert len(isolated_security_audit) == 1
    assert isolated_security_audit[0].action == AuditAction.LOGOUT


def test_normal_request_ignored(isolated_security_audit):
    asyncio.run(
        SecurityAudit.record(
            request_id=uuid4(),
            method="GET",
            route="/ready",
            status_code=200,
            duration_ms=5,
        )
    )

    assert isolated_security_audit == []


def test_invalid_login_method():
    result = SecurityAudit.classify_request(
        method="GET",
        route="/api/v1/auth/login",
        status_code=200,
    )

    assert result is None


def test_trailing_slash():
    result = SecurityAudit.classify_request(
        method="POST",
        route="/api/v1/auth/login/",
        status_code=200,
    )

    assert result is not None
    assert result[0] == AuditAction.LOGIN


def test_login_validation_error():
    result = SecurityAudit.classify_request(
        method="POST",
        route="/api/v1/auth/login",
        status_code=422,
    )

    assert result is None
