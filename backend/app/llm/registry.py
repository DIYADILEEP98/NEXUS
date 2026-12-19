"""NEXUS dynamic language model provider registry."""

from app.llm.base import BaseLLMProvider
from app.llm.exceptions import (
    LLMConfigurationError,
    ProviderNotFoundError,
)
from app.llm.schemas import LLMProviderName


class LLMProviderRegistry:
    """Manage available language model providers."""

    def __init__(self) -> None:
        self._providers: dict[
            LLMProviderName,
            BaseLLMProvider,
        ] = {}

    def register(
        self,
        provider: BaseLLMProvider,
    ) -> None:
        """Register a provider instance."""

        if provider.name in self._providers:
            raise LLMConfigurationError(
                f"Provider already registered: {provider.name.value}"
            )

        self._providers[provider.name] = provider

    def get(
        self,
        name: LLMProviderName,
    ) -> BaseLLMProvider:
        """Retrieve a registered provider."""

        if name not in self._providers:
            raise ProviderNotFoundError(f"Provider not registered: {name.value}")

        return self._providers[name]

    def is_registered(
        self,
        name: LLMProviderName,
    ) -> bool:
        """Check whether a provider exists."""

        return name in self._providers

    def list_providers(self) -> list[LLMProviderName]:
        """Return registered provider identifiers."""

        return list(self._providers)

    async def unregister(
        self,
        name: LLMProviderName,
    ) -> None:
        """Close and remove a registered provider."""

        provider = self.get(name)

        await provider.close()

        del self._providers[name]

    async def close_all(self) -> None:
        """Close every registered provider."""

        errors = []

        for name in list(self._providers):
            try:
                await self.unregister(name)
            except Exception as error:
                errors.append(error)

        if errors:
            raise ExceptionGroup(
                "Failed to close one or more providers",
                errors,
            )
