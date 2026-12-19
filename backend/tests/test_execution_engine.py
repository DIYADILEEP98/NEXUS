"""NEXUS - AI execution and regeneration tests."""

import asyncio
import json
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.guardrails.financial import FinancialValidationError
from app.llm.base import BaseLLMProvider
from app.llm.exceptions import (
    LLMResponseError,
    LLMTimeoutError,
    ProviderUnavailableError,
)
from app.llm.prompts.engine import PromptNotFoundError
from app.llm.schemas import (
    LLMProviderName,
    LLMResponse,
    TokenUsage,
)
from app.services.execution_engine import (
    AIExecutionEngine,
    ExecutionInput,
)


@pytest.fixture
def execution():
    return ExecutionInput(
        prompt_name="financial_analysis",
        variables={
            "period": "December 2026",
            "currency": "AED",
            "revenue": "500000",
            "expenses": "350000",
        },
    )


@pytest.fixture
def provider():
    return AsyncMock(spec=BaseLLMProvider)


def make_response(
    profit=150000,
    content=None,
    finish_reason="stop",
):
    data = {
        "revenue": 500000,
        "expenses": 350000,
        "profit": profit,
        "profit_margin_percentage": 30,
        "recommendations": ["Monitor costs."],
    }

    return LLMResponse(
        request_id=uuid4(),
        provider=LLMProviderName.OLLAMA,
        model="qwen3:4b",
        content=json.dumps(data) if content is None else content,
        usage=TokenUsage(
            input_tokens=100,
            output_tokens=50,
        ),
        latency_ms=500,
        finish_reason=finish_reason,
    )


def test_successful_execution(provider, execution):
    provider.generate.return_value = make_response()

    engine = AIExecutionEngine(provider)

    result = asyncio.run(engine.execute(execution))

    assert result.result["profit"] == 150000
    assert result.result["validation"]["attempts"] == 1
    assert result.result["validation"]["regenerated"] is False
    assert result.total_tokens == 150

    provider.generate.assert_awaited_once()


def test_automatic_regeneration(provider, execution):
    provider.generate.side_effect = [
        make_response(profit=900000),
        make_response(),
    ]

    engine = AIExecutionEngine(provider)

    result = asyncio.run(engine.execute(execution))

    assert result.result["profit"] == 150000
    assert result.result["validation"]["attempts"] == 2
    assert result.result["validation"]["regenerated"] is True
    assert provider.generate.await_count == 2


def test_regeneration_token_tracking(provider, execution):
    provider.generate.side_effect = [
        make_response(profit=1),
        make_response(),
    ]

    result = asyncio.run(AIExecutionEngine(provider).execute(execution))

    assert result.input_tokens == 200
    assert result.output_tokens == 100
    assert result.total_tokens == 300
    assert result.latency_ms == 1000


def test_regeneration_temperature(provider, execution):
    provider.generate.side_effect = [
        make_response(profit=1),
        make_response(),
    ]

    asyncio.run(AIExecutionEngine(provider).execute(execution))

    retry_request = provider.generate.await_args_list[1].args[0]

    assert retry_request.temperature == 0.0
    assert len(retry_request.messages) == 3
    correction = retry_request.messages[-1].content

    assert "recommendations" in correction.lower()
    assert "do not include financial figures" in correction.lower()
    assert retry_request.json_mode is True


def test_retry_limit(provider, execution):
    provider.generate.side_effect = [
        make_response(profit=1),
        make_response(profit=2),
    ]

    with pytest.raises(LLMResponseError):
        asyncio.run(AIExecutionEngine(provider).execute(execution))

    assert provider.generate.await_count == 2


def test_truncated_output_retry(provider, execution):
    provider.generate.side_effect = [
        make_response(finish_reason="length"),
        make_response(),
    ]

    result = asyncio.run(AIExecutionEngine(provider).execute(execution))

    assert result.result["validation"]["attempts"] == 2


