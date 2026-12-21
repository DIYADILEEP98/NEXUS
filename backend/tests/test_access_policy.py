"""NEXUS - Resource isolation security tests."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.core.access_policy import AccessDeniedError, access_policy
from app.core.permissions import Permission
from app.models.user import UserRole
from app.schemas.auth import UserResponse


def make_user(role, department="Finance"):
    now = datetime.now(UTC)

    return UserResponse(
        id=uuid4(),
        email="security@example.com",
        full_name="Security Test User",
        role=role,
        department=department,
        is_active=True,
        is_verified=True,
        created_at=now,
        updated_at=now,
    )


@pytest.mark.parametrize("role", list(UserRole))
def test_inactive_user_denied(role):
    user = make_user(role)
    user.is_active = False

    assert not access_policy.can_access(
        user,
        Permission.TASK_READ,
        department="Finance",
        owner_id=user.id,
    )


@pytest.mark.parametrize("role", list(UserRole))
def test_unverified_user_denied(role):
    user = make_user(role)
    user.is_verified = False

    assert not access_policy.can_access(
        user,
        Permission.TASK_READ,
        department="Finance",
        owner_id=user.id,
    )


@pytest.mark.parametrize("permission", list(Permission))
def test_administrator_access(permission):
    user = make_user(UserRole.ADMIN)

    assert access_policy.can_access(
        user,
        permission,
        department="Sales",
    )


@pytest.mark.parametrize(
    "role",
    [
        UserRole.MANAGER,
        UserRole.ANALYST,
        UserRole.OPERATOR,
        UserRole.VIEWER,
    ],
)
@pytest.mark.parametrize(
    "department",
    ["Sales", "HR", "IT", None, "", "   "],
)
def test_cross_department_denied(role, department):
    user = make_user(role)

    assert not access_policy.can_access(
        user,
        Permission.TASK_READ,
        department=department,
        owner_id=user.id,
    )


@pytest.mark.parametrize(
    "role",
    [UserRole.MANAGER, UserRole.ANALYST],
)
def test_department_access(role):
    user = make_user(role)

    assert access_policy.can_access(
        user,
        Permission.TASK_READ,
        department="Finance",
    )


@pytest.mark.parametrize(
    "role",
    [UserRole.OPERATOR, UserRole.VIEWER],
)
def test_owner_access(role):
    user = make_user(role)

    assert access_policy.can_access(
        user,
        Permission.TASK_READ,
        department="Finance",
        owner_id=user.id,
    )


@pytest.mark.parametrize(
    "role",
    [UserRole.OPERATOR, UserRole.VIEWER],
)
def test_assigned_resource_access(role):
    user = make_user(role)

    assert access_policy.can_access(
        user,
        Permission.TASK_READ,
        department="Finance",
        assigned_user_id=user.id,
    )


@pytest.mark.parametrize(
    "role",
    [UserRole.OPERATOR, UserRole.VIEWER],
)
def test_other_user_resource_denied(role):
    user = make_user(role)

    assert not access_policy.can_access(
        user,
        Permission.TASK_READ,
        department="Finance",
        owner_id=uuid4(),
        assigned_user_id=uuid4(),
    )


@pytest.mark.parametrize(
    "role",
    [UserRole.OPERATOR, UserRole.VIEWER],
)
def test_missing_ownership_denied(role):
    user = make_user(role)

    assert not access_policy.can_access(
        user,
        Permission.TASK_READ,
        department="Finance",
    )


def test_viewer_execution_denied():
    user = make_user(UserRole.VIEWER)

    assert not access_policy.can_access(
        user,
        Permission.TASK_EXECUTE,
        department="Finance",
        owner_id=user.id,
    )


def test_operator_approval_denied():
    user = make_user(UserRole.OPERATOR)

    assert not access_policy.can_access(
        user,
        Permission.TASK_APPROVE,
        department="Finance",
        owner_id=user.id,
    )


def test_manager_cannot_manage_users():
    user = make_user(UserRole.MANAGER)

    assert not access_policy.can_access(
        user,
        Permission.USER_MANAGE,
        department="Finance",
    )


def test_analyst_finance_access():
    user = make_user(UserRole.ANALYST)

    assert access_policy.can_access(
        user,
        Permission.FINANCE_ANALYZE,
        department="Finance",
    )


def test_enforce_denied():
    user = make_user(UserRole.VIEWER)

    with pytest.raises(AccessDeniedError):
        access_policy.enforce(
            user,
            Permission.USER_MANAGE,
            department="Finance",
        )


def test_enforce_allowed():
    user = make_user(UserRole.ADMIN)

    access_policy.enforce(
        user,
        Permission.SYSTEM_MANAGE,
    )


def test_missing_user_department():
    user = make_user(UserRole.MANAGER, None)

    assert not access_policy.can_access(
        user,
        Permission.TASK_READ,
        department="Finance",
    )


def test_invalid_permission():
    user = make_user(UserRole.ADMIN)

    assert not access_policy.can_access(
        user,
        "unknown:permission",
        department="Finance",
    )
