"""NEXUS - Ollama provider automated tests."""

import asyncio
import json

import httpx
import pytest

from app.llm.exceptions import (
    LLMConfigurationError,
    LLMResponseError,
    LLMTimeoutError,
    ProviderUnavailableError,
)
from app.llm.providers.ollama import OllamaProvider
from app.llm.schemas import (
    LLMMessage,
    LLMProviderName,
    LLMRequest,
    MessageRole,
)


def make_request(**kwargs):
    """Create a sample AI request."""

    return LLMRequest(
        model="qwen3:4b",
        messages=[
            LLMMessage(
                role=MessageRole.USER,
                content="Analyse monthly sales.",
            )
        ],
        **kwargs,
    )


def make_response():
    """Create a simulated Ollama response."""

    return {
        "model": "qwen3:4b",
        "message": {
            "role": "assistant",
            "content": "Sales increased by 15%.",
        },
        "done": True,
        "done_reason": "stop",
        "prompt_eval_count": 25,
        "eval_count": 15,
    }


def run_provider(handler, operation):
    """Execute a provider operation with automatic cleanup."""

    async def execute():
        provider = OllamaProvider(transport=httpx.MockTransport(handler))

        try:
            return await operation(provider)
        finally:
            await provider.close()

    return asyncio.run(execute())


def test_provider_name():
    """Verify provider identity."""

    provider = OllamaProvider()

    try:
        assert provider.name == LLMProviderName.OLLAMA
    finally:
        asyncio.run(provider.close())


def test_health_check_success():
    """Verify healthy Ollama server."""

    def handler(request):
        assert request.url.path == "/api/version"
        return httpx.Response(
            200,
            json={"version": "0.40.24"},
        )

    result = run_provider(
        handler,
        lambda provider: provider.health_check(),
    )

    assert result is True


def test_health_check_failure():
    """Verify unavailable Ollama server."""

    def handler(request):
        raise httpx.ConnectError("Connection failed")

    result = run_provider(
        handler,
        lambda provider: provider.health_check(),
    )

    assert result is False


def test_list_models():
    """Verify installed model discovery."""

    def handler(request):
        assert request.url.path == "/api/tags"

        return httpx.Response(
            200,
            json={
                "models": [
                    {"name": "qwen3:4b"},
                    {"name": "llama3.2:3b"},
                ]
            },
        )

    result = run_provider(
        handler,
        lambda provider: provider.list_models(),
    )

    assert result == ["qwen3:4b", "llama3.2:3b"]


def test_empty_model_list():
    """Verify empty model collection."""

    result = run_provider(
        lambda request: httpx.Response(
            200,
            json={"models": []},
        ),
        lambda provider: provider.list_models(),
    )

    assert result == []


def test_invalid_model_list():
    """Reject malformed model collections."""

    with pytest.raises(LLMResponseError):
        run_provider(
            lambda request: httpx.Response(
                200,
                json={"models": "invalid"},
            ),
            lambda provider: provider.list_models(),
        )


def test_generate_success():
    """Verify successful AI generation."""

    ai_request = make_request()

    def handler(request):
        assert request.method == "POST"
        assert request.url.path == "/api/chat"

        payload = json.loads(request.content)

        assert payload["model"] == "qwen3:4b"
        assert payload["stream"] is False
        assert payload["think"] is False
        assert payload["options"]["num_ctx"] == 4096
        assert "format" not in payload

        return httpx.Response(
            200,
            json=make_response(),
        )

    result = run_provider(
        handler,
        lambda provider: provider.generate(ai_request),
    )

    assert result.request_id == ai_request.request_id
    assert result.provider == LLMProviderName.OLLAMA
    assert result.model == "qwen3:4b"
    assert result.content == "Sales increased by 15%."
    assert result.finish_reason == "stop"
    assert result.latency_ms >= 0


def test_token_usage():
    """Verify token accounting."""

    result = run_provider(
        lambda request: httpx.Response(
            200,
            json=make_response(),
        ),
        lambda provider: provider.generate(make_request()),
    )

    assert result.usage is not None
    assert result.usage.input_tokens == 25
    assert result.usage.output_tokens == 15
    assert result.usage.total_tokens == 40


def test_generation_parameters():
    """Verify temperature and output limits."""

    def handler(request):
        payload = json.loads(request.content)

        assert payload["options"]["temperature"] == 0.7
        assert payload["options"]["num_predict"] == 256

        return httpx.Response(
            200,
            json=make_response(),
        )

    run_provider(
        handler,
        lambda provider: provider.generate(
            make_request(
                temperature=0.7,
                max_tokens=256,
            )
        ),
    )


