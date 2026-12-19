"""
NEXUS - Agent API Schemas.

Defines request validation and response serialization
for AI agent management.
"""

from datetime import datetime
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import AgentStatus, AgentType

# ==========================================
# Base Agent Schema
# ==========================================


class AgentBase(BaseModel):
    """Shared agent configuration fields."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
    )

    name: str = Field(
        min_length=1,
        max_length=150,
        description="Display name of the AI agent",
    )

    description: str | None = Field(
        default=None,
        max_length=5000,
    )

    agent_type: AgentType

    department: str | None = Field(
        default=None,
        max_length=100,
    )

    model_provider: str | None = Field(
        default=None,
        max_length=100,
    )

    model_name: str | None = Field(
        default=None,
        max_length=150,
    )

    system_prompt: str | None = Field(
        default=None,
        max_length=20000,
    )

    temperature: float = Field(
        default=0.3,
        ge=0.0,
        le=2.0,
    )

    max_steps: int = Field(
        default=10,
        ge=1,
        le=100,
    )

    requires_approval: bool = True


# ==========================================
# Agent Creation Schema
# ==========================================


class AgentCreate(AgentBase):
    """Validate requests to create AI agents."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "name": "Market Research Agent",
                    "description": (
                        "Research companies and identify business opportunities."
                    ),
                    "agent_type": "research",
                    "department": "Sales",
                    "model_provider": "openai",
                    "model_name": None,
                    "system_prompt": (
                        "Research companies using approved "
                        "sources and provide structured findings."
                    ),
                    "temperature": 0.3,
                    "max_steps": 10,
                    "requires_approval": True,
                }
            ]
        }
    )


# ==========================================
# Agent Update Schema
# ==========================================


class AgentUpdate(BaseModel):
    """Validate partial updates to existing agents."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
    )

    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=150,
    )

    description: str | None = Field(
        default=None,
        max_length=5000,
    )

    agent_type: AgentType | None = None

    status: AgentStatus | None = None

    department: str | None = Field(
        default=None,
        max_length=100,
    )

    model_provider: str | None = Field(
        default=None,
        max_length=100,
    )

    model_name: str | None = Field(
        default=None,
        max_length=150,
    )

    system_prompt: str | None = Field(
        default=None,
        max_length=20000,
    )

    temperature: float | None = Field(
        default=None,
        ge=0.0,
        le=2.0,
    )

    max_steps: int | None = Field(
        default=None,
        ge=1,
        le=100,
    )

    requires_approval: bool | None = None

    @model_validator(mode="after")
    def validate_update(self) -> Self:
        """Prevent empty updates and invalid null values."""

        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")

        non_nullable_fields = {
            "name",
            "agent_type",
            "status",
            "temperature",
            "max_steps",
            "requires_approval",
        }

        for field in self.model_fields_set:
            if field in non_nullable_fields and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")

        return self


# ==========================================
# Agent Response Schema
# ==========================================


class AgentResponse(AgentBase):
    """Serialize an agent retrieved from PostgreSQL."""

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID

    status: AgentStatus

    is_archived: bool

    created_at: datetime

    updated_at: datetime


# ==========================================
# Agent Summary Schema
# ==========================================


class AgentSummary(BaseModel):
    """Lightweight agent representation for list views."""

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID

    name: str

    agent_type: AgentType

    status: AgentStatus

    department: str | None

    model_provider: str | None

    model_name: str | None

    requires_approval: bool

    is_archived: bool

    created_at: datetime

    updated_at: datetime


# ==========================================
# Paginated Agent Response
# ==========================================


class AgentListResponse(BaseModel):
    """Paginated collection of AI agents."""

    items: list[AgentSummary]

    total: int = Field(
        ge=0,
    )

    page: int = Field(
        ge=1,
    )

    page_size: int = Field(
        ge=1,
        le=100,
    )

    total_pages: int = Field(
        ge=0,
    )
