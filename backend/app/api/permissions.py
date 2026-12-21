"""NEXUS - FastAPI authorization dependencies."""

from fastapi import HTTPException

from app.api.v1.auth import CurrentUser
from app.core.permissions import Permission, permission_service
from app.schemas.auth import UserResponse


def require_permissions(*permissions: Permission):
    """Require every specified permission."""

    if not permissions:
        raise ValueError("At least one permission is required.")

    required = frozenset(permissions)

    def authorize(user: CurrentUser) -> UserResponse:
        if (
            not user.is_active
            or not user.is_verified
            or not permission_service.has_all_permissions(
                user.role,
                required,
            )
        ):
            raise HTTPException(
                status_code=403,
                detail="Insufficient permissions.",
            )

        return user

    return authorize


def require_any_permission(*permissions: Permission):
    """Require at least one specified permission."""

    if not permissions:
        raise ValueError("At least one permission is required.")

    required = frozenset(permissions)

    def authorize(user: CurrentUser) -> UserResponse:
        if (
            not user.is_active
            or not user.is_verified
            or not permission_service.has_any_permission(
                user.role,
                required,
            )
        ):
            raise HTTPException(
                status_code=403,
                detail="Insufficient permissions.",
            )

        return user

    return authorize
