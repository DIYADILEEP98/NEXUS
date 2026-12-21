"""NEXUS - Enterprise role-based access control."""

from enum import StrEnum
from types import MappingProxyType

from app.models.user import UserRole


class Permission(StrEnum):
    """Available enterprise permissions."""

    AGENT_READ = "agent:read"
    AGENT_CREATE = "agent:create"
    AGENT_UPDATE = "agent:update"
    AGENT_ARCHIVE = "agent:archive"

    TASK_READ = "task:read"
    TASK_CREATE = "task:create"
    TASK_UPDATE = "task:update"
    TASK_EXECUTE = "task:execute"
    TASK_APPROVE = "task:approve"
    TASK_CANCEL = "task:cancel"

    FINANCE_READ = "finance:read"
    FINANCE_ANALYZE = "finance:analyze"

    INVOICE_READ = "invoice:read"
    INVOICE_UPLOAD = "invoice:upload"
    INVOICE_APPROVE = "invoice:approve"

    KNOWLEDGE_READ = "knowledge:read"
    KNOWLEDGE_UPLOAD = "knowledge:upload"
    KNOWLEDGE_QUERY = "knowledge:query"

    FILE_ANALYZE = "file:analyze"

    LLM_EXECUTE = "llm:execute"

    USER_READ = "user:read"
    USER_MANAGE = "user:manage"

    AUDIT_READ = "audit:read"
    SESSION_MANAGE = "session:manage"
    SYSTEM_MANAGE = "system:manage"


VIEWER_PERMISSIONS = frozenset(
    {
        Permission.AGENT_READ,
        Permission.TASK_READ,
    }
)


OPERATOR_PERMISSIONS = VIEWER_PERMISSIONS | frozenset(
    {
        Permission.TASK_CREATE,
        Permission.TASK_UPDATE,
        Permission.TASK_EXECUTE,
        Permission.INVOICE_READ,
        Permission.INVOICE_UPLOAD,
        Permission.KNOWLEDGE_READ,
        Permission.KNOWLEDGE_QUERY,
        Permission.FILE_ANALYZE,
    }
)


ANALYST_PERMISSIONS = OPERATOR_PERMISSIONS | frozenset(
    {
        Permission.FINANCE_READ,
        Permission.FINANCE_ANALYZE,
        Permission.LLM_EXECUTE,
    }
)


MANAGER_PERMISSIONS = ANALYST_PERMISSIONS | frozenset(
    {
        Permission.AGENT_CREATE,
        Permission.AGENT_UPDATE,
        Permission.AGENT_ARCHIVE,
        Permission.TASK_APPROVE,
        Permission.TASK_CANCEL,
        Permission.INVOICE_APPROVE,
        Permission.KNOWLEDGE_UPLOAD,
    }
)


ADMIN_PERMISSIONS = frozenset(Permission)


ROLE_PERMISSIONS = MappingProxyType(
    {
        UserRole.ADMIN: ADMIN_PERMISSIONS,
        UserRole.MANAGER: MANAGER_PERMISSIONS,
        UserRole.ANALYST: ANALYST_PERMISSIONS,
        UserRole.OPERATOR: OPERATOR_PERMISSIONS,
        UserRole.VIEWER: VIEWER_PERMISSIONS,
    }
)


class PermissionService:
    """Centralized permission evaluation."""

    @staticmethod
    def get_permissions(
        role: UserRole,
    ) -> frozenset[Permission]:
        if not isinstance(role, UserRole):
            return frozenset()

        return ROLE_PERMISSIONS.get(role, frozenset())

    @classmethod
    def has_permission(
        cls,
        role: UserRole,
        permission: Permission,
    ) -> bool:
        if not isinstance(permission, Permission):
            return False

        return permission in cls.get_permissions(role)

    @classmethod
    def has_all_permissions(
        cls,
        role: UserRole,
        permissions: frozenset[Permission],
    ) -> bool:
        return bool(permissions) and all(
            cls.has_permission(role, permission) for permission in permissions
        )

    @classmethod
    def has_any_permission(
        cls,
        role: UserRole,
        permissions: frozenset[Permission],
    ) -> bool:
        return any(cls.has_permission(role, permission) for permission in permissions)


permission_service = PermissionService()
