"""NEXUS - Excel analyzer automated tests."""

import asyncio
import base64
import io
from datetime import datetime
from decimal import Decimal

import pytest
from openpyxl import Workbook
from pydantic import ValidationError

from app.tools.analytics.excel_analyzer import (
    ExcelAnalyzerInput,
    ExcelAnalyzerOutput,
    ExcelAnalyzerTool,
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


def encode_workbook(workbook):
    buffer = io.BytesIO()
    workbook.save(buffer)
    workbook.close()

    return base64.b64encode(buffer.getvalue()).decode("ascii")


def create_workbook(rows):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Sales"

    for row in rows:
        sheet.append(row)

    return encode_workbook(workbook)


def analyse(content, sheet_name=None):
    data = ExcelAnalyzerInput(
        file_content=content,
        sheet_name=sheet_name,
    )

    return ExcelAnalyzerTool._analyse(data)


@pytest.fixture
def workbook_data():
    workbook = Workbook()

    sales = workbook.active
    sales.title = "Sales"

    sales.append(["Company", "Revenue", "Expenses"])
    sales.append(["Alpha", 500000, 350000])
    sales.append(["Beta", 300000, 220000])
    sales.append(["Gamma", 750000, None])
    sales.append(["Alpha", 500000, 350000])

    finance = workbook.create_sheet("Finance")

    finance.append(["Month", "Revenue", "Expenses"])
    finance.append(["January", 850000, 595000])
    finance.append(["February", 920000, 610000])
    finance.append(["March", 1050000, 700000])

    return encode_workbook(workbook)


@pytest.fixture
def tool():
    return ExcelAnalyzerTool()


def test_registration():
    registry = build_tool_registry()

    assert registry.is_registered("excel_analyzer")


def test_metadata(tool):
    definition = tool.definition

    assert definition.name == "excel_analyzer"
    assert definition.category == ToolCategory.ANALYTICS
    assert definition.risk_level == ToolRiskLevel.LOW
    assert definition.read_only is True
    assert definition.enabled is True


def test_input_schema(tool):
    assert tool.input_schema is ExcelAnalyzerInput


def test_output_schema(tool):
    assert tool.output_schema is ExcelAnalyzerOutput


def test_function_schema(tool):
    schema = tool.to_function_schema()

    assert schema["function"]["name"] == "excel_analyzer"


def test_workbook_type(workbook_data):
    result = analyse(workbook_data)

    assert result["workbook_type"] == "xlsx"


def test_default_sheet(workbook_data):
    result = analyse(workbook_data)

    assert result["sheet_name"] == "Sales"


def test_sheet_count(workbook_data):
    result = analyse(workbook_data)

    assert result["total_sheets"] == 2


def test_available_sheets(workbook_data):
    result = analyse(workbook_data)

    assert result["available_sheets"] == ["Sales", "Finance"]


def test_sheet_selection(workbook_data):
    result = analyse(workbook_data, "Finance")

    assert result["sheet_name"] == "Finance"


def test_invalid_sheet(workbook_data):
    with pytest.raises(ToolValidationError):
        analyse(workbook_data, "Unknown")


def test_sales_rows(workbook_data):
    result = analyse(workbook_data)

    assert result["analysis"]["total_rows"] == 4


def test_sales_columns(workbook_data):
    result = analyse(workbook_data)

    assert result["analysis"]["total_columns"] == 3


def test_missing_values(workbook_data):
    result = analyse(workbook_data)

    assert result["analysis"]["missing_cells"] == 1


def test_duplicate_records(workbook_data):
    result = analyse(workbook_data)

    assert result["analysis"]["duplicate_rows"] == 1


def test_unique_records(workbook_data):
    result = analyse(workbook_data)

    assert result["analysis"]["unique_rows"] == 3


def test_finance_rows(workbook_data):
    result = analyse(workbook_data, "Finance")

    assert result["analysis"]["total_rows"] == 3


def test_finance_completeness(workbook_data):
    result = analyse(workbook_data, "Finance")

    assert result["analysis"]["completeness_percentage"] == 100


def test_finance_revenue(workbook_data):
    result = analyse(workbook_data, "Finance")

    column = result["analysis"]["columns"][1]

    assert Decimal(column["total"]) == Decimal("2820000")


def test_finance_expenses(workbook_data):
    result = analyse(workbook_data, "Finance")

    column = result["analysis"]["columns"][2]

    assert Decimal(column["total"]) == Decimal("1905000")


def test_finance_profit(workbook_data):
    result = analyse(workbook_data, "Finance")

    columns = result["analysis"]["columns"]

    revenue = Decimal(columns[1]["total"])
    expenses = Decimal(columns[2]["total"])

    assert revenue - expenses == Decimal("915000")


def test_file_size(workbook_data):
    result = analyse(workbook_data)

    assert result["file_size_bytes"] > 0


def test_output_validation(workbook_data):
    result = analyse(workbook_data)

    validated = ExcelAnalyzerOutput.model_validate(result)

    assert validated.total_sheets == 2


@pytest.mark.parametrize(
    "content",
    [
        "invalid-base64!!!",
        "###",
        "YWJj",
        "VGVzdA==",
    ],
)
def test_invalid_workbook(content):
    with pytest.raises(ToolValidationError):
        analyse(content)


def test_empty_content():
    with pytest.raises(ValidationError):
        ExcelAnalyzerInput(file_content="")


def test_oversized_content():
    with pytest.raises(ValidationError):
        ExcelAnalyzerInput(file_content="A" * 7000001)


def test_empty_workbook():
    content = create_workbook([])

    with pytest.raises(ToolValidationError):
        analyse(content)


def test_header_only():
    content = create_workbook([["Company", "Revenue"]])

    with pytest.raises(ToolValidationError):
        analyse(content)


def test_formula_rejection():
    content = create_workbook([["Amount"], ["=SUM(100,200)"]])

    with pytest.raises(ToolValidationError):
        analyse(content)


def test_error_cell_rejection():
    content = create_workbook([["Amount"], ["#DIV/0!"]])

    with pytest.raises(ToolValidationError):
        analyse(content)


def test_duplicate_headers():
    content = create_workbook([["Revenue", "Revenue"], [100, 200]])

    with pytest.raises(ToolValidationError):
        analyse(content)


def test_column_limit():
    content = create_workbook(
        [
            [f"Column{i}" for i in range(101)],
            list(range(101)),
        ]
    )

    with pytest.raises(ToolValidationError):
        analyse(content)


def test_sheet_limit():
    workbook = Workbook()

    for index in range(25):
        workbook.create_sheet(f"Sheet_{index}")

    content = encode_workbook(workbook)

    with pytest.raises(ToolValidationError):
        analyse(content)


def test_cell_length_limit():
    content = create_workbook([["Name"], ["A" * 10001]])

    with pytest.raises(ToolValidationError):
        analyse(content)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, ""),
        (True, "True"),
        (False, "False"),
        (100, "100"),
        (12.5, "12.5"),
        ("  NEXUS  ", "NEXUS"),
        (datetime(2026, 12, 19), "2026-12-19T00:00:00"),
    ],
)
def test_value_normalisation(value, expected):
    assert ExcelAnalyzerTool._normalise_value(value) == expected


