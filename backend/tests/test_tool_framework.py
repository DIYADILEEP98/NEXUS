"""NEXUS - AI tool framework automated tests."""

import asyncio
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import BaseModel, ValidationError

from app.tools.catalog import build_tool_registry
from app.tools.exceptions import (
    DuplicateToolError,
    ToolNotFoundError,
    ToolValidationError,
)
from app.tools.executor import ToolExecutionEngine
from app.tools.finance.calculator import (
    FinancialCalculatorInput,
    FinancialCalculatorOutput,
    FinancialCalculatorTool,
)
from app.tools.registry import ToolRegistry
from app.tools.schemas import (
    ToolCall,
    ToolCategory,
    ToolDefinition,
    ToolExecutionStatus,
    ToolRiskLevel,
)


@pytest.fixture
def calculator():
    return FinancialCalculatorTool()


@pytest.fixture
def registry():
    return build_tool_registry()


@pytest.fixture
def engine(registry):
    return ToolExecutionEngine(
        registry=registry,
        allowed_tools=frozenset({"financial_calculator"}),
    )


@pytest.fixture
def arguments():
    return {
        "revenue": "850000",
        "expenses": "595000",
        "currency": "AED",
    }


def make_call(arguments):
    return ToolCall(
        tool_name="financial_calculator",
        arguments=arguments,
    )


def execute(engine, arguments):
    return asyncio.run(engine.execute(make_call(arguments)))


def test_registry_creation():
    assert len(ToolRegistry()) == 0


def test_builtin_registry(registry):
    assert len(registry) >= 1
    assert registry.is_registered("financial_calculator")


def test_registry_retrieval(registry):
    tool = registry.get("financial_calculator")

    assert isinstance(tool, FinancialCalculatorTool)


def test_duplicate_registration(registry, calculator):
    with pytest.raises(DuplicateToolError):
        registry.register(calculator)


def test_unknown_tool(registry):
    with pytest.raises(ToolNotFoundError):
        registry.get("unknown_tool")


def test_invalid_registration(registry):
    with pytest.raises(TypeError):
        registry.register("invalid_tool")


def test_unregister_tool(registry):
    registry.unregister("financial_calculator")

    assert not registry.is_registered("financial_calculator")


def test_unregister_unknown_tool(registry):
    with pytest.raises(ToolNotFoundError):
        registry.unregister("unknown_tool")


def test_category_filter(registry):
    tools = registry.list_tools(category=ToolCategory.FINANCE)

    assert any(tool.name == "financial_calculator" for tool in tools)

    assert all(tool.category == ToolCategory.FINANCE for tool in tools)


def test_registry_isolation():
    first = build_tool_registry()
    second = build_tool_registry()

    first.unregister("financial_calculator")

    assert second.is_registered("financial_calculator")


def test_tool_metadata(calculator):
    definition = calculator.definition

    assert definition.name == "financial_calculator"
    assert definition.category == ToolCategory.FINANCE
    assert definition.read_only is True
    assert definition.enabled is True
    assert definition.requires_approval is False
    assert definition.risk_level == ToolRiskLevel.LOW


def test_tool_metadata_immutable(calculator):
    with pytest.raises(ValidationError):
        calculator.definition.name = "changed"


def test_tool_input_schema(calculator):
    assert calculator.input_schema is FinancialCalculatorInput


def test_tool_output_schema(calculator):
    assert calculator.output_schema is FinancialCalculatorOutput


def test_function_schema(calculator):
    schema = calculator.to_function_schema()

    assert schema["type"] == "function"

    function = schema["function"]

    assert function["name"] == "financial_calculator"
    assert "revenue" in function["parameters"]["properties"]
    assert "expenses" in function["parameters"]["properties"]


def test_registry_function_schemas(registry):
    schemas = registry.function_schemas()

    assert any(item["function"]["name"] == "financial_calculator" for item in schemas)


def test_valid_input(calculator, arguments):
    validated = calculator.validate_input(arguments)

    assert isinstance(validated, FinancialCalculatorInput)


def test_invalid_input(calculator):
    with pytest.raises(ToolValidationError):
        calculator.validate_input({})


def test_invalid_output(calculator):
    with pytest.raises(ToolValidationError):
        calculator.validate_output({})


