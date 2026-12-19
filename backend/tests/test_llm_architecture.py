"""
NEXUS - LLM Architecture Tests.

Verifies provider abstraction, request validation,
response serialization and provider management.
"""

import asyncio
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.llm.base import BaseLLMProvider
from app.llm.exceptions import (
    LLMConfigurationError,
    LLMTimeoutError,
    ProviderNotFoundError,
)
from app.llm.registry import LLMProviderRegistry
from app.llm.schemas import (
    LLMMessage,
    LLMProviderName,
    LLMRequest,
    LLMResponse,
    MessageRole,
    TokenUsage,
)

# ==========================================
# Mock Language Model Provider
# ==========================================


class MockLLMProvider(BaseLLMProvider):
    """Simulated provider for offline testing."""

    def __init__(
        self,
        name: LLMProviderName = LLMProviderName.CUSTOM,
    ):
        self._name = name
        self.closed = False

    @property
    def name(self) -> LLMProviderName:
        return self._name

    async def generate(
        self,
        request: LLMRequest,
    ) -> LLMResponse:
        return LLMResponse(
            request_id=request.request_id,
            provider=self.name,
            model=request.model,
            content="Mock enterprise AI response",
            usage=TokenUsage(
                input_tokens=100,
                output_tokens=50,
            ),
            finish_reason="stop",
            latency_ms=25.5,
        )

    async def health_check(self) -> bool:
        return not self.closed

    async def list_models(self) -> list[str]:
        return ["mock-model", "mock-research-model"]

    async def close(self) -> None:
        self.closed = True


# ==========================================
# Shared Fixtures
# ==========================================


@pytest.fixture
def registry():
    return LLMProviderRegistry()


@pytest.fixture
def provider():
    return MockLLMProvider()


@pytest.fixture
def llm_request():
    return LLMRequest(
        model="mock-model",
        messages=[
            LLMMessage(
                role=MessageRole.SYSTEM,
                content="You are a business analyst.",
            ),
            LLMMessage(
                role=MessageRole.USER,
                content="Analyse quarterly sales.",
            ),
        ],
    )


# ==========================================
# Message Validation
# ==========================================


@pytest.mark.parametrize(
    "role",
    ["system", "user", "assistant"],
)
def test_valid_message_roles(role):
    message = LLMMessage(
        role=role,
        content="Test message",
    )

    assert message.role.value == role


@pytest.mark.parametrize(
    "content",
    ["", "   ", "\n", "\t"],
)
def test_empty_message_rejected(content):
    with pytest.raises(ValidationError):
        LLMMessage(
            role=MessageRole.USER,
            content=content,
        )


def test_invalid_message_role():
    with pytest.raises(ValidationError):
        LLMMessage.model_validate(
            {
                "role": "invalid",
                "content": "Test",
            }
        )


def test_message_immutability():
    message = LLMMessage(
        role=MessageRole.USER,
        content="Original message",
    )

    with pytest.raises(ValidationError):
        setattr(message, "content", "Modified")


# ==========================================
# Request Validation
# ==========================================


def test_request_defaults(llm_request):
    assert llm_request.request_id is not None
    assert llm_request.temperature == 0.3
    assert llm_request.max_tokens == 1024
    assert llm_request.timeout_seconds == 120
    assert llm_request.json_mode is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("model", ""),
        ("model", "   "),
        ("temperature", -1),
        ("temperature", 2.1),
        ("temperature", float("nan")),
        ("max_tokens", 0),
        ("max_tokens", 32769),
        ("timeout_seconds", 0),
        ("timeout_seconds", 601),
        ("messages", []),
        ("unknown_field", True),
    ],
)
def test_invalid_llm_request(field, value):
    payload = {
        "model": "mock-model",
        "messages": [
            {
                "role": "user",
                "content": "Test request",
            }
        ],
    }

    payload[field] = value

    with pytest.raises(ValidationError):
        LLMRequest.model_validate(payload)


# ==========================================
# Token Accounting
# ==========================================


def test_token_usage():
    usage = TokenUsage(
        input_tokens=150,
        output_tokens=250,
    )

    assert usage.total_tokens == 400


