"""Integration checks against the registered NEXUS route and PostgreSQL."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.database.dependencies import get_db
from app.main import app
from app.models.user import UserRole
from app.repositories.audit_log import AuditLogRepository
from app.schemas.audit_event import AuditAction, AuditEvent, AuditOutcome

URL = "/api/v1/security/indicators"


@pytest.fixture
def client(_business_identity, db_session, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, get_db, lambda: db_session)
    with TestClient(app) as test_client:
        yield test_client


def test_indicators_anonymous():
    with TestClient(app) as anonymous:
        assert anonymous.get(URL).status_code == 401


@pytest.mark.parametrize(
    "role", [UserRole.MANAGER, UserRole.ANALYST, UserRole.OPERATOR, UserRole.VIEWER]
)
def test_indicators_forbidden(client, _business_identity, role):
    _business_identity.role = role
    assert client.get(URL).status_code == 403


def test_indicators_time_window(client, _business_identity, db_session, monkeypatch):
    from app.api.v1 import security_indicators as routes

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2038, 1, 1, 12, tzinfo=tz)

    monkeypatch.setattr(routes, "datetime", Clock)
    _business_identity.role = UserRole.ADMIN
    repo = AuditLogRepository(db_session)
    end = Clock.now(UTC)
    for minutes in [16, 15, 10, 2, 0, -1]:
        repo.create(
            AuditEvent(
                action=AuditAction.SYSTEM_ERROR,
                outcome=AuditOutcome.FAILURE,
                resource_type="http_request",
                timestamp=end - timedelta(minutes=minutes),
                status_code=503,
            )
        )
    response = client.get(URL)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert data["counts"]["system_errors"] == 3
    assert [s["code"] for s in data["signals"]] == ["server_errors"]