def test_successful_execution(engine, arguments):
    result = execute(engine, arguments)

    assert result.status == ToolExecutionStatus.COMPLETED
    assert result.output is not None
    assert result.error_message is None
    assert result.completed_at is not None
    assert result.latency_ms >= 0


def test_call_id_preserved(engine, arguments):
    call = make_call(arguments)

    result = asyncio.run(engine.execute(call))

    assert result.call_id == call.call_id


def test_financial_profit(engine, arguments):
    result = execute(engine, arguments)

    assert result.output["profit"] == "255000.00"


def test_financial_margin(engine, arguments):
    result = execute(engine, arguments)

    assert result.output["profit_margin_percentage"] == "30.00"


def test_profitable_status(engine, arguments):
    result = execute(engine, arguments)

    assert result.output["financial_status"] == "profitable"


def test_loss_status(engine):
    result = execute(
        engine,
        {
            "revenue": "100000",
            "expenses": "150000",
        },
    )

    assert result.output["profit"] == "-50000.00"
    assert result.output["financial_status"] == "loss"
    assert result.output["profit_margin_percentage"] == "-50.00"


def test_break_even(engine):
    result = execute(
        engine,
        {
            "revenue": "100000",
            "expenses": "100000",
        },
    )

    assert result.output["profit"] == "0.00"
    assert result.output["financial_status"] == "break_even"


def test_zero_revenue(engine):
    result = execute(
        engine,
        {
            "revenue": "0",
            "expenses": "1000",
        },
    )

    assert result.output["profit"] == "-1000.00"
    assert result.output["profit_margin_percentage"] is None


def test_zero_expenses(engine):
    result = execute(
        engine,
        {
            "revenue": "1000",
            "expenses": "0",
        },
    )

    assert result.output["profit_margin_percentage"] == "100.00"


def test_decimal_accuracy(engine):
    result = execute(
        engine,
        {
            "revenue": "100.10",
            "expenses": "50.05",
        },
    )

    assert result.output["profit"] == "50.05"
    assert result.output["profit_margin_percentage"] == "50.00"


def test_default_currency(engine):
    result = execute(
        engine,
        {
            "revenue": "1000",
            "expenses": "500",
        },
    )

    assert result.output["currency"] == "AED"


@pytest.mark.parametrize(
    "currency",
    ["USD", "EUR", "INR", "GBP", "AED"],
)
def test_supported_currency(engine, arguments, currency):
    arguments["currency"] = currency

    result = execute(engine, arguments)

    assert result.status == ToolExecutionStatus.COMPLETED
    assert result.output["currency"] == currency


@pytest.mark.parametrize(
    "invalid_value",
    [
        "-1",
        "ABC",
        "NaN",
        "Infinity",
        "0.001",
        "1000000000000",
        "",
        None,
    ],
)
def test_invalid_revenue(engine, arguments, invalid_value):
    arguments["revenue"] = invalid_value

    result = execute(engine, arguments)

    assert result.status == ToolExecutionStatus.FAILED
    assert result.output is None


@pytest.mark.parametrize(
    "currency",
    ["", "AE", "AEDX", "123", "$$$", "aed"],
)
def test_invalid_currency(engine, arguments, currency):
    arguments["currency"] = currency

    result = execute(engine, arguments)

    assert result.status == ToolExecutionStatus.FAILED


def test_extra_arguments(engine, arguments):
    arguments["unexpected"] = "invalid"

    result = execute(engine, arguments)

    assert result.status == ToolExecutionStatus.FAILED


def test_permission_denied(registry, arguments):
    restricted = ToolExecutionEngine(
        registry=registry,
        allowed_tools=frozenset(),
    )

    result = execute(restricted, arguments)

    assert result.status == ToolExecutionStatus.REJECTED
    assert result.output is None
    assert "permission" in result.error_message.lower()


def test_default_deny_policy(registry, arguments):
    restricted = ToolExecutionEngine(registry)

    result = execute(restricted, arguments)

    assert result.status == ToolExecutionStatus.REJECTED


def test_unregistered_tool_execution(engine):
    call = ToolCall(
        tool_name="unknown_tool",
        arguments={},
    )

    result = asyncio.run(engine.execute(call))

    assert result.status == ToolExecutionStatus.REJECTED


