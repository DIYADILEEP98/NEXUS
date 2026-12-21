"""NEXUS - AI tool REST API integration tests."""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.tools.exceptions import (
    ToolExecutionError,
    ToolNotFoundError,
    ToolPermissionError,
    ToolTimeoutError,
    ToolValidationError,
)
from app.tools.selector import AIToolSelector, ToolSelection

BASE_URL = "/api/v1/tools"

INSTRUCTION = (
    "Calculate profit and profit margin. "
    "Revenue is AED 1200000 and expenses are AED 840000."
)


@pytest.fixture
def client(
    _business_identity,
):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def selection():
    return ToolSelection(
        tool_name="financial_calculator",
        revenue="1200000",
        expenses="840000",
        currency="AED",
        reasoning="Financial calculation requested.",
    )


@pytest.fixture
def mock_selection(selection):
    with patch.object(
        AIToolSelector,
        "select",
        new_callable=AsyncMock,
        return_value=selection,
    ) as mock:
        yield mock


def test_list_tools(client):
    response = client.get(BASE_URL)

    assert response.status_code == 200

    data = response.json()

    assert data["total"] >= 1
    assert isinstance(data["tools"], list)


def test_financial_calculator_registered(client):
    response = client.get(BASE_URL)

    names = [tool["name"] for tool in response.json()["tools"]]

    assert "financial_calculator" in names


def test_only_enabled_tools_visible(client):
    response = client.get(BASE_URL)

    for tool in response.json()["tools"]:
        assert tool["enabled"] is True


def test_tool_details(client):
    response = client.get(f"{BASE_URL}/financial_calculator")

    assert response.status_code == 200

    data = response.json()

    assert data["definition"]["name"] == "financial_calculator"
    assert data["definition"]["category"] == "finance"
    assert data["definition"]["read_only"] is True
    assert data["definition"]["risk_level"] == "low"


def test_input_schema(client):
    response = client.get(f"{BASE_URL}/financial_calculator")

    schema = response.json()["input_schema"]

    assert "revenue" in schema["properties"]
    assert "expenses" in schema["properties"]
    assert "currency" in schema["properties"]


def test_output_schema(client):
    response = client.get(f"{BASE_URL}/financial_calculator")

    schema = response.json()["output_schema"]

    assert "profit" in schema["properties"]
    assert "profit_margin_percentage" in schema["properties"]
    assert "financial_status" in schema["properties"]


def test_unknown_tool(client):
    response = client.get(f"{BASE_URL}/unknown_tool")

    assert response.status_code == 404


def test_missing_registered_tool(client):
    with patch(
        "app.api.v1.tools.tool_registry.get",
        side_effect=ToolNotFoundError("Missing tool"),
    ):
        response = client.get(f"{BASE_URL}/financial_calculator")

    assert response.status_code == 404


def test_disabled_tool(client):
    with patch("app.api.v1.tools.tool_registry.get") as mock_get:
        mock_get.return_value.definition.enabled = False

        response = client.get(f"{BASE_URL}/financial_calculator")

    assert response.status_code == 404


