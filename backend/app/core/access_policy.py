"""NEXUS - Enterprise resource access policies."""

from uuid import UUID

from app.core.permissions import Permission, permission_service
from app.models.user import UserRole
from app.schemas.auth import UserResponse


class AccessDeniedError(Exception):
    """Resource access denied."""


class AccessPolicy:
    """Evaluate department and resource-level access."""

    @staticmethod
    def valid_account(user: UserResponse) -> bool:
        return user.is_active and user.is_verified

    @staticmethod
    def same_department(
        user_department: str | None,
        resource_department: str | None,
    ) -> bool:
        if not user_department or not resource_department:
            return False

        if not user_department.strip() or not resource_department.strip():
            return False

        return user_department == resource_department

    @classmethod
    def can_access(
        cls,
        user: UserResponse,
        permission: Permission,
        *,
        department: str | None = None,
        owner_id: UUID | None = None,
        assigned_user_id: UUID | None = None,
    ) -> bool:
        if not cls.valid_account(user):
            return False

        if not permission_service.has_permission(
            user.role,
            permission,
        ):
            return False

        if user.role == UserRole.ADMIN:
            return True

        if not cls.same_department(
            user.department,
            department,
        ):
            return False

        if user.role in {
            UserRole.MANAGER,
            UserRole.ANALYST,
        }:
            return True

        if user.role == UserRole.OPERATOR:
            return owner_id == user.id or assigned_user_id == user.id

        if user.role == UserRole.VIEWER:
            return permission in {
                Permission.AGENT_READ,
                Permission.TASK_READ,
            } and (owner_id == user.id or assigned_user_id == user.id)

        return False

    @classmethod
    def enforce(
        cls,
        user: UserResponse,
        permission: Permission,
        *,
        department: str | None = None,
        owner_id: UUID | None = None,
        assigned_user_id: UUID | None = None,
    ) -> None:
        if not cls.can_access(
            user,
            permission,
            department=department,
            owner_id=owner_id,
            assigned_user_id=assigned_user_id,
        ):
            raise AccessDeniedError("Resource access denied.")


access_policy = AccessPolicy()
