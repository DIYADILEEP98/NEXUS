"""NEXUS - AI API integration tests."""

import json
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.llm.exceptions import (
    LLMConfigurationError,
    LLMError,
    LLMResponseError,
    LLMTimeoutError,
    ProviderUnavailableError,
)
from app.llm.providers.ollama import OllamaProvider
from app.llm.schemas import (
    LLMProviderName,
    LLMResponse,
    TokenUsage,
)
from app.main import app

BASE_URL = "/api/v1/llm"


@pytest.fixture
def mock_provider():
    """Create a simulated AI provider."""

    provider = AsyncMock(spec=OllamaProvider)

    provider.name = LLMProviderName.OLLAMA
    provider.health_check.return_value = True
    provider.list_models.return_value = ["qwen3:4b"]

    provider.generate.return_value = LLMResponse(
        request_id=uuid4(),
        provider=LLMProviderName.OLLAMA,
        model="qwen3:4b",
        content="Sales increased by 15%.",
        usage=TokenUsage(
            input_tokens=25,
            output_tokens=15,
        ),
        finish_reason="stop",
        latency_ms=125.5,
    )

    return provider


@pytest.fixture
def client(_business_identity, mock_provider):
    """Create an isolated FastAPI test client."""

    with (
        patch(
            "app.api.v1.llm.OllamaProvider",
            return_value=mock_provider,
        ),
        TestClient(app) as test_client,
    ):
        yield test_client


@pytest.fixture
def payload():
    """Create a valid generation request."""

    return {
        "model": "qwen3:4b",
        "messages": [
            {
                "role": "user",
                "content": "Analyse monthly sales.",
            }
        ],
        "temperature": 0.3,
        "max_tokens": 512,
        "timeout_seconds": 120,
        "json_mode": False,
    }


def test_health_success(client):
    response = client.get(f"{BASE_URL}/health")

    assert response.status_code == 200

    assert response.json() == {
        "provider": "ollama",
        "status": "healthy",
        "available": True,
    }


def test_health_unavailable(client, mock_provider):
    mock_provider.health_check.return_value = False

    response = client.get(f"{BASE_URL}/health")

    assert response.status_code == 503
    assert response.json()["available"] is False
    assert response.json()["status"] == "unavailable"


def test_health_cleanup(client, mock_provider):
    client.get(f"{BASE_URL}/health")

    mock_provider.close.assert_awaited_once()


def test_list_models(client):
    response = client.get(f"{BASE_URL}/models")

    assert response.status_code == 200

    data = response.json()

    assert data["provider"] == "ollama"
    assert data["models"] == ["qwen3:4b"]
    assert data["total"] == 1


def test_multiple_models(client, mock_provider):
    mock_provider.list_models.return_value = [
        "qwen3:4b",
        "llama3.2:3b",
    ]

    response = client.get(f"{BASE_URL}/models")

    assert response.status_code == 200
    assert response.json()["total"] == 2


def test_empty_models(client, mock_provider):
    mock_provider.list_models.return_value = []

    response = client.get(f"{BASE_URL}/models")

    assert response.status_code == 200
    assert response.json()["models"] == []
    assert response.json()["total"] == 0


@pytest.mark.parametrize(
    ("exception", "expected_status"),
    [
        (LLMTimeoutError("Timeout"), 504),
        (ProviderUnavailableError("Offline"), 503),
        (LLMError("Unexpected failure"), 502),
    ],
)
def test_model_discovery_errors(
    client,
    mock_provider,
    exception,
    expected_status,
):
    mock_provider.list_models.side_effect = exception

    response = client.get(f"{BASE_URL}/models")

    assert response.status_code == expected_status
    assert "detail" in response.json()

    mock_provider.close.assert_awaited_once()