def test_execute_financial_tool(client, mock_selection):
    response = client.post(
        f"{BASE_URL}/execute",
        json={"instruction": INSTRUCTION},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["selection"]["tool_name"] == "financial_calculator"
    assert data["result"]["status"] == "completed"

    mock_selection.assert_awaited_once()


def test_financial_calculation_accuracy(client, mock_selection):
    response = client.post(
        f"{BASE_URL}/execute",
        json={"instruction": INSTRUCTION},
    )

    output = response.json()["result"]["output"]

    assert output["revenue"] == "1200000.00"
    assert output["expenses"] == "840000.00"
    assert output["profit"] == "360000.00"
    assert output["profit_margin_percentage"] == "30.00"
    assert output["financial_status"] == "profitable"


def test_execution_metadata(client, mock_selection):
    response = client.post(
        f"{BASE_URL}/execute",
        json={"instruction": INSTRUCTION},
    )

    result = response.json()["result"]

    assert result["call_id"]
    assert result["completed_at"]
    assert result["latency_ms"] >= 0
    assert result["error_message"] is None


@pytest.mark.parametrize(
    ("revenue", "expenses", "profit", "expected_status"),
    [
        ("100000", "120000", "-20000.00", "loss"),
        ("50000", "50000", "0.00", "break_even"),
        ("50000", "0", "50000.00", "profitable"),
        ("0", "5000", "-5000.00", "loss"),
        ("100.10", "50.05", "50.05", "profitable"),
    ],
)
def test_financial_scenarios(
    client,
    mock_selection,
    revenue,
    expenses,
    profit,
    expected_status,
):
    instruction = (
        f"Calculate profit. Revenue is AED {revenue} and expenses are AED {expenses}."
    )

    response = client.post(
        f"{BASE_URL}/execute",
        json={"instruction": instruction},
    )

    assert response.status_code == 200

    output = response.json()["result"]["output"]

    assert output["profit"] == profit
    assert output["financial_status"] == expected_status


def test_unsupported_request(client):
    response = client.post(
        f"{BASE_URL}/execute",
        json={"instruction": "Write a professional welcome email."},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["selection"]["tool_name"] == "none"
    assert data["result"] is None


def test_mixed_currency_rejection(client, mock_selection):
    response = client.post(
        f"{BASE_URL}/execute",
        json={"instruction": ("Revenue is AED 50000 and expenses are USD 20000.")},
    )

    assert response.status_code == 400


def test_duplicate_revenue_rejection(client, mock_selection):
    response = client.post(
        f"{BASE_URL}/execute",
        json={
            "instruction": (
                "Revenue is AED 50000. Revenue is AED 80000. Expenses are AED 20000."
            )
        },
    )

    assert response.status_code == 400


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"instruction": ""},
        {"instruction": "   "},
        {"instruction": None},
        {"instruction": 123},
        {"instruction": []},
        {"instruction": "A" * 5001},
        {"instruction": "Example", "unexpected": True},
    ],
)
def test_invalid_request_payload(client, payload):
    response = client.post(
        f"{BASE_URL}/execute",
        json=payload,
    )

    assert response.status_code == 422


def test_missing_request_body(client):
    response = client.post(f"{BASE_URL}/execute")

    assert response.status_code == 422


def test_client_cannot_override_permissions(client):
    response = client.post(
        f"{BASE_URL}/execute",
        json={
            "instruction": INSTRUCTION,
            "allowed_tools": ["financial_calculator"],
            "approved": True,
        },
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("exception", "expected_status"),
    [
        (ToolValidationError("Invalid input"), 400),
        (ToolPermissionError("Forbidden"), 403),
        (ToolTimeoutError("Timeout"), 504),
        (ToolExecutionError("Provider error"), 502),
    ],
)
def test_execution_error_mapping(
    client,
    exception,
    expected_status,
):
    with patch(
        "app.api.v1.tools.ToolOrchestrator.execute",
        new_callable=AsyncMock,
        side_effect=exception,
    ):
        response = client.post(
            f"{BASE_URL}/execute",
            json={"instruction": INSTRUCTION},
        )

    assert response.status_code == expected_status
    assert "detail" in response.json()


def test_internal_errors_hidden(client):
    with patch(
        "app.api.v1.tools.ToolOrchestrator.execute",
        new_callable=AsyncMock,
        side_effect=ToolExecutionError("Sensitive internal configuration"),
    ):
        response = client.post(
            f"{BASE_URL}/execute",
            json={"instruction": INSTRUCTION},
        )

    assert response.status_code == 502
    assert "Sensitive internal configuration" not in response.text


def test_tool_allowlist_enforcement(client):
    with patch(
        "app.api.v1.tools.ALLOWED_TOOLS",
        frozenset(),
    ):
        response = client.get(BASE_URL)

        assert response.status_code == 200
        assert response.json()["total"] == 0

        response = client.post(
            f"{BASE_URL}/execute",
            json={"instruction": INSTRUCTION},
        )

        assert response.status_code == 403


def test_openapi_registration(client):
    response = client.get("/openapi.json")

    assert response.status_code == 200

    paths = response.json()["paths"]

    assert BASE_URL in paths
    assert f"{BASE_URL}/execute" in paths
    assert f"{BASE_URL}/{{tool_name}}" in paths


def test_response_content_type(client):
    response = client.get(BASE_URL)

    assert "application/json" in response.headers["content-type"]


def test_real_timeout_mapping(client):
    """Verify HTTPX timeouts reach the API as HTTP 504."""

    import httpx

    with patch.object(
        httpx.AsyncClient,
        "post",
        new_callable=AsyncMock,
        side_effect=httpx.ReadTimeout("Inference timeout"),
    ):
        response = client.post(
            f"{BASE_URL}/execute",
            json={"instruction": INSTRUCTION},
        )

    assert response.status_code == 504
    assert "timed out" in response.json()["detail"].lower()
