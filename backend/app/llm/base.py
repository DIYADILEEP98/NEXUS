"""
NEXUS - Abstract language model provider.

Defines the common interface implemented by
all supported language model providers.
"""

from abc import ABC, abstractmethod

from app.llm.schemas import (
    LLMProviderName,
    LLMRequest,
    LLMResponse,
)


class BaseLLMProvider(ABC):
    """Abstract interface for language model providers."""

    @property
    @abstractmethod
    def name(self) -> LLMProviderName:
        """Return the provider identifier."""
        raise NotImplementedError

    @abstractmethod
    async def generate(
        self,
        request: LLMRequest,
    ) -> LLMResponse:
        """Generate a language model response."""
        raise NotImplementedError

    @abstractmethod
    async def health_check(self) -> bool:
        """Verify provider availability."""
        raise NotImplementedError

    @abstractmethod
    async def list_models(self) -> list[str]:
        """Retrieve available language models."""
        raise NotImplementedError

    @abstractmethod
    async def close(self) -> None:
        """Release provider resources."""
        raise NotImplementedError
