"""NEXUS - CSV analyzer automated tests."""

import asyncio
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.tools.analytics.csv_analyzer import (
    CSVAnalyzerInput,
    CSVAnalyzerOutput,
    CSVAnalyzerTool,
)
from app.tools.catalog import build_tool_registry
from app.tools.exceptions import ToolValidationError
from app.tools.executor import ToolExecutionEngine
from app.tools.schemas import (
    ToolCall,
    ToolCategory,
    ToolExecutionStatus,
    ToolRiskLevel,
)

SAMPLE_CSV = """Company,Country,Revenue,Expenses,Employees
Alpha,UAE,500000,350000,50
Beta,India,300000,220000,30
Gamma,UAE,750000,450000,80
Delta,UK,400000,,45
Alpha,UAE,500000,350000,50
Epsilon,USA,900000,600000,100"""


@pytest.fixture
def tool():
    return CSVAnalyzerTool()


@pytest.fixture
def engine():
    return ToolExecutionEngine(
        registry=build_tool_registry(),
        allowed_tools=frozenset({"csv_analyzer"}),
    )


def analyse(content, delimiter=","):
    data = CSVAnalyzerInput(
        csv_content=content,
        delimiter=delimiter,
    )

    return CSVAnalyzerTool._analyse(data)


def get_column(result, name):
    return next(column for column in result["columns"] if column["column_name"] == name)


def test_tool_registration():
    registry = build_tool_registry()

    assert registry.is_registered("csv_analyzer")


def test_tool_metadata(tool):
    definition = tool.definition

    assert definition.name == "csv_analyzer"
    assert definition.category == ToolCategory.ANALYTICS
    assert definition.risk_level == ToolRiskLevel.LOW
    assert definition.read_only is True
    assert definition.enabled is True
    assert definition.requires_approval is False


def test_input_schema(tool):
    assert tool.input_schema is CSVAnalyzerInput


def test_output_schema(tool):
    assert tool.output_schema is CSVAnalyzerOutput


def test_function_schema(tool):
    schema = tool.to_function_schema()

    assert schema["function"]["name"] == "csv_analyzer"

    properties = schema["function"]["parameters"]["properties"]

    assert "csv_content" in properties
    assert "delimiter" in properties


def test_total_rows():
    result = analyse(SAMPLE_CSV)

    assert result["total_rows"] == 6


def test_total_columns():
    result = analyse(SAMPLE_CSV)

    assert result["total_columns"] == 5


def test_total_cells():
    result = analyse(SAMPLE_CSV)

    assert result["total_cells"] == 30


def test_duplicate_detection():
    result = analyse(SAMPLE_CSV)

    assert result["duplicate_rows"] == 1
    assert result["unique_rows"] == 5


def test_missing_values():
    result = analyse(SAMPLE_CSV)

    assert result["missing_cells"] == 1
    assert result["missing_percentage"] == 3.33


def test_data_completeness():
    result = analyse(SAMPLE_CSV)

    assert result["completeness_percentage"] == 96.67


def test_column_classification():
    result = analyse(SAMPLE_CSV)

    assert result["numerical_columns"] == 3
    assert result["categorical_columns"] == 2
    assert result["empty_columns"] == 0


def test_revenue_total():
    result = analyse(SAMPLE_CSV)

    column = get_column(result, "Revenue")

    assert Decimal(column["total"]) == Decimal("3350000")


def test_revenue_average():
    result = analyse(SAMPLE_CSV)

    column = get_column(result, "Revenue")

    assert Decimal(column["average"]) == Decimal("558333.3333")


def test_revenue_minimum():
    result = analyse(SAMPLE_CSV)

    column = get_column(result, "Revenue")

    assert column["minimum"] == "300000"


def test_revenue_maximum():
    result = analyse(SAMPLE_CSV)

    column = get_column(result, "Revenue")

    assert column["maximum"] == "900000"


def test_expense_missing_values():
    result = analyse(SAMPLE_CSV)

    column = get_column(result, "Expenses")

    assert column["missing_values"] == 1


def test_expense_total():
    result = analyse(SAMPLE_CSV)

    column = get_column(result, "Expenses")

    assert Decimal(column["total"]) == Decimal("1970000")


def test_employee_total():
    result = analyse(SAMPLE_CSV)

    column = get_column(result, "Employees")

    assert Decimal(column["total"]) == Decimal("355")


def test_most_common_country():
    result = analyse(SAMPLE_CSV)

    column = get_column(result, "Country")

    assert column["most_common_value"] == "UAE"


def test_unique_companies():
    result = analyse(SAMPLE_CSV)

    column = get_column(result, "Company")

    assert column["unique_values"] == 5


def test_decimal_accuracy():
    result = analyse("Amount\n0.1\n0.2\n0.3")

    column = get_column(result, "Amount")

    assert Decimal(column["total"]) == Decimal("0.6")
    assert Decimal(column["average"]) == Decimal("0.2")


def test_negative_numbers():
    result = analyse("Profit\n100\n-50\n-25")

    column = get_column(result, "Profit")

    assert column["data_type"] == "numerical"
    assert Decimal(column["total"]) == Decimal("25")
    assert column["minimum"] == "-50"


def test_zero_values():
    result = analyse("Amount\n0\n0\n0")

    column = get_column(result, "Amount")

    assert Decimal(column["total"]) == Decimal("0")
    assert column["missing_values"] == 0


def test_empty_column():
    result = analyse("Name,Salary\nAlpha,\nBeta,")

    column = get_column(result, "Salary")

    assert column["data_type"] == "empty"
    assert column["missing_values"] == 2
    assert result["empty_columns"] == 1


