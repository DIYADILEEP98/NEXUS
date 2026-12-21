"""NEXUS - SQL-level enterprise data isolation."""

from sqlalchemy import and_, false, or_, true

from app.core.access_policy import access_policy
from app.core.permissions import Permission, permission_service
from app.models.user import UserRole
from app.schemas.auth import UserResponse


class QueryPolicy:
    """Build authorization filters for database queries."""

    @staticmethod
    def build_filter(
        user: UserResponse,
        permission: Permission,
        *,
        department_column=None,
        owner_column=None,
        assigned_column=None,
    ):
        if not access_policy.valid_account(user):
            return false()

        if not permission_service.has_permission(
            user.role,
            permission,
        ):
            return false()

        if user.role == UserRole.ADMIN:
            return true()

        if department_column is None:
            return false()

        if not user.department or not user.department.strip():
            return false()

        department_filter = department_column == user.department

        if user.role in {
            UserRole.MANAGER,
            UserRole.ANALYST,
        }:
            return department_filter

        if user.role not in {
            UserRole.OPERATOR,
            UserRole.VIEWER,
        }:
            return false()

        if user.role == UserRole.VIEWER and permission not in {
            Permission.AGENT_READ,
            Permission.TASK_READ,
        }:
            return false()

        ownership_conditions = []

        if owner_column is not None:
            ownership_conditions.append(owner_column == user.id)

        if assigned_column is not None:
            ownership_conditions.append(assigned_column == user.id)

        if not ownership_conditions:
            return false()

        return and_(
            department_filter,
            or_(*ownership_conditions),
        )

    @classmethod
    def apply(
        cls,
        statement,
        user: UserResponse,
        permission: Permission,
        *,
        department_column=None,
        owner_column=None,
        assigned_column=None,
    ):
        condition = cls.build_filter(
            user,
            permission,
            department_column=department_column,
            owner_column=owner_column,
            assigned_column=assigned_column,
        )

        return statement.where(condition)


query_policy = QueryPolicy()
