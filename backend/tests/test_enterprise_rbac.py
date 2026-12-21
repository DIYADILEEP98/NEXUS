"""NEXUS - Enterprise API authorization integration tests."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.v1.auth import get_current_user
from app.main import app
from app.models.user import UserRole
from app.schemas.auth import UserResponse

ALL_ROLES = frozenset(UserRole)

OPERATORS = frozenset(
    {
        UserRole.ADMIN,
        UserRole.MANAGER,
        UserRole.ANALYST,
        UserRole.OPERATOR,
    }
)

ANALYSTS = frozenset(
    {
        UserRole.ADMIN,
        UserRole.MANAGER,
        UserRole.ANALYST,
    }
)

MANAGERS = frozenset(
    {
        UserRole.ADMIN,
        UserRole.MANAGER,
    }
)


def make_user(role, active=True, verified=True):
    now = datetime.now(UTC)

    return UserResponse(
        id=uuid4(),
        email=f"{role.value}@example.com",
        full_name=f"Test {role.value}",
        role=role,
        department="Testing",
        is_active=active,
        is_verified=verified,
        created_at=now,
        updated_at=now,
    )


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def authenticate(monkeypatch):
    def install(role, active=True, verified=True):
        user = make_user(role, active, verified)

        def current_user():
            return user

        monkeypatch.setitem(
            app.dependency_overrides,
            get_current_user,
            current_user,
        )

        return user

    return install


READ_ENDPOINTS = [
    ("/api/v1/agents", ALL_ROLES),
    ("/api/v1/tasks", ALL_ROLES),
    ("/api/v1/files/formats", OPERATORS),
    ("/api/v1/documents/formats", OPERATORS),
    ("/api/v1/ocr/formats", OPERATORS),
    ("/api/v1/knowledge/formats", OPERATORS),
    ("/api/v1/knowledge/documents", OPERATORS),
    ("/api/v1/invoices", OPERATORS),
    ("/api/v1/reports/formats", ANALYSTS),
    ("/api/v1/tools", ANALYSTS),
]


@pytest.mark.parametrize("role", list(UserRole))
@pytest.mark.parametrize(("endpoint", "allowed"), READ_ENDPOINTS)
def test_read_access(
    client,
    authenticate,
    role,
    endpoint,
    allowed,
):
    authenticate(role)

    response = client.get(endpoint)

    expected = 200 if role in allowed else 403

    assert response.status_code == expected, (
        f"{role.value} {endpoint}: expected {expected}, received {response.status_code}"
    )


@pytest.mark.parametrize(
    ("endpoint", "allowed"),
    [
        ("/api/v1/agents", MANAGERS),
        ("/api/v1/tasks", OPERATORS),
        ("/api/v1/knowledge/upload", MANAGERS),
        ("/api/v1/knowledge/batch-upload", MANAGERS),
        ("/api/v1/knowledge/search", OPERATORS),
        ("/api/v1/rag/ask", OPERATORS),
        ("/api/v1/files/analyze", OPERATORS),
        ("/api/v1/documents/extract", OPERATORS),
        ("/api/v1/ocr/extract", OPERATORS),
        ("/api/v1/invoices/upload", OPERATORS),
        ("/api/v1/invoices/batch-upload", OPERATORS),
        ("/api/v1/llm/generate", ANALYSTS),
        ("/api/v1/tools/execute", ANALYSTS),
    ],
)
@pytest.mark.parametrize("role", list(UserRole))
def test_write_authorization(
    client,
    authenticate,
    role,
    endpoint,
    allowed,
):
    authenticate(role)

    # Missing request body prevents business operations.
    response = client.post(endpoint)

    expected = 422 if role in allowed else 403

    assert response.status_code == expected, (
        f"{role.value} {endpoint}: expected {expected}, received {response.status_code}"
    )


@pytest.mark.parametrize(
    "endpoint",
    [
        "/api/v1/agents",
        "/api/v1/tasks",
        "/api/v1/invoices",
        "/api/v1/knowledge/documents",
        "/api/v1/knowledge/stats",
        "/api/v1/intelligence/financial",
        "/api/v1/intelligence/kpis",
        "/api/v1/reports/formats",
        "/api/v1/llm/models",
        "/api/v1/tools",
        "/api/v1/files/formats",
        "/api/v1/documents/formats",
        "/api/v1/ocr/formats",
    ],
)
def test_anonymous_requests_blocked(client, endpoint):
    response = client.get(endpoint)

    assert response.status_code == 401


@pytest.mark.parametrize(
    "endpoint",
    [
        "/api/v1/agents",
        "/api/v1/tasks",
        "/api/v1/invoices",
        "/api/v1/tools",
        "/api/v1/knowledge/documents",
    ],
)
def test_invalid_token_rejected(client, endpoint):
    response = client.get(
        endpoint,
        headers={
            "Authorization": "Bearer invalid-token",
        },
    )

    assert response.status_code == 401


@pytest.mark.parametrize("role", list(UserRole))
def test_inactive_account_blocked(
    client,
    authenticate,
    role,
):
    authenticate(role, active=False)

    response = client.get("/api/v1/agents")

    assert response.status_code == 403


@pytest.mark.parametrize("role", list(UserRole))
def test_unverified_account_blocked(
    client,
    authenticate,
    role,
):
    authenticate(role, verified=False)

    response = client.get("/api/v1/agents")

    assert response.status_code == 403


@pytest.mark.parametrize(
    "endpoint",
    [
        "/api/v1/intelligence/financial",
        "/api/v1/intelligence/alerts",
        "/api/v1/intelligence/kpis",
        "/api/v1/intelligence/recommendations",
        "/api/v1/reports/financial/excel",
    ],
)
@pytest.mark.parametrize(
    "role",
    [UserRole.VIEWER, UserRole.OPERATOR],
)
def test_financial_access_denied(
    client,
    authenticate,
    endpoint,
    role,
):
    authenticate(role)

    response = client.get(endpoint)

    assert response.status_code == 403


@pytest.mark.parametrize(
    "role",
    [
        UserRole.VIEWER,
        UserRole.OPERATOR,
        UserRole.ANALYST,
    ],
)
@pytest.mark.parametrize(
    "action",
    ["approve", "reject"],
)
def test_invoice_approval_denied(
    client,
    authenticate,
    role,
    action,
):
    authenticate(role)

    response = client.post(f"/api/v1/invoices/{uuid4()}/{action}")

    assert response.status_code == 403


@pytest.mark.parametrize(
    "role",
    [
        UserRole.VIEWER,
        UserRole.OPERATOR,
        UserRole.ANALYST,
    ],
)
@pytest.mark.parametrize(
    "action",
    ["approve", "reject", "cancel", "complete"],
)
def test_task_approval_denied(
    client,
    authenticate,
    role,
    action,
):
    authenticate(role)

    response = client.post(f"/api/v1/tasks/{uuid4()}/{action}")

    assert response.status_code == 403


@pytest.mark.parametrize(
    "endpoint",
    ["/", "/health", "/ready"],
)
def test_public_endpoints(client, endpoint):
    response = client.get(endpoint)

    assert response.status_code == 200


def test_viewer_cannot_fake_admin_header(
    client,
    authenticate,
):
    authenticate(UserRole.VIEWER)

    response = client.get(
        "/api/v1/reports/formats",
        headers={
            "X-Role": "admin",
            "X-Admin": "true",
        },
    )

    assert response.status_code == 403


def test_viewer_cannot_fake_admin_query(
    client,
    authenticate,
):
    authenticate(UserRole.VIEWER)

    response = client.get("/api/v1/reports/formats?role=admin")

    assert response.status_code == 403