def test_mixed_data_column():
    result = analyse("Value\n100\nUnknown\n200")

    column = get_column(result, "Value")

    assert column["data_type"] == "categorical"


def test_single_record():
    result = analyse("Name,Revenue\nAlpha,500")

    assert result["total_rows"] == 1
    assert result["duplicate_rows"] == 0
    assert result["completeness_percentage"] == 100


def test_blank_lines():
    result = analyse("Name,Revenue\nAlpha,100\n\nBeta,200\n")

    assert result["total_rows"] == 2


def test_whitespace_cleanup():
    result = analyse(" Name , Revenue \n Alpha , 100 ")

    column = get_column(result, "Revenue")

    assert column["total"] == "100"


def test_utf8_bom():
    result = analyse("\ufeffName,Revenue\nAlpha,100")

    assert result["columns"][0]["column_name"] == "Name"


def test_quoted_commas():
    result = analyse('Company,Revenue\n"Alpha, LLC",500')

    column = get_column(result, "Company")

    assert column["most_common_value"] == "Alpha, LLC"


def test_multiline_quoted_field():
    result = analyse('Name,Notes\nAlpha,"First line\nSecond line"')

    assert result["total_rows"] == 1


@pytest.mark.parametrize("delimiter", [",", ";", "|", "\t"])
def test_supported_delimiters(delimiter):
    content = f"Name{delimiter}Amount\nAlpha{delimiter}100\nBeta{delimiter}200"

    result = analyse(content, delimiter)

    assert result["total_rows"] == 2
    assert result["total_columns"] == 2


@pytest.mark.parametrize("delimiter", ["#", ":", "!", "", "||"])
def test_invalid_delimiters(delimiter):
    with pytest.raises(ValidationError):
        CSVAnalyzerInput(
            csv_content=SAMPLE_CSV,
            delimiter=delimiter,
        )


@pytest.mark.parametrize(
    "content",
    [
        "   ",
        "\n\n",
        "Name,Revenue",
        "Name,Name\nAlpha,100",
        "Name,\nAlpha,100",
        "Name,Revenue\nAlpha",
        "Name,Revenue\nAlpha,100,500",
        'Name,Revenue\n"Alpha,100',
        "Name,Revenue\nAlpha,\x00",
    ],
)
def test_invalid_csv_content(content):
    with pytest.raises(ToolValidationError):
        analyse(content)


def test_empty_input():
    with pytest.raises(ValidationError):
        CSVAnalyzerInput(csv_content="")


def test_oversized_input():
    with pytest.raises(ValidationError):
        CSVAnalyzerInput(csv_content="A" * 2_000_001)


def test_maximum_column_limit():
    headers = ",".join(f"column_{index}" for index in range(101))

    with pytest.raises(ToolValidationError):
        analyse(headers + "\n1")


def test_maximum_row_limit():
    content = "Amount\n" + "100\n" * 10001

    with pytest.raises(ToolValidationError):
        analyse(content)


def test_maximum_cell_limit():
    headers = ",".join(f"column_{index}" for index in range(100))

    row = ",".join(["1"] * 100)

    content = headers + "\n" + (row + "\n") * 2001

    with pytest.raises(ToolValidationError):
        analyse(content)


def test_maximum_cell_length():
    content = "Name\n" + "A" * 10001

    with pytest.raises(ToolValidationError):
        analyse(content)


def test_maximum_header_length():
    content = "A" * 201 + "\n100"

    with pytest.raises(ToolValidationError):
        analyse(content)


def test_extra_arguments():
    with pytest.raises(ValidationError):
        CSVAnalyzerInput(
            csv_content=SAMPLE_CSV,
            unexpected=True,
        )


def test_execution_engine(engine):
    call = ToolCall(
        tool_name="csv_analyzer",
        arguments={"csv_content": SAMPLE_CSV},
    )

    result = asyncio.run(engine.execute(call))

    assert result.status == ToolExecutionStatus.COMPLETED
    assert result.output["total_rows"] == 6
    assert result.output["duplicate_rows"] == 1
    assert result.error_message is None


def test_execution_metadata(engine):
    call = ToolCall(
        tool_name="csv_analyzer",
        arguments={"csv_content": SAMPLE_CSV},
    )

    result = asyncio.run(engine.execute(call))

    assert result.call_id == call.call_id
    assert result.latency_ms >= 0
    assert result.completed_at is not None


def test_permission_denied():
    engine = ToolExecutionEngine(
        registry=build_tool_registry(),
        allowed_tools=frozenset(),
    )

    call = ToolCall(
        tool_name="csv_analyzer",
        arguments={"csv_content": SAMPLE_CSV},
    )

    result = asyncio.run(engine.execute(call))

    assert result.status == ToolExecutionStatus.REJECTED
    assert result.output is None


def test_invalid_csv_execution(engine):
    call = ToolCall(
        tool_name="csv_analyzer",
        arguments={"csv_content": "Name,Revenue\nAlpha"},
    )

    result = asyncio.run(engine.execute(call))

    assert result.status == ToolExecutionStatus.FAILED
    assert result.output is None


def test_formula_text_is_not_executed():
    result = analyse("Value\n=1+1\n=SUM(A1:A2)")

    column = get_column(result, "Value")

    assert column["data_type"] == "categorical"
    assert column["most_common_value"] == "=1+1"


def test_output_schema_validation():
    result = analyse(SAMPLE_CSV)

    validated = CSVAnalyzerOutput.model_validate(result)

    assert validated.total_rows == 6
    assert validated.total_columns == 5
