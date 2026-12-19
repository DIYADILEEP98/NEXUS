"""
NEXUS - Provider-independent LLM schemas.

Defines standardized requests, responses,
messages and token usage information.
"""

from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

# ==========================================
# Supported Providers
# ==========================================


class LLMProviderName(StrEnum):
    """Supported language model providers."""

    OLLAMA = "ollama"
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    CUSTOM = "custom"


# ==========================================
# Message Roles
# ==========================================


class MessageRole(StrEnum):
    """Supported conversation roles."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


# ==========================================
# Chat Message
# ==========================================


class LLMMessage(BaseModel):
    """Individual conversation message."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    role: MessageRole

    content: str = Field(
        min_length=1,
        max_length=100000,
        pattern=r"\S",
    )


# ==========================================
# Generation Request
# ==========================================


class LLMRequest(BaseModel):
    """Standard language model generation request."""

    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )

    request_id: UUID = Field(default_factory=uuid4)

    model: str = Field(
        min_length=1,
        max_length=150,
        pattern=r"\S",
    )

    messages: list[LLMMessage] = Field(
        min_length=1,
        max_length=100,
    )

    temperature: float = Field(
        default=0.3,
        ge=0.0,
        le=2.0,
    )

    max_tokens: int = Field(
        default=1024,
        ge=1,
        le=32768,
    )

    timeout_seconds: int = Field(
        default=120,
        ge=1,
        le=600,
    )

    json_mode: bool = False


# ==========================================
# Token Usage
# ==========================================


class TokenUsage(BaseModel):
    """Token consumption information."""

    model_config = ConfigDict(
        extra="forbid",
    )

    input_tokens: int = Field(
        default=0,
        ge=0,
    )

    output_tokens: int = Field(
        default=0,
        ge=0,
    )

    @property
    def total_tokens(self) -> int:
        """Return combined token consumption."""

        return self.input_tokens + self.output_tokens


# ==========================================
# Generation Response
# ==========================================


class LLMResponse(BaseModel):
    """Standardized language model response."""

    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )

    request_id: UUID

    provider: LLMProviderName

    model: str = Field(min_length=1)

    content: str

    usage: TokenUsage | None = None

    finish_reason: str | None = None

    latency_ms: float = Field(
        ge=0.0,
    )

    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