def test_json_generation():
    """Verify structured AI output."""

    def handler(request):
        payload = json.loads(request.content)

        assert payload["format"] == "json"

        data = make_response()

        data["message"]["content"] = json.dumps(
            {
                "revenue": 500000,
                "expenses": 350000,
                "profit": 150000,
            }
        )

        return httpx.Response(200, json=data)

    result = run_provider(
        handler,
        lambda provider: provider.generate(make_request(json_mode=True)),
    )

    parsed = json.loads(result.content)

    assert parsed["profit"] == 150000


def test_invalid_json_generation():
    """Reject invalid structured output."""

    with pytest.raises(LLMResponseError):
        run_provider(
            lambda request: httpx.Response(
                200,
                json=make_response(),
            ),
            lambda provider: provider.generate(make_request(json_mode=True)),
        )


def test_timeout():
    """Handle inference timeouts."""

    def handler(request):
        raise httpx.ReadTimeout("Timeout")

    with pytest.raises(LLMTimeoutError):
        run_provider(
            handler,
            lambda provider: provider.generate(make_request()),
        )


def test_connection_failure():
    """Handle connection failures."""

    def handler(request):
        raise httpx.ConnectError("Unavailable")

    with pytest.raises(ProviderUnavailableError):
        run_provider(
            handler,
            lambda provider: provider.generate(make_request()),
        )


@pytest.mark.parametrize("status_code", [500, 502, 503])
def test_server_errors(status_code):
    """Handle Ollama server failures."""

    with pytest.raises(ProviderUnavailableError):
        run_provider(
            lambda request: httpx.Response(status_code),
            lambda provider: provider.generate(make_request()),
        )


def test_model_not_found():
    """Handle missing AI models."""

    with pytest.raises(LLMConfigurationError):
        run_provider(
            lambda request: httpx.Response(404),
            lambda provider: provider.generate(make_request()),
        )


@pytest.mark.parametrize("status_code", [400, 403, 422])
def test_invalid_http_response(status_code):
    """Handle unsuccessful HTTP requests."""

    with pytest.raises(LLMResponseError):
        run_provider(
            lambda request: httpx.Response(status_code),
            lambda provider: provider.generate(make_request()),
        )


def test_invalid_response_json():
    """Reject malformed server JSON."""

    with pytest.raises(LLMResponseError):
        run_provider(
            lambda request: httpx.Response(
                200,
                content=b"invalid json",
            ),
            lambda provider: provider.generate(make_request()),
        )


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"error": "Model error"},
        {"message": None},
        {"message": {"content": ""}, "done": True},
        {"message": {"content": "   "}, "done": True},
        {"message": {"content": "Partial"}, "done": False},
        {"message": {"content": 123}, "done": True},
    ],
)
def test_malformed_response(data):
    """Reject malformed AI responses."""

    with pytest.raises(LLMResponseError):
        run_provider(
            lambda request: httpx.Response(200, json=data),
            lambda provider: provider.generate(make_request()),
        )


def test_context_limit():
    """Reject excessive output token limits."""

    def handler(request):
        pytest.fail("HTTP request should not be executed.")

    with pytest.raises(LLMConfigurationError):
        run_provider(
            handler,
            lambda provider: provider.generate(make_request(max_tokens=4096)),
        )


def test_invalid_token_metadata():
    """Reject negative token counts."""

    data = make_response()
    data["eval_count"] = -10

    with pytest.raises(LLMResponseError):
        run_provider(
            lambda request: httpx.Response(200, json=data),
            lambda provider: provider.generate(make_request()),
        )


def test_missing_token_metadata():
    """Verify default token counts."""

    data = make_response()

    del data["eval_count"]
    del data["prompt_eval_count"]

    result = run_provider(
        lambda request: httpx.Response(200, json=data),
        lambda provider: provider.generate(make_request()),
    )

    assert result.usage is not None
    assert result.usage.total_tokens == 0


def test_provider_close():
    """Verify safe provider shutdown."""

    async def execute():
        provider = OllamaProvider()

        await provider.close()
        await provider.close()

        assert provider._client.is_closed

    asyncio.run(execute())


def test_generation_after_close():
    """Prevent generation after shutdown."""

    async def execute():
        provider = OllamaProvider()

        await provider.close()

        with pytest.raises(ProviderUnavailableError):
            await provider.generate(make_request())

    asyncio.run(execute())


def test_health_after_close():
    """Closed providers must report unavailable."""

    async def execute():
        provider = OllamaProvider()

        await provider.close()

        assert await provider.health_check() is False

    asyncio.run(execute())
