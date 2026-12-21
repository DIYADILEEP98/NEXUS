"""NEXUS - Administrator audit API integration tests."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.database.dependencies import get_db
from app.main import app
from app.models.user import UserRole
from app.repositories.audit_log import AuditLogRepository
from app.schemas.audit_event import AuditAction, AuditEvent, AuditOutcome

URL = "/api/v1/audit-logs"


@pytest.fixture
def client(_business_identity, db_session, monkeypatch):
    _business_identity.role = UserRole.ADMIN

    monkeypatch.setitem(
        app.dependency_overrides,
        get_db,
        lambda: db_session,
    )

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def event(db_session):
    data = AuditEvent(
        action=AuditAction.LOGIN,
        outcome=AuditOutcome.SUCCESS,
        actor_id=uuid4(),
        resource_type="authentication",
        status_code=200,
        duration_ms=15,
    )

    return AuditLogRepository(db_session).create(data)


def test_admin_list(client, event):
    response = client.get(
        URL,
        params={"request_id": str(event.request_id)},
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["event_id"] == str(event.event_id)


def test_admin_get_event(client, event):
    response = client.get(f"{URL}/{event.event_id}")

    assert response.status_code == 200
    assert response.json()["action"] == "login"


def test_admin_count(client, event):
    response = client.get(f"{URL}/count")

    assert response.status_code == 200
    assert response.json()["total_events"] >= 1


def test_missing_event(client):
    response = client.get(f"{URL}/{uuid4()}")

    assert response.status_code == 404


def test_cache_control(client):
    response = client.get(URL)

    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize(
    "role",
    [
        UserRole.MANAGER,
        UserRole.ANALYST,
        UserRole.OPERATOR,
        UserRole.VIEWER,
    ],
)
def test_non_admin_denied(client, _business_identity, role):
    _business_identity.role = role

    response = client.get(URL)

    assert response.status_code == 403


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
        {"action": "unknown_action"},
        {"outcome": "unknown_outcome"},
        {"actor_id": "invalid"},
    ],
)
def test_invalid_filters(client, params):
    response = client.get(URL, params=params)

    assert response.status_code == 422


def test_actor_filter(client, event):
    response = client.get(
        URL,
        params={"actor_id": str(event.actor_id)},
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_empty_filter(client):
    response = client.get(
        URL,
        params={"request_id": str(uuid4())},
    )

    assert response.status_code == 200
    assert response.json() == []


def test_unauthenticated_access():
    with TestClient(app) as anonymous:
        response = anonymous.get(URL)

    assert response.status_code == 401


@pytest.mark.parametrize(
    "method",
    ["post", "put", "patch", "delete"],
)
def test_unsupported_methods(client, method):
    response = client.request(method, URL)

    assert response.status_code == 405