def test_invalid_input_before_inference(provider, execution):
    execution.variables["revenue"] = "-5000"

    with pytest.raises(FinancialValidationError):
        asyncio.run(AIExecutionEngine(provider).execute(execution))

    provider.generate.assert_not_awaited()


def test_unknown_prompt(provider, execution):
    execution.prompt_name = "unknown_prompt"

    with pytest.raises(PromptNotFoundError):
        asyncio.run(AIExecutionEngine(provider).execute(execution))

    provider.generate.assert_not_awaited()


@pytest.mark.parametrize(
    "content",
    [
        "invalid",
        "{}",
        "[]",
        "null",
        "123",
        '{"amount": NaN}',
        '{"amount": Infinity}',
        '{"amount": 1e999}',
    ],
)
def test_invalid_json_output(content):
    with pytest.raises(LLMResponseError):
        AIExecutionEngine.validate_output(content)


def test_valid_json_output():
    result = AIExecutionEngine.validate_output('{"status": "success"}')

    assert result == {"status": "success"}


@pytest.mark.parametrize(
    "exception",
    [
        LLMTimeoutError("Timeout"),
        ProviderUnavailableError("Offline"),
        LLMResponseError("Provider rejected response"),
    ],
)
def test_provider_failure_without_retry(
    provider,
    execution,
    exception,
):
    provider.generate.side_effect = exception

    with pytest.raises(type(exception)):
        asyncio.run(AIExecutionEngine(provider).execute(execution))

    provider.generate.assert_awaited_once()


def test_nonfinancial_execution(provider):
    execution = ExecutionInput(
        prompt_name="document_summary",
        variables={
            "title": "Monthly report",
            "document": "Monthly sales increased.",
        },
    )

    provider.generate.return_value = make_response(
        content='{"summary": "Sales increased."}'
    )

    result = asyncio.run(AIExecutionEngine(provider).execute(execution))

    assert result.result["summary"] == "Sales increased."
    assert "validation" not in result.result

    provider.generate.assert_awaited_once()


def test_missing_usage(provider, execution):
    response = make_response().model_copy(update={"usage": None})

    provider.generate.return_value = response

    result = asyncio.run(AIExecutionEngine(provider).execute(execution))

    assert result.total_tokens == 0


def test_external_provider_not_closed(provider):
    async def run():
        async with AIExecutionEngine(provider):
            pass

    asyncio.run(run())

    provider.close.assert_not_awaited()


def test_owned_provider_closed():
    mock_provider = AsyncMock(spec=BaseLLMProvider)

    async def run():
        async with AIExecutionEngine():
            pass

    with patch(
        "app.services.execution_engine.OllamaProvider",
        return_value=mock_provider,
    ):
        asyncio.run(run())

    mock_provider.close.assert_awaited_once()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("temperature", -1),
        ("temperature", 3),
        ("max_tokens", 0),
        ("max_tokens", 2049),
        ("timeout_seconds", 0),
        ("timeout_seconds", 601),
        ("prompt_version", 0),
        ("model", ""),
        ("prompt_name", ""),
    ],
)
def test_invalid_execution_configuration(field, value):
    data = {
        "prompt_name": "financial_analysis",
        "variables": {},
    }

    data[field] = value

    with pytest.raises(ValidationError):
        ExecutionInput.model_validate(data)


def test_recommendations_only_response(provider, execution):
    """Verify deterministic financial calculations."""

    provider.generate.return_value = make_response(
        content=json.dumps(
            {
                "recommendations": [
                    "Improve operational efficiency.",
                    "Monitor recurring expenses.",
                    "Diversify revenue streams.",
                ]
            }
        )
    )

    result = asyncio.run(AIExecutionEngine(provider).execute(execution))

    financial = result.result

    assert financial["revenue"] == 500000
    assert financial["expenses"] == 350000
    assert financial["profit"] == 150000
    assert financial["profit_margin_percentage"] == 30

    assert financial["validation"]["numeric_checks_passed"] is True
    assert financial["validation"]["regenerated"] is False
    assert len(financial["recommendations"]) == 3

    provider.generate.assert_awaited_once()
