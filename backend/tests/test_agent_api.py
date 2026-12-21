"""
NEXUS - Agent REST API Integration Tests.

Verifies HTTP responses, database persistence,
validation, lifecycle operations and error handling.
"""

from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.database.dependencies import get_db
from app.main import app
from app.models.agent import Agent
from app.repositories import AgentRepository

BASE_URL = "/api/v1/agents"


# ==========================================
# Shared Fixtures
# ==========================================


@pytest.fixture
def client(_business_identity, db_session):
    """Use an isolated database session for API tests."""

    def override_get_db():
        yield db_session

    with (
        patch.dict(
            app.dependency_overrides,
            {get_db: override_get_db},
        ),
        TestClient(app) as test_client,
    ):
        yield test_client


@pytest.fixture
def payload():
    """Generate a unique agent configuration."""

    return {
        "name": f"API Research Agent {uuid4().hex}",
        "agent_type": "research",
        "department": "Sales",
        "description": "Automated API integration test",
        "temperature": 0.3,
        "max_steps": 15,
        "requires_approval": True,
    }


@pytest.fixture
def created_agent(client, payload):
    """Create an isolated agent for lifecycle tests."""

    response = client.post(
        BASE_URL,
        json=payload,
    )

    assert response.status_code == 201

    return response.json()


# ==========================================
# Agent Creation and Persistence
# ==========================================


def test_create_agent_api(client, payload, db_session):
    response = client.post(
        BASE_URL,
        json=payload,
    )

    assert response.status_code == 201

    data = response.json()

    assert data["name"] == payload["name"]
    assert data["agent_type"] == "research"
    assert data["status"] == "inactive"
    assert data["is_archived"] is False
    assert data["requires_approval"] is True

    agent_id = UUID(data["id"])

    db_session.expunge_all()

    saved = db_session.get(Agent, agent_id)

    assert saved is not None
    assert saved.name == payload["name"]
    assert saved.max_steps == 15


# ==========================================
# Invalid Creation Requests
# ==========================================


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", ""),
        ("name", "   "),
        ("agent_type", "unknown"),
        ("temperature", 5.0),
        ("max_steps", 0),
        ("is_admin", True),
    ],
)
def test_invalid_agent_creation_api(
    client,
    payload,
    field,
    value,
):
    payload[field] = value

    response = client.post(
        BASE_URL,
        json=payload,
    )

    assert response.status_code == 422

    errors = response.json()["detail"]

    assert any(field in error["loc"] for error in errors)


# ==========================================
# Pagination Validation
# ==========================================


@pytest.mark.parametrize(
    "params",
    [
        {"page": 0},
        {"page_size": 0},
        {"page_size": 101},
    ],
)
def test_invalid_api_pagination(client, params):
    response = client.get(
        BASE_URL,
        params=params,
    )

    assert response.status_code == 422


# ==========================================
# Search and Filtering
# ==========================================


def test_agent_api_search(client, created_agent):
    response = client.get(
        BASE_URL,
        params={
            "search": created_agent["name"],
            "agent_type": "research",
            "department": "Sales",
            "status": "inactive",
            "page": 1,
            "page_size": 10,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 1
    assert data["page"] == 1
    assert data["page_size"] == 10
    assert data["total_pages"] == 1
    assert data["items"][0]["id"] == created_agent["id"]
    assert "system_prompt" not in data["items"][0]


# ==========================================
# Agent Updates
# ==========================================


def test_update_agent_api(client, created_agent):
    agent_id = created_agent["id"]

    response = client.patch(
        f"{BASE_URL}/{agent_id}",
        json={
            "temperature": 0.7,
            "max_steps": 30,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["temperature"] == pytest.approx(0.7)
    assert data["max_steps"] == 30
    assert data["name"] == created_agent["name"]

    retrieved = client.get(f"{BASE_URL}/{agent_id}")

    assert retrieved.status_code == 200
    assert retrieved.json()["max_steps"] == 30


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"temperature": -1},
        {"name": None},
    ],
)
def test_invalid_agent_update_api(
    client,
    created_agent,
    changes,
):
    agent_id = created_agent["id"]

    response = client.patch(
        f"{BASE_URL}/{agent_id}",
        json=changes,
    )

    assert response.status_code == 422


# ==========================================
# Agent Lifecycle
# ==========================================


def test_agent_lifecycle_api(client, created_agent):
    agent_id = created_agent["id"]

    url = f"{BASE_URL}/{agent_id}"

    activated = client.post(f"{url}/activate")

    assert activated.status_code == 200
    assert activated.json()["status"] == "active"

    deactivated = client.post(f"{url}/deactivate")

    assert deactivated.status_code == 200
    assert deactivated.json()["status"] == "inactive"

    disabled = client.post(f"{url}/disable")

    assert disabled.status_code == 200
    assert disabled.json()["status"] == "disabled"

    blocked = client.post(f"{url}/activate")

    assert blocked.status_code == 409

    assert blocked.json()["error"]["code"] == "INVALID_AGENT_STATE"


# ==========================================
# Archive and Restore
# ==========================================


def test_agent_archive_restore_api(
    client,
    created_agent,
):
    agent_id = created_agent["id"]

    url = f"{BASE_URL}/{agent_id}"

    archived = client.post(f"{url}/archive")

    assert archived.status_code == 200
    assert archived.json()["is_archived"] is True

    blocked = client.get(url)

    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "AGENT_ARCHIVED"

    included = client.get(
        url,
        params={"include_archived": True},
    )

    assert included.status_code == 200
    assert included.json()["is_archived"] is True

    restored = client.post(f"{url}/restore")

    assert restored.status_code == 200
    assert restored.json()["is_archived"] is False
    assert restored.json()["status"] == "inactive"


# ==========================================
# Missing Agent
# ==========================================


def test_agent_api_not_found(client):
    response = client.get(f"{BASE_URL}/{uuid4()}")

    assert response.status_code == 404

    assert response.json()["error"]["code"] == "AGENT_NOT_FOUND"


# ==========================================
# Invalid UUID
# ==========================================


def test_agent_api_invalid_uuid(client):
    response = client.get(f"{BASE_URL}/invalid-uuid")

    assert response.status_code == 422


# ==========================================
# Database Failure Simulation
# ==========================================


def test_agent_api_database_failure(client):
    with patch.object(
        AgentRepository,
        "list_agents",
        side_effect=SQLAlchemyError("Simulated internal database failure"),
    ):
        response = client.get(BASE_URL)

    assert response.status_code == 503

    data = response.json()

    assert data["error"]["code"] == "DATABASE_UNAVAILABLE"

    assert "Simulated internal database failure" not in response.text


@pytest.fixture
def _business_identity(db_session, monkeypatch):
    """Create a temporary database-backed test identity."""

    from datetime import UTC, datetime
    from uuid import uuid4

    from app.api.v1.auth import get_current_user
    from app.core.passwords import password_service
    from app.models.user import UserRole
    from app.repositories.user import UserRepository
    from app.schemas.auth import UserResponse

    account = UserRepository(db_session).create(
        email=f"agent-security-{uuid4().hex}@example.com",
        full_name="Agent Test Manager",
        password_hash=password_service.hash_password(
            password_service.generate_password()
        ),
    )

    now = datetime.now(UTC)

    identity = UserResponse(
        id=account.id,
        email=account.email,
        full_name=account.full_name,
        role=UserRole.MANAGER,
        department="Sales",
        is_active=True,
        is_verified=True,
        created_at=now,
        updated_at=now,
    )

    monkeypatch.setitem(
        app.dependency_overrides,
        get_current_user,
        lambda: identity,
    )

    return identity
