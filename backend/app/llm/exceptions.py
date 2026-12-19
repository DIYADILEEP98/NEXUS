"""NEXUS language model exceptions."""

from app.core.exceptions import NexusError


class LLMError(NexusError):
    """Base language model exception."""


class ProviderNotFoundError(LLMError):
    """Requested provider is not registered."""


class ProviderUnavailableError(LLMError):
    """Language model provider is unavailable."""


class LLMAuthenticationError(LLMError):
    """Provider authentication failed."""


class LLMTimeoutError(LLMError):
    """Language model request timed out."""


class LLMRateLimitError(LLMError):
    """Provider rate limit exceeded."""


class LLMResponseError(LLMError):
    """Provider returned an invalid response."""


class LLMConfigurationError(LLMError):
    """Language model configuration is invalid."""


class LLMContextLimitError(LLMError):
    """Model context window exceeded."""
