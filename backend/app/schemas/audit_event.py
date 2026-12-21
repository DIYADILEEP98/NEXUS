"""NEXUS - Enterprise audit event schemas."""

from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


class AuditAction(StrEnum):
    LOGIN = "login"
    LOGOUT = "logout"
    LOGIN_FAILED = "login_failed"
    ACCESS_DENIED = "access_denied"

    AGENT_CREATED = "agent_created"
    AGENT_UPDATED = "agent_updated"
    AGENT_ARCHIVED = "agent_archived"

    TASK_CREATED = "task_created"
    TASK_EXECUTED = "task_executed"
    TASK_APPROVED = "task_approved"
    TASK_CANCELLED = "task_cancelled"

    INVOICE_UPLOADED = "invoice_uploaded"
    INVOICE_APPROVED = "invoice_approved"
    INVOICE_REJECTED = "invoice_rejected"

    DOCUMENT_UPLOADED = "document_uploaded"
    DOCUMENT_ACCESSED = "document_accessed"
    KNOWLEDGE_SEARCH = "knowledge_search"
    RAG_QUERY = "rag_query"

    TOOL_EXECUTED = "tool_executed"
    SYSTEM_ERROR = "system_error"


class AuditOutcome(StrEnum):
    SUCCESS = "success"
    FAILURE = "failure"
    DENIED = "denied"


class AuditSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class AuditEvent(BaseModel):
    """Validated audit event without raw request content."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
        allow_inf_nan=False,
    )

    event_id: UUID = Field(default_factory=uuid4)

    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))

    action: AuditAction
    outcome: AuditOutcome

    severity: AuditSeverity = AuditSeverity.INFO

    actor_id: UUID | None = None
    resource_id: UUID | None = None

    resource_type: str = Field(
        min_length=1,
        max_length=100,
        pattern=r"^[a-z][a-z0-9_]*$",
    )

    request_id: UUID = Field(default_factory=uuid4)

    status_code: int | None = Field(
        default=None,
        ge=100,
        le=599,
    )

    duration_ms: float | None = Field(
        default=None,
        ge=0,
    )
