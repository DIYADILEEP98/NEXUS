"""Exercise NEXUS security analytics with a fixed clock and rollback-only fixtures."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.v1 import security_indicators
from app.database.dependencies import get_db
from app.main import app
from app.models.user import UserRole
from app.repositories.audit_log import AuditLogRepository
from app.schemas.audit_event import AuditAction, AuditEvent, AuditOutcome, AuditSeverity
from app.services import security_analytics

SUMMARY = "/api/v1/security/summary"
SIGNALS = "/api/v1/security/indicators"


class FrozenClock(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2041, 6, 15, 12, tzinfo=tz)


@pytest.fixture
def admin(db_session, _business_identity, monkeypatch):
    _business_identity.role = UserRole.ADMIN
    monkeypatch.setattr(security_analytics, "datetime", FrozenClock)
    monkeypatch.setattr(security_indicators, "datetime", FrozenClock)
    monkeypatch.setitem(app.dependency_overrides, get_db, lambda: db_session)
    with TestClient(app) as client:
        yield client


@pytest.fixture
def write(db_session):
    repo = AuditLogRepository(db_session)

    def add(action, outcome, code, *, age=1, actor=None, duration=10, critical=False):
        repo.create(
            AuditEvent(
                action=AuditAction(action),
                outcome=AuditOutcome(outcome),
                severity=AuditSeverity.CRITICAL if critical else AuditSeverity.INFO,
                resource_type="http_request",
                actor_id=actor,
                status_code=code,
                timestamp=FrozenClock.now(UTC) - timedelta(minutes=age),
                duration_ms=duration,
            )
        )

    return add


def test_summary_empty(admin):
    response = admin.get(SUMMARY)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert data["monitoring_period_hours"] == 24
    assert data["total_events"] == 0
    assert data["login_failure_percentage"] == 0
    assert data["average_audit_latency_ms"] == 0


@pytest.mark.parametrize("hours", [0, -1, 721, "invalid"])
def test_summary_invalid_window(admin, hours):
    assert admin.get(SUMMARY, params={"hours": hours}).status_code == 422


@pytest.mark.parametrize("hours", [1, 720])
def test_summary_limits(admin, hours):
    result = admin.get(SUMMARY, params={"hours": hours})
    assert result.status_code == 200
    assert result.json()["monitoring_period_hours"] == hours


def test_summary_time_filter(admin, write):
    for age in [61, 60, 1, -1]:
        write("login", "success", 200, age=age)
    result = admin.get(SUMMARY, params={"hours": 1})
    assert result.status_code == 200
    assert result.json()["total_events"] == 2


def test_summary_metrics(admin, write):
    actor = uuid4()
    write("login", "success", 200, actor=actor)
    write("login", "success", 200, actor=actor)
    write("login_failed", "failure", 401)
    write("access_denied", "denied", 429, duration=None)
    write("system_error", "failure", 503, duration=30, critical=True)
    response = admin.get(SUMMARY)
    assert response.status_code == 200
    data = response.json()
    assert data["total_events"] == 5
    assert data["successful_logins"] == 2
    assert data["failed_logins"] == 1
    assert data["login_failure_percentage"] == 33.33
    assert data["unique_recorded_users"] == 1
    assert data["rate_limit_events"] == data["access_denied"] == 1
    assert data["critical_events"] == data["system_errors"] == 1
    assert data["average_audit_latency_ms"] == 15
    assert str(actor) not in response.text


def test_summary_anonymous():
    with TestClient(app) as client:
        assert client.get(SUMMARY).status_code == 401


@pytest.mark.parametrize(
    "role", [UserRole.VIEWER, UserRole.OPERATOR, UserRole.ANALYST, UserRole.MANAGER]
)
def test_summary_non_admin(admin, _business_identity, role):
    _business_identity.role = role
    assert admin.get(SUMMARY).status_code == 403


def test_indicators_mixed_activity(admin, write):
    for _ in range(5):
        write("login", "success", 200)
        write("login_failed", "failure", 401)
        write("access_denied", "denied", 429)
    write("login_failed", "failure", 401, age=16)
    response = admin.get(SIGNALS)
    assert response.status_code == 200
    data = response.json()
    assert data["counts"] == {
        "successful_logins": 5,
        "failed_logins": 5,
        "rate_limit_events": 5,
        "system_errors": 0,
    }
    assert {item["code"] for item in data["signals"]} == {
        "login_failures",
        "rate_limits",
    }


def test_indicators_zero_activity(admin):
    response = admin.get(SIGNALS)
    assert response.status_code == 200
    assert response.json()["signals"] == []
