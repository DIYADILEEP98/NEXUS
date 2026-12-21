"""NEXUS - File upload API integration tests."""

import io
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.main import app
from app.tools.schemas import ToolExecutionStatus, ToolResult

BASE_URL = "/api/v1/files"

CSV_DATA = (
    b"Company,Revenue,Expenses\n"
    b"Alpha,500000,350000\n"
    b"Beta,300000,220000\n"
    b"Gamma,750000,450000\n"
)

EXCEL_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture
def client(
    _business_identity,
):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def excel_data():
    workbook = Workbook()

    sales = workbook.active
    sales.title = "Sales"

    sales.append(["Company", "Revenue", "Expenses"])
    sales.append(["Alpha", 500000, 350000])
    sales.append(["Beta", 300000, 220000])

    finance = workbook.create_sheet("Finance")

    finance.append(["Month", "Revenue", "Expenses"])
    finance.append(["January", 850000, 595000])
    finance.append(["February", 920000, 610000])
    finance.append(["March", 1050000, 700000])

    buffer = io.BytesIO()

    workbook.save(buffer)
    workbook.close()

    return buffer.getvalue()


def upload(
    client,
    filename,
    content,
    content_type="text/csv",
    data=None,
):
    return client.post(
        f"{BASE_URL}/analyze",
        files={
            "file": (
                filename,
                content,
                content_type,
            )
        },
        data=data or {},
    )


def test_supported_formats(client):
    response = client.get(f"{BASE_URL}/formats")

    assert response.status_code == 200

    formats = response.json()["formats"]

    assert len(formats) == 2


def test_csv_format_registered(client):
    response = client.get(f"{BASE_URL}/formats")

    formats = response.json()["formats"]

    assert any(item["extension"] == ".csv" for item in formats)


def test_excel_format_registered(client):
    response = client.get(f"{BASE_URL}/formats")

    formats = response.json()["formats"]

    assert any(item["extension"] == ".xlsx" for item in formats)


def test_csv_upload(client):
    response = upload(client, "sales.csv", CSV_DATA)

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "completed"
    assert data["filename"] == "sales.csv"
    assert data["file_type"] == "csv"
    assert data["tool_name"] == "csv_analyzer"


def test_csv_row_count(client):
    response = upload(client, "sales.csv", CSV_DATA)

    analysis = response.json()["analysis"]

    assert analysis["total_rows"] == 3
    assert analysis["total_columns"] == 3


def test_csv_completeness(client):
    response = upload(client, "sales.csv", CSV_DATA)

    analysis = response.json()["analysis"]

    assert analysis["completeness_percentage"] == 100
    assert analysis["missing_cells"] == 0


def test_csv_file_size(client):
    response = upload(client, "sales.csv", CSV_DATA)

    assert response.json()["file_size_bytes"] == len(CSV_DATA)


def test_csv_latency(client):
    response = upload(client, "sales.csv", CSV_DATA)

    assert response.json()["latency_ms"] >= 0


def test_csv_missing_values(client):
    content = b"Company,Revenue\nAlpha,100\nBeta,\n"

    response = upload(client, "missing.csv", content)

    assert response.status_code == 200
    assert response.json()["analysis"]["missing_cells"] == 1


def test_csv_duplicates(client):
    content = b"Name,Amount\nAlpha,100\nAlpha,100\n"

    response = upload(client, "duplicates.csv", content)

    assert response.status_code == 200
    assert response.json()["analysis"]["duplicate_rows"] == 1


@pytest.mark.parametrize("delimiter", [",", ";", "|", "\t"])
def test_csv_delimiters(client, delimiter):
    content = (
        f"Name{delimiter}Amount\nAlpha{delimiter}100\nBeta{delimiter}200\n"
    ).encode()

    response = upload(
        client,
        "data.csv",
        content,
        data={"delimiter": delimiter},
    )

    assert response.status_code == 200
    assert response.json()["analysis"]["total_columns"] == 2


def test_csv_utf8_bom(client):
    content = CSV_DATA.decode().encode("utf-8-sig")

    response = upload(client, "bom.csv", content)

    assert response.status_code == 200

    columns = response.json()["analysis"]["columns"]

    assert columns[0]["column_name"] == "Company"


def test_uppercase_extension(client):
    response = upload(client, "SALES.CSV", CSV_DATA)

    assert response.status_code == 200


