"""NEXUS - Financial reporting API tests."""

from io import BytesIO
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy.exc import SQLAlchemyError

from app.main import app

URL = "/api/v1/reports/financial/excel"
FORMATS = "/api/v1/reports/formats"

MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture
def client(
    _business_identity,
):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def response(client):
    result = client.get(URL)

    assert result.status_code == 200

    return result


@pytest.fixture
def workbook(response):
    book = load_workbook(BytesIO(response.content))

    try:
        yield book
    finally:
        book.close()


def test_formats_endpoint(client):
    response = client.get(FORMATS)

    assert response.status_code == 200


def test_supported_format(client):
    data = client.get(FORMATS).json()

    assert "xlsx" in data["supported_formats"]


def test_available_reports(client):
    data = client.get(FORMATS).json()

    assert "financial" in data["available_reports"]


def test_chart_support(client):
    assert client.get(FORMATS).json()["charts_enabled"] is True


def test_currency_support(client):
    assert client.get(FORMATS).json()["multi_currency"] is True


def test_download_status(response):
    assert response.status_code == 200


def test_content_type(response):
    assert response.headers["content-type"] == MEDIA_TYPE


def test_download_filename(response):
    header = response.headers["content-disposition"]

    assert "attachment" in header
    assert "NEXUS_Financial_Report_" in header
    assert ".xlsx" in header


def test_cache_control(response):
    assert response.headers["cache-control"] == "no-store"


def test_content_security(response):
    assert response.headers["x-content-type-options"] == "nosniff"


def test_excel_signature(response):
    assert response.content.startswith(b"PK")


def test_excel_file_size(response):
    assert len(response.content) > 1000


def test_worksheet_count(workbook):
    assert len(workbook.sheetnames) == 6


@pytest.mark.parametrize(
    "sheet",
    [
        "Dashboard",
        "Invoice Register",
        "Supplier Analysis",
        "Risk Analysis",
        "Currency Summary",
        "Audit Exceptions",
    ],
)
def test_required_worksheets(workbook, sheet):
    assert sheet in workbook.sheetnames


def test_dashboard_title(workbook):
    assert workbook["Dashboard"]["A1"].value == ("NEXUS FINANCIAL DASHBOARD")


def test_invoice_count(workbook):
    dashboard = workbook["Dashboard"]
    register = workbook["Invoice Register"]

    assert dashboard["B3"].value == register.max_row - 1


def test_status_totals(workbook):
    sheet = workbook["Dashboard"]

    assert sheet["B3"].value == sum(sheet[f"B{row}"].value for row in (4, 5, 6))


def test_risk_totals(workbook):
    sheet = workbook["Risk Analysis"]

    total = sum(sheet[f"B{row}"].value for row in range(2, 6))

    assert total == workbook["Dashboard"]["B3"].value


def test_approval_rate(workbook):
    rate = workbook["Dashboard"]["B13"].value

    assert 0 <= rate <= 1


def test_dashboard_charts(workbook):
    assert len(workbook["Dashboard"]._charts) == 2


def test_frozen_headers(workbook):
    for sheet in workbook.worksheets:
        assert sheet.freeze_panes == "A2"


def test_invoice_register_columns(workbook):
    assert workbook["Invoice Register"].max_column == 13


def test_supplier_columns(workbook):
    assert workbook["Supplier Analysis"].max_column == 7


def test_database_failure(client):
    with patch(
        "app.api.v1.reports.FinancialReportService.generate",
        side_effect=SQLAlchemyError("Database unavailable"),
    ):
        response = client.get(URL)

    assert response.status_code == 503


@pytest.mark.parametrize(
    "error",
    [
        ValueError("Invalid workbook"),
        OSError("Generation failed"),
    ],
)
def test_generation_failure(client, error):
    with patch(
        "app.api.v1.reports.FinancialReportService.generate",
        side_effect=error,
    ):
        response = client.get(URL)

    assert response.status_code == 500


def test_empty_report(client):
    with patch(
        "app.api.v1.reports.FinancialReportService.generate",
        return_value=b"",
    ):
        response = client.get(URL)

    assert response.status_code == 500


def test_invalid_http_method(client):
    response = client.post(URL)

    assert response.status_code == 405


def test_openapi_registration(client):
    paths = client.get("/openapi.json").json()["paths"]

    assert URL in paths
    assert FORMATS in paths
    assert "get" in paths[URL]
