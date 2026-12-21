"""
NEXUS - Database Model Registry

Registers application ORM models and enumerations.
"""

from app.models.agent import Agent
from app.models.enums import (
    AgentStatus,
    AgentType,
    TaskPriority,
    TaskStatus,
)
from app.models.invoice import Invoice
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument
from app.models.task import Task

__all__ = [
    "KnowledgeChunk",
    "KnowledgeDocument",
    "Invoice",
    "Agent",
    "AgentStatus",
    "AgentType",
    "Task",
    "TaskPriority",
    "TaskStatus",
    "User",
    "UserRole",
    "AuthSession",
]

from app.models.audit_log import AuditLog as AuditLog
from app.models.auth_session import AuthSession as AuthSession
from app.models.user import User as User
from app.models.user import UserRole as UserRole