def test_excel_upload(client, excel_data):
    response = upload(
        client,
        "business.xlsx",
        excel_data,
        EXCEL_TYPE,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["tool_name"] == "excel_analyzer"
    assert data["file_type"] == "xlsx"
    assert data["analysis"]["total_sheets"] == 2


def test_excel_default_sheet(client, excel_data):
    response = upload(
        client,
        "business.xlsx",
        excel_data,
        EXCEL_TYPE,
    )

    assert response.status_code == 200
    assert response.json()["analysis"]["sheet_name"] == "Sales"


def test_excel_selected_sheet(client, excel_data):
    response = upload(
        client,
        "business.xlsx",
        excel_data,
        EXCEL_TYPE,
        data={"sheet_name": "Finance"},
    )

    assert response.status_code == 200

    analysis = response.json()["analysis"]

    assert analysis["sheet_name"] == "Finance"
    assert analysis["analysis"]["total_rows"] == 3


def test_excel_invalid_sheet(client, excel_data):
    response = upload(
        client,
        "business.xlsx",
        excel_data,
        EXCEL_TYPE,
        data={"sheet_name": "Unknown"},
    )

    assert response.status_code == 422


def test_empty_csv(client):
    response = upload(client, "empty.csv", b"")

    assert response.status_code == 400


def test_empty_excel(client):
    response = upload(
        client,
        "empty.xlsx",
        b"",
        EXCEL_TYPE,
    )

    assert response.status_code == 400


@pytest.mark.parametrize(
    "filename",
    [
        "document.pdf",
        "image.png",
        "report.docx",
        "data.json",
        "archive.zip",
        "script.py",
        "report.xls",
        "report.xlsm",
        "data.txt",
        "file",
    ],
)
def test_unsupported_files(client, filename):
    response = upload(client, filename, b"example")

    assert response.status_code == 415


def test_invalid_utf8(client):
    response = upload(client, "invalid.csv", b"\xff\xfe\xfa")

    assert response.status_code == 400


def test_null_byte_rejection(client):
    response = upload(
        client,
        "invalid.csv",
        b"Name,Amount\nAlpha,\x00",
    )

    assert response.status_code == 400


def test_invalid_excel_signature(client):
    response = upload(
        client,
        "invalid.xlsx",
        CSV_DATA,
        EXCEL_TYPE,
    )

    assert response.status_code == 400


def test_corrupted_excel_archive(client):
    response = upload(
        client,
        "corrupted.xlsx",
        b"PK\x03\x04invalid",
        EXCEL_TYPE,
    )

    assert response.status_code == 422


def test_oversized_csv(client):
    response = upload(
        client,
        "large.csv",
        b"A" * 2_000_001,
    )

    assert response.status_code == 413


def test_oversized_excel(client):
    response = upload(
        client,
        "large.xlsx",
        b"A" * 5_000_001,
        EXCEL_TYPE,
    )

    assert response.status_code == 413


def test_missing_upload(client):
    response = client.post(f"{BASE_URL}/analyze")

    assert response.status_code == 422


def test_malformed_csv(client):
    content = b"Name,Amount\nAlpha,100,200\n"

    response = upload(client, "malformed.csv", content)

    assert response.status_code == 422


def test_duplicate_headers(client):
    content = b"Revenue,Revenue\n100,200\n"

    response = upload(client, "invalid.csv", content)

    assert response.status_code == 422


def test_header_only(client):
    response = upload(
        client,
        "header.csv",
        b"Name,Amount\n",
    )

    assert response.status_code == 422


def test_long_filename(client):
    response = upload(
        client,
        "A" * 256 + ".csv",
        CSV_DATA,
    )

    assert response.status_code == 400


def test_filename_normalisation(client):
    response = upload(
        client,
        "folder/subfolder/sales.csv",
        CSV_DATA,
    )

    assert response.status_code == 200
    assert response.json()["filename"] == "sales.csv"


def test_invalid_delimiter(client):
    response = upload(
        client,
        "sales.csv",
        CSV_DATA,
        data={"delimiter": "#"},
    )

    assert response.status_code == 422


def test_invalid_sheet_name_length(client, excel_data):
    response = upload(
        client,
        "business.xlsx",
        excel_data,
        EXCEL_TYPE,
        data={"sheet_name": "A" * 32},
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("tool_status", "expected_status"),
    [
        (ToolExecutionStatus.TIMEOUT, 504),
        (ToolExecutionStatus.REJECTED, 403),
        (ToolExecutionStatus.FAILED, 422),
        (ToolExecutionStatus.AWAITING_APPROVAL, 422),
    ],
)
def test_execution_error_handling(
    client,
    tool_status,
    expected_status,
):
    result = ToolResult(
        call_id=uuid4(),
        tool_name="csv_analyzer",
        status=tool_status,
        error_message="Internal processing details",
    )

    with patch(
        "app.api.v1.files.ToolExecutionEngine.execute",
        new_callable=AsyncMock,
        return_value=result,
    ):
        response = upload(client, "sales.csv", CSV_DATA)

    assert response.status_code == expected_status
    assert "Internal processing details" not in response.text


def test_unsupported_http_method(client):
    response = client.get(f"{BASE_URL}/analyze")

    assert response.status_code == 405


def test_response_content_type(client):
    response = upload(client, "sales.csv", CSV_DATA)

    assert "application/json" in response.headers["content-type"]


def test_openapi_registration(client):
    response = client.get("/openapi.json")

    paths = response.json()["paths"]

    assert f"{BASE_URL}/formats" in paths
    assert f"{BASE_URL}/analyze" in paths
    assert "post" in paths[f"{BASE_URL}/analyze"]
