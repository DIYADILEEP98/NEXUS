"""NEXUS - AI tool selection and orchestration tests."""

import asyncio
import json
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.tools.catalog import build_tool_registry
from app.tools.exceptions import (
    ToolExecutionError,
    ToolPermissionError,
    ToolTimeoutError,
    ToolValidationError,
)
from app.tools.orchestrator import ToolOrchestrator
from app.tools.schemas import ToolExecutionStatus
from app.tools.selector import AIToolSelector, ToolSelection

ALLOWED = frozenset({"financial_calculator"})

INSTRUCTION = "Calculate profit. Revenue is AED 850000 and expenses are AED 595000."


@pytest.fixture
def registry():
    return build_tool_registry()


@pytest.fixture
def orchestrator(registry):
    return ToolOrchestrator(
        registry=registry,
        allowed_tools=ALLOWED,
    )


@pytest.fixture
def selection():
    return ToolSelection(
        tool_name="financial_calculator",
        revenue="850000",
        expenses="595000",
        currency="AED",
        reasoning="Financial calculation requested.",
    )


def run_selector(registry, handler, instruction=INSTRUCTION):
    async def execute():
        async with AIToolSelector(
            registry=registry,
            allowed_tools=ALLOWED,
            transport=httpx.MockTransport(handler),
        ) as selector:
            return await selector.select(instruction)

    return asyncio.run(execute())


def test_successful_selection(registry, selection):
    def handler(request):
        payload = json.loads(request.content)

        assert request.url.path == "/api/chat"
        assert payload["model"] == "qwen3:4b"
        assert payload["stream"] is False
        assert payload["think"] is False
        assert isinstance(payload["format"], dict)

        return httpx.Response(
            200,
            json={
                "message": {
                    "content": selection.model_dump_json(),
                },
                "done": True,
                "done_reason": "stop",
            },
        )

    result = run_selector(registry, handler)

    assert result.tool_name == "financial_calculator"
    assert result.revenue == "850000"
    assert result.expenses == "595000"


@pytest.mark.parametrize(
    "instruction",
    [
        "Write a welcome email.",
        "Summarise this document.",
        "Find potential customers.",
        "What is the weather?",
        "Calculate profit.",
        "Revenue is AED 50000.",
        "Expenses are AED 10000.",
        "Explain artificial intelligence.",
    ],
)
def test_unsupported_requests(registry, instruction):
    def handler(request):
        pytest.fail("Ollama should not be called.")

    result = run_selector(
        registry,
        handler,
        instruction,
    )

    assert result.tool_name == "none"


@pytest.mark.parametrize(
    "instruction",
    ["", "   ", "\n", "A" * 5001],
)
def test_invalid_instruction(registry, instruction):
    def handler(request):
        pytest.fail("Invalid input reached Ollama.")

    with pytest.raises(ToolValidationError):
        run_selector(registry, handler, instruction)


def test_permission_denied(registry):
    async def execute():
        async with AIToolSelector(
            registry=registry,
            allowed_tools=frozenset(),
        ) as selector:
            await selector.select(INSTRUCTION)

    with pytest.raises(ToolPermissionError):
        asyncio.run(execute())


def test_provider_unavailable(registry):
    def handler(request):
        raise httpx.ConnectError("Connection failed")

    with pytest.raises(ToolExecutionError):
        run_selector(registry, handler)


def test_provider_timeout(registry):
    def handler(request):
        raise httpx.ReadTimeout("Timeout")

    with pytest.raises(ToolTimeoutError):
        run_selector(registry, handler)


@pytest.mark.parametrize(
    "status_code",
    [400, 404, 500, 503],
)
def test_http_errors(registry, status_code):
    def handler(request):
        return httpx.Response(status_code)

    with pytest.raises(ToolExecutionError):
        run_selector(registry, handler)


def test_malformed_response(registry):
    def handler(request):
        return httpx.Response(
            200,
            json={
                "done": True,
                "message": {"content": "invalid JSON"},
            },
        )

    with pytest.raises(ToolValidationError):
        run_selector(registry, handler)


def test_incomplete_response(registry):
    def handler(request):
        return httpx.Response(200, json={"done": False})

    with pytest.raises(ToolExecutionError):
        run_selector(registry, handler)


def test_truncated_selection(registry):
    def handler(request):
        return httpx.Response(
            200,
            json={
                "done": True,
                "done_reason": "length",
            },
        )

    with pytest.raises(ToolExecutionError):
        run_selector(registry, handler)


def test_unknown_ai_tool(registry):
    def handler(request):
        return httpx.Response(
            200,
            json={
                "done": True,
                "message": {
                    "content": json.dumps(
                        {
                            "tool_name": "unknown_tool",
                            "reasoning": "Unknown selection",
                        }
                    )
                },
            },
        )

    with pytest.raises(ToolValidationError):
        run_selector(registry, handler)


