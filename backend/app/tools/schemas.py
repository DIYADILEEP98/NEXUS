"""NEXUS - AI tool schemas."""

from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator


class ToolCategory(StrEnum):
    """Supported enterprise tool categories."""

    GENERAL = "general"
    FINANCE = "finance"
    SALES = "sales"
    DOCUMENT = "document"
    COMMUNICATION = "communication"
    RESEARCH = "research"
    ANALYTICS = "analytics"
    INTEGRATION = "integration"


class ToolRiskLevel(StrEnum):
    """Tool execution risk classification."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ToolExecutionStatus(StrEnum):
    """Tool execution lifecycle."""

    PENDING = "pending"
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    REJECTED = "rejected"
    TIMEOUT = "timeout"


class ToolDefinition(BaseModel):
    """Immutable tool metadata."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
    )

    name: str = Field(
        min_length=1,
        max_length=100,
        pattern=r"^[a-z][a-z0-9_]*$",
    )

    description: str = Field(
        min_length=1,
        max_length=2000,
    )

    category: ToolCategory

    version: str = Field(
        default="1.0.0",
        pattern=r"^\d+\.\d+\.\d+$",
    )

    risk_level: ToolRiskLevel = ToolRiskLevel.LOW

    requires_approval: bool = False

    read_only: bool = True

    enabled: bool = True

    timeout_seconds: int = Field(
        default=30,
        ge=1,
        le=300,
    )


class ToolCall(BaseModel):
    """Validated tool execution request."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=False,
        allow_inf_nan=False,
    )

    call_id: UUID = Field(default_factory=uuid4)

    tool_name: str = Field(
        min_length=1,
        max_length=100,
        pattern=r"^[a-z][a-z0-9_]*$",
    )

    arguments: dict[str, JsonValue] = Field(
        default_factory=dict,
    )

    agent_id: UUID | None = None

    task_id: UUID | None = None

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
    )

    @field_validator("tool_name", mode="before")
    @classmethod
    def normalize_tool_name(cls, value: object) -> object:
        """Trim tool names while preserving argument whitespace."""
        return value.strip() if isinstance(value, str) else value


class ToolResult(BaseModel):
    """Structured tool execution response."""

    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )

    call_id: UUID

    tool_name: str

    status: ToolExecutionStatus

    output: dict[str, JsonValue] | None = None

    error_message: str | None = None

    latency_ms: float = Field(
        default=0.0,
        ge=0,
    )

    completed_at: datetime | None = None