def test_execution_engine(workbook_data):
    engine = ToolExecutionEngine(
        registry=build_tool_registry(),
        allowed_tools=frozenset({"excel_analyzer"}),
    )

    call = ToolCall(
        tool_name="excel_analyzer",
        arguments={
            "file_content": workbook_data,
            "sheet_name": "Finance",
        },
    )

    result = asyncio.run(engine.execute(call))

    assert result.status == ToolExecutionStatus.COMPLETED
    assert result.output["sheet_name"] == "Finance"
    assert result.output["analysis"]["total_rows"] == 3


def test_permission_denied(workbook_data):
    engine = ToolExecutionEngine(
        registry=build_tool_registry(),
        allowed_tools=frozenset(),
    )

    call = ToolCall(
        tool_name="excel_analyzer",
        arguments={"file_content": workbook_data},
    )

    result = asyncio.run(engine.execute(call))

    assert result.status == ToolExecutionStatus.REJECTED
    assert result.output is None


def test_invalid_execution():
    engine = ToolExecutionEngine(
        registry=build_tool_registry(),
        allowed_tools=frozenset({"excel_analyzer"}),
    )

    call = ToolCall(
        tool_name="excel_analyzer",
        arguments={"file_content": "invalid!!!"},
    )

    result = asyncio.run(engine.execute(call))

    assert result.status == ToolExecutionStatus.FAILED