@pytest.mark.parametrize(
    ("revenue", "expenses"),
    [
        ("850000", "595000"),
        ("100000", "120000"),
        ("50000", "50000"),
        ("100000", "0"),
        ("0", "10000"),
        ("100.10", "50.05"),
    ],
)
def test_deterministic_extraction(revenue, expenses):
    instruction = f"Revenue is AED {revenue} and expenses are AED {expenses}."

    result = ToolOrchestrator.extract_explicit_financial_arguments(instruction)

    assert result["revenue"] == revenue
    assert result["expenses"] == expenses
    assert result["currency"] == "AED"


def test_mixed_currency_rejection():
    with pytest.raises(ToolValidationError):
        ToolOrchestrator.extract_explicit_financial_arguments(
            "Revenue is AED 50000 and expenses are USD 20000."
        )


def test_duplicate_revenue_rejection():
    with pytest.raises(ToolValidationError):
        ToolOrchestrator.extract_explicit_financial_arguments(
            "Revenue is AED 10000. Revenue is AED 20000. Expenses are AED 5000."
        )


def test_missing_expenses_rejection():
    with pytest.raises(ToolValidationError):
        ToolOrchestrator.extract_explicit_financial_arguments("Revenue is AED 50000.")


def test_unrelated_extraction():
    result = ToolOrchestrator.extract_explicit_financial_arguments(
        "Write a welcome email."
    )

    assert result is None


def test_successful_orchestration(orchestrator, selection):
    with patch.object(
        AIToolSelector,
        "select",
        new_callable=AsyncMock,
        return_value=selection,
    ):
        selected, result = asyncio.run(orchestrator.execute(INSTRUCTION))

    assert selected.tool_name == "financial_calculator"
    assert result.status == ToolExecutionStatus.COMPLETED
    assert result.output["profit"] == "255000.00"
    assert result.output["profit_margin_percentage"] == "30.00"


def test_break_even_orchestration(orchestrator, selection):
    selection.expenses = "50000.0.00"

    with patch.object(
        AIToolSelector,
        "select",
        new_callable=AsyncMock,
        return_value=selection,
    ):
        selected, result = asyncio.run(
            orchestrator.execute("Revenue is AED 50000 and expenses are AED 50000.")
        )

    assert selected.expenses == "50000"
    assert result.output["profit"] == "0.00"
    assert result.output["financial_status"] == "break_even"


def test_invented_amount_correction(orchestrator, selection):
    selection.revenue = "999999"
    selection.expenses = "1"

    with patch.object(
        AIToolSelector,
        "select",
        new_callable=AsyncMock,
        return_value=selection,
    ):
        selected, result = asyncio.run(orchestrator.execute(INSTRUCTION))

    assert selected.revenue == "850000"
    assert selected.expenses == "595000"
    assert result.output["profit"] == "255000.00"


def test_swapped_amount_correction(orchestrator, selection):
    selection.revenue = "595000"
    selection.expenses = "850000"

    with patch.object(
        AIToolSelector,
        "select",
        new_callable=AsyncMock,
        return_value=selection,
    ):
        selected, result = asyncio.run(orchestrator.execute(INSTRUCTION))

    assert selected.revenue == "850000"
    assert selected.expenses == "595000"
    assert result.output["profit"] == "255000.00"


def test_no_tool_selected(orchestrator):
    selection = ToolSelection(
        tool_name="none",
        reasoning="No suitable tool.",
    )

    with patch.object(
        AIToolSelector,
        "select",
        new_callable=AsyncMock,
        return_value=selection,
    ):
        selected, result = asyncio.run(orchestrator.execute("Write an email."))

    assert selected.tool_name == "none"
    assert result is None


def test_missing_ai_arguments(selection):
    selection.expenses = None

    with pytest.raises(ToolValidationError):
        ToolOrchestrator.verify_financial_arguments(
            INSTRUCTION,
            selection,
        )


def test_incorrect_ai_currency(selection):
    selection.currency = "USD"

    with pytest.raises(ToolValidationError):
        ToolOrchestrator.verify_financial_arguments(
            INSTRUCTION,
            selection,
        )


def test_invalid_ai_currency(selection):
    selection.currency = "123"

    with pytest.raises(ToolValidationError):
        ToolOrchestrator.verify_financial_arguments(
            INSTRUCTION,
            selection,
        )


def test_incorrect_ai_amount(selection):
    selection.revenue = "999999"

    with pytest.raises(ToolValidationError):
        ToolOrchestrator.verify_financial_arguments(
            INSTRUCTION,
            selection,
        )


def test_invalid_ai_number_format(selection):
    selection.expenses = "595000.0.00"

    with pytest.raises(ToolValidationError):
        ToolOrchestrator.verify_financial_arguments(
            INSTRUCTION,
            selection,
        )


def test_valid_ai_arguments(selection):
    result = ToolOrchestrator.verify_financial_arguments(
        INSTRUCTION,
        selection,
    )

    assert result["revenue"] == "850000"
    assert result["expenses"] == "595000"


def test_selector_cleanup(registry):
    async def execute():
        selector = AIToolSelector(
            registry=registry,
            allowed_tools=ALLOWED,
        )

        async with selector:
            assert selector.client.is_closed is False

        assert selector.client.is_closed is True

    asyncio.run(execute())
