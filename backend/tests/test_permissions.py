"""NEXUS - Role-based authorization security tests."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.api.permissions import (
    require_any_permission,
    require_permissions,
)
from app.api.v1.auth import get_current_user
from app.core.permissions import (
    ROLE_PERMISSIONS,
    Permission,
    permission_service,
)
from app.models.user import UserRole
from app.schemas.auth import UserResponse

EXPECTED = {
    UserRole.VIEWER: {
        "agent:read",
        "task:read",
    },
    UserRole.OPERATOR: {
        "agent:read",
        "task:read",
        "task:create",
        "task:update",
        "task:execute",
        "invoice:read",
        "invoice:upload",
        "knowledge:read",
        "knowledge:query",
        "file:analyze",
    },
}

EXPECTED[UserRole.ANALYST] = EXPECTED[UserRole.OPERATOR] | {
    "finance:read",
    "finance:analyze",
    "llm:execute",
}

EXPECTED[UserRole.MANAGER] = EXPECTED[UserRole.ANALYST] | {
    "agent:create",
    "agent:update",
    "agent:archive",
    "task:approve",
    "task:cancel",
    "invoice:approve",
    "knowledge:upload",
}

EXPECTED[UserRole.ADMIN] = EXPECTED[UserRole.MANAGER] | {
    "user:read",
    "user:manage",
    "audit:read",
    "session:manage",
    "system:manage",
}


def make_user(role, active=True, verified=True):
    now = datetime.now(UTC)

    return UserResponse(
        id=uuid4(),
        email="security@example.com",
        full_name="Security Test User",
        role=role,
        department="Security",
        is_active=active,
        is_verified=verified,
        created_at=now,
        updated_at=now,
    )


@pytest.fixture
def protected_app():
    app = FastAPI()

    @app.get(
        "/admin",
        dependencies=[Depends(require_permissions(Permission.USER_MANAGE))],
    )
    def admin():
        return {"access": "granted"}

    @app.get(
        "/finance",
        dependencies=[Depends(require_permissions(Permission.FINANCE_ANALYZE))],
    )
    def finance():
        return {"access": "granted"}

    @app.get(
        "/multiple",
        dependencies=[
            Depends(
                require_permissions(
                    Permission.TASK_EXECUTE,
                    Permission.TASK_APPROVE,
                )
            )
        ],
    )
    def multiple():
        return {"access": "granted"}

    @app.get(
        "/any",
        dependencies=[
            Depends(
                require_any_permission(
                    Permission.FILE_ANALYZE,
                    Permission.USER_MANAGE,
                )
            )
        ],
    )
    def any_access():
        return {"access": "granted"}

    return app


@pytest.fixture
def client(protected_app):
    with TestClient(protected_app) as test_client:
        yield test_client

    protected_app.dependency_overrides.clear()


@pytest.mark.parametrize("role", list(UserRole))
@pytest.mark.parametrize("permission", list(Permission))
def test_complete_permission_matrix(role, permission):
    expected = permission.value in EXPECTED[role]

    actual = permission_service.has_permission(
        role,
        permission,
    )

    assert actual is expected


@pytest.mark.parametrize(
    ("role", "count"),
    [
        (UserRole.ADMIN, 25),
        (UserRole.MANAGER, 20),
        (UserRole.ANALYST, 13),
        (UserRole.OPERATOR, 10),
        (UserRole.VIEWER, 2),
    ],
)
def test_permission_counts(role, count):
    assert len(permission_service.get_permissions(role)) == count


def test_total_permissions():
    assert len(Permission) == 25


def test_total_roles():
    assert len(UserRole) == 5


def test_permission_mapping_immutable():
    with pytest.raises(TypeError):
        ROLE_PERMISSIONS[UserRole.VIEWER] = frozenset(Permission)


def test_permission_collection_immutable():
    permissions = permission_service.get_permissions(UserRole.VIEWER)

    assert isinstance(permissions, frozenset)


@pytest.mark.parametrize(
    "role",
    ["admin", "superuser", "root", None, 123],
)
def test_invalid_role_denied(role):
    assert not permission_service.has_permission(
        role,
        Permission.USER_MANAGE,
    )


@pytest.mark.parametrize(
    "permission",
    ["system:manage", "invalid", None, 123],
)
def test_invalid_permission_denied(permission):
    assert not permission_service.has_permission(
        UserRole.ADMIN,
        permission,
    )


def test_empty_all_permissions_denied():
    assert not permission_service.has_all_permissions(
        UserRole.ADMIN,
        frozenset(),
    )


def test_empty_any_permissions_denied():
    assert not permission_service.has_any_permission(
        UserRole.ADMIN,
        frozenset(),
    )


def test_empty_dependency_rejected():
    with pytest.raises(ValueError):
        require_permissions()


def test_empty_any_dependency_rejected():
    with pytest.raises(ValueError):
        require_any_permission()


@pytest.mark.parametrize(
    "endpoint",
    ["/admin", "/finance", "/multiple", "/any"],
)
def test_anonymous_access_denied(client, endpoint):
    response = client.get(endpoint)

    assert response.status_code == 401


@pytest.mark.parametrize("role", list(UserRole))
def test_admin_endpoint(client, protected_app, role):
    user = make_user(role)

    protected_app.dependency_overrides[get_current_user] = lambda: user

    response = client.get("/admin")

    expected = 200 if role == UserRole.ADMIN else 403

    assert response.status_code == expected


@pytest.mark.parametrize("role", list(UserRole))
def test_finance_endpoint(client, protected_app, role):
    user = make_user(role)

    protected_app.dependency_overrides[get_current_user] = lambda: user

    response = client.get("/finance")

    allowed = {
        UserRole.ADMIN,
        UserRole.MANAGER,
        UserRole.ANALYST,
    }

    assert response.status_code == (200 if role in allowed else 403)


@pytest.mark.parametrize("role", list(UserRole))
def test_multiple_permissions(client, protected_app, role):
    user = make_user(role)

    protected_app.dependency_overrides[get_current_user] = lambda: user

    response = client.get("/multiple")

    allowed = {UserRole.ADMIN, UserRole.MANAGER}

    assert response.status_code == (200 if role in allowed else 403)


@pytest.mark.parametrize("role", list(UserRole))
def test_any_permission(client, protected_app, role):
    user = make_user(role)

    protected_app.dependency_overrides[get_current_user] = lambda: user

    response = client.get("/any")

    expected = 403 if role == UserRole.VIEWER else 200

    assert response.status_code == expected


@pytest.mark.parametrize(
    "endpoint",
    ["/admin", "/finance", "/multiple", "/any"],
)
def test_inactive_admin_denied(client, protected_app, endpoint):
    user = make_user(UserRole.ADMIN, active=False)

    protected_app.dependency_overrides[get_current_user] = lambda: user

    response = client.get(endpoint)

    assert response.status_code == 403


@pytest.mark.parametrize(
    "endpoint",
    ["/admin", "/finance", "/multiple", "/any"],
)
def test_unverified_admin_denied(client, protected_app, endpoint):
    user = make_user(UserRole.ADMIN, verified=False)

    protected_app.dependency_overrides[get_current_user] = lambda: user

    response = client.get(endpoint)

    assert response.status_code == 403


def test_role_header_cannot_escalate(client, protected_app):
    user = make_user(UserRole.VIEWER)

    protected_app.dependency_overrides[get_current_user] = lambda: user

    response = client.get(
        "/admin",
        headers={"X-Role": "admin"},
    )

    assert response.status_code == 403


def test_query_parameter_cannot_escalate(client, protected_app):
    user = make_user(UserRole.VIEWER)

    protected_app.dependency_overrides[get_current_user] = lambda: user

    response = client.get("/admin?role=admin")

    assert response.status_code == 403


def test_forbidden_response(client, protected_app):
    user = make_user(UserRole.VIEWER)

    protected_app.dependency_overrides[get_current_user] = lambda: user

    response = client.get("/admin")

    assert response.status_code == 403
    assert response.json()["detail"] == "Insufficient permissions."