def test_default_token_usage():
    usage = TokenUsage()

    assert usage.total_tokens == 0


@pytest.mark.parametrize(
    "field",
    ["input_tokens", "output_tokens"],
)
def test_negative_token_usage(field):
    with pytest.raises(ValidationError):
        TokenUsage.model_validate({field: -1})


# ==========================================
# Provider Registry
# ==========================================


def test_empty_registry(registry):
    assert registry.list_providers() == []


def test_provider_registration(registry, provider):
    registry.register(provider)

    assert registry.is_registered(provider.name)
    assert registry.get(provider.name) is provider


def test_duplicate_registration(registry, provider):
    registry.register(provider)

    with pytest.raises(LLMConfigurationError):
        registry.register(provider)


def test_missing_provider(registry):
    with pytest.raises(ProviderNotFoundError):
        registry.get(LLMProviderName.OLLAMA)


def test_multiple_providers(registry):
    first = MockLLMProvider(LLMProviderName.OLLAMA)
    second = MockLLMProvider(LLMProviderName.CUSTOM)

    registry.register(first)
    registry.register(second)

    assert len(registry.list_providers()) == 2


def test_unregister_provider(registry, provider):
    registry.register(provider)

    asyncio.run(registry.unregister(provider.name))

    assert provider.closed is True
    assert not registry.is_registered(provider.name)


def test_close_all_providers(registry):
    first = MockLLMProvider(LLMProviderName.OLLAMA)
    second = MockLLMProvider(LLMProviderName.CUSTOM)

    registry.register(first)
    registry.register(second)

    asyncio.run(registry.close_all())

    assert first.closed is True
    assert second.closed is True
    assert registry.list_providers() == []


# ==========================================
# Mock AI Generation
# ==========================================


def test_mock_generation(provider, llm_request):
    result = asyncio.run(provider.generate(llm_request))

    assert result.request_id == llm_request.request_id
    assert result.provider == LLMProviderName.CUSTOM
    assert result.model == "mock-model"
    assert result.content == "Mock enterprise AI response"
    assert result.usage is not None
    assert result.usage.total_tokens == 150
    assert result.finish_reason == "stop"
    assert result.latency_ms == 25.5


def test_provider_health(provider):
    assert asyncio.run(provider.health_check()) is True


def test_closed_provider_health(provider):
    asyncio.run(provider.close())

    assert asyncio.run(provider.health_check()) is False


def test_available_models(provider):
    models = asyncio.run(provider.list_models())

    assert "mock-model" in models
    assert len(models) == 2


# ==========================================
# Response Validation
# ==========================================


def test_response_serialization(provider, llm_request):
    result = asyncio.run(provider.generate(llm_request))

    data = result.model_dump(mode="json")

    assert data["request_id"] == str(llm_request.request_id)
    assert data["provider"] == "custom"
    assert data["usage"]["input_tokens"] == 100
    assert data["created_at"] is not None


def test_negative_latency():
    with pytest.raises(ValidationError):
        LLMResponse(
            request_id=uuid4(),
            provider=LLMProviderName.CUSTOM,
            model="mock-model",
            content="Test",
            latency_ms=-1,
        )


# ==========================================
# Failure Management
# ==========================================


def test_provider_timeout(llm_request):
    class TimeoutProvider(MockLLMProvider):
        async def generate(self, request):
            raise LLMTimeoutError("Generation timed out")

    provider = TimeoutProvider()

    with pytest.raises(LLMTimeoutError):
        asyncio.run(provider.generate(llm_request))


def test_provider_cleanup_failure(registry):
    class BrokenProvider(MockLLMProvider):
        async def close(self):
            raise RuntimeError("Cleanup failed")

    broken = BrokenProvider()
    healthy = MockLLMProvider(LLMProviderName.OLLAMA)

    registry.register(broken)
    registry.register(healthy)

    with pytest.raises(ExceptionGroup) as error:
        asyncio.run(registry.close_all())

    assert len(error.value.exceptions) == 1
    assert healthy.closed is True
    assert registry.is_registered(broken.name)