def test_generate_success(client, payload):
    response = client.post(
        f"{BASE_URL}/generate",
        json=payload,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["provider"] == "ollama"
    assert data["model"] == "qwen3:4b"
    assert data["content"] == "Sales increased by 15%."
    assert data["finish_reason"] == "stop"
    assert data["latency_ms"] == 125.5
    assert "request_id" in data
    assert "created_at" in data


def test_token_usage(client, payload):
    response = client.post(
        f"{BASE_URL}/generate",
        json=payload,
    )

    assert response.status_code == 200

    usage = response.json()["usage"]

    assert usage["input_tokens"] == 25
    assert usage["output_tokens"] == 15


def test_generation_parameters(client, mock_provider, payload):
    response = client.post(
        f"{BASE_URL}/generate",
        json=payload,
    )

    assert response.status_code == 200

    mock_provider.generate.assert_awaited_once()

    request = mock_provider.generate.await_args.args[0]

    assert request.model == "qwen3:4b"
    assert request.temperature == 0.3
    assert request.max_tokens == 512
    assert request.timeout_seconds == 120
    assert request.json_mode is False


def test_structured_json(client, mock_provider, payload):
    payload["json_mode"] = True

    financial_data = {
        "revenue": 500000,
        "expenses": 350000,
        "profit": 150000,
        "profit_margin_percentage": 30,
    }

    mock_provider.generate.return_value = LLMResponse(
        request_id=uuid4(),
        provider=LLMProviderName.OLLAMA,
        model="qwen3:4b",
        content=json.dumps(financial_data),
        latency_ms=100.0,
    )

    response = client.post(
        f"{BASE_URL}/generate",
        json=payload,
    )

    assert response.status_code == 200

    result = json.loads(response.json()["content"])

    assert result == financial_data
    assert mock_provider.generate.await_args.args[0].json_mode is True


def test_unknown_model(client, mock_provider, payload):
    payload["model"] = "unknown-model"

    response = client.post(
        f"{BASE_URL}/generate",
        json=payload,
    )

    assert response.status_code == 400

    mock_provider.generate.assert_not_awaited()


@pytest.mark.parametrize(
    ("exception", "expected_status"),
    [
        (LLMConfigurationError("Invalid configuration"), 400),
        (LLMTimeoutError("Timeout"), 504),
        (ProviderUnavailableError("Offline"), 503),
        (LLMResponseError("Invalid response"), 502),
        (LLMError("Unexpected failure"), 502),
    ],
)
def test_generation_errors(
    client,
    mock_provider,
    payload,
    exception,
    expected_status,
):
    mock_provider.generate.side_effect = exception

    response = client.post(
        f"{BASE_URL}/generate",
        json=payload,
    )

    assert response.status_code == expected_status
    assert "detail" in response.json()

    mock_provider.close.assert_awaited_once()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("model", ""),
        ("messages", []),
        ("temperature", -1),
        ("temperature", 3),
        ("max_tokens", 0),
        ("max_tokens", 50000),
        ("timeout_seconds", 0),
        ("timeout_seconds", 700),
    ],
)
def test_invalid_parameters(
    client,
    mock_provider,
    payload,
    field,
    value,
):
    payload[field] = value

    response = client.post(
        f"{BASE_URL}/generate",
        json=payload,
    )

    assert response.status_code == 422

    mock_provider.generate.assert_not_awaited()


def test_invalid_message_role(client, payload):
    payload["messages"][0]["role"] = "invalid"

    response = client.post(
        f"{BASE_URL}/generate",
        json=payload,
    )

    assert response.status_code == 422


def test_empty_message(client, payload):
    payload["messages"][0]["content"] = ""

    response = client.post(
        f"{BASE_URL}/generate",
        json=payload,
    )

    assert response.status_code == 422


def test_whitespace_message(client, payload):
    payload["messages"][0]["content"] = "   "

    response = client.post(
        f"{BASE_URL}/generate",
        json=payload,
    )

    assert response.status_code == 422


def test_missing_request_body(client):
    response = client.post(f"{BASE_URL}/generate")

    assert response.status_code == 422


def test_extra_fields(client, payload):
    payload["unexpected_field"] = "invalid"

    response = client.post(
        f"{BASE_URL}/generate",
        json=payload,
    )

    assert response.status_code == 422


def test_unsupported_method(client):
    response = client.get(f"{BASE_URL}/generate")

    assert response.status_code == 405


def test_generation_cleanup(client, mock_provider, payload):
    response = client.post(
        f"{BASE_URL}/generate",
        json=payload,
    )

    assert response.status_code == 200

    mock_provider.close.assert_awaited_once()


def test_error_information_hidden(client, mock_provider, payload):
    mock_provider.generate.side_effect = LLMError(
        "Sensitive internal configuration details"
    )

    response = client.post(
        f"{BASE_URL}/generate",
        json=payload,
    )

    assert response.status_code == 502
    assert "Sensitive internal configuration" not in response.text


def test_openapi_registration(client):
    response = client.get("/openapi.json")

    assert response.status_code == 200

    paths = response.json()["paths"]

    assert f"{BASE_URL}/health" in paths
    assert f"{BASE_URL}/models" in paths
    assert f"{BASE_URL}/generate" in paths