def test_permission_denial_prevents_execution(
    registry,
    arguments,
):
    restricted = ToolExecutionEngine(registry)

    with patch.object(
        FinancialCalculatorTool,
        "execute",
        new_callable=AsyncMock,
    ) as mock_execute:
        result = execute(restricted, arguments)

    assert result.status == ToolExecutionStatus.REJECTED

    mock_execute.assert_not_awaited()


class ConfigurableTool(FinancialCalculatorTool):
    """Tool implementation for testing execution policies."""

    def __init__(self, **changes):
        self.changes = changes

    @property
    def definition(self) -> ToolDefinition:
        return super().definition.model_copy(update=self.changes)


def configured_engine(**changes):
    registry = ToolRegistry()

    registry.register(ConfigurableTool(**changes))

    return ToolExecutionEngine(
        registry=registry,
        allowed_tools=frozenset({"financial_calculator"}),
    )


def test_disabled_tool(arguments):
    engine = configured_engine(enabled=False)

    result = execute(engine, arguments)

    assert result.status == ToolExecutionStatus.REJECTED


def test_disabled_tool_hidden():
    engine = configured_engine(enabled=False)

    assert engine.registry.list_tools() == []
    assert engine.registry.function_schemas() == []

    assert len(engine.registry.list_tools(enabled_only=False)) == 1


@pytest.mark.parametrize(
    "risk",
    [ToolRiskLevel.HIGH, ToolRiskLevel.CRITICAL],
)
def test_high_risk_approval(arguments, risk):
    engine = configured_engine(risk_level=risk)

    result = execute(engine, arguments)

    assert result.status == ToolExecutionStatus.AWAITING_APPROVAL
    assert result.completed_at is None
    assert result.output is None


def test_explicit_approval_requirement(arguments):
    engine = configured_engine(requires_approval=True)

    result = execute(engine, arguments)

    assert result.status == ToolExecutionStatus.AWAITING_APPROVAL


def test_write_operation_requires_approval(arguments):
    engine = configured_engine(read_only=False)

    result = execute(engine, arguments)

    assert result.status == ToolExecutionStatus.AWAITING_APPROVAL


def test_approval_prevents_execution(arguments):
    engine = configured_engine(requires_approval=True)

    with patch.object(
        ConfigurableTool,
        "execute",
        new_callable=AsyncMock,
    ) as mock_execute:
        result = execute(engine, arguments)

    assert result.status == ToolExecutionStatus.AWAITING_APPROVAL

    mock_execute.assert_not_awaited()


def test_tool_timeout(arguments):
    engine = configured_engine(timeout_seconds=1)

    async def slow_execution(
        self,
        arguments: BaseModel,
    ) -> dict[str, Any]:
        await asyncio.sleep(5)
        return {}

    with patch.object(
        ConfigurableTool,
        "execute",
        slow_execution,
    ):
        result = execute(engine, arguments)

    assert result.status == ToolExecutionStatus.TIMEOUT
    assert result.output is None
    assert result.completed_at is not None


def test_unexpected_execution_error(engine, arguments):
    with patch.object(
        FinancialCalculatorTool,
        "execute",
        new_callable=AsyncMock,
        side_effect=RuntimeError("Sensitive internal information"),
    ):
        result = execute(engine, arguments)

    assert result.status == ToolExecutionStatus.FAILED
    assert "Sensitive" not in result.error_message
    assert result.output is None


def test_invalid_tool_output(engine, arguments):
    with patch.object(
        FinancialCalculatorTool,
        "execute",
        new_callable=AsyncMock,
        return_value={"incorrect": "output"},
    ):
        result = execute(engine, arguments)

    assert result.status == ToolExecutionStatus.FAILED
    assert result.output is None


@pytest.mark.parametrize(
    "name",
    [
        "",
        "InvalidTool",
        "invalid tool",
        "123tool",
        "tool-name",
        "tool.name",
        "_invalid",
    ],
)
def test_invalid_tool_names(name):
    with pytest.raises(ValidationError):
        ToolCall(tool_name=name)


@pytest.mark.parametrize(
    "timeout",
    [0, -1, 301],
)
def test_invalid_timeout_configuration(timeout):
    with pytest.raises(ValidationError):
        ToolDefinition(
            name="example_tool",
            description="Example tool",
            category=ToolCategory.GENERAL,
            timeout_seconds=timeout,
        )
