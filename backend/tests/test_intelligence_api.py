"""NEXUS - Business intelligence API tests."""

from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.main import app
from app.services.financial_intelligence import FinancialIntelligenceService

URL = "/api/v1/intelligence"


@pytest.fixture
def client(
    _business_identity,
):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def metrics(client):
    response = client.get(f"{URL}/financial")

    assert response.status_code == 200

    return response.json()


@pytest.mark.parametrize(
    "endpoint",
    ["financial", "alerts", "kpis"],
)
def test_endpoint_availability(client, endpoint):
    response = client.get(f"{URL}/{endpoint}")

    assert response.status_code == 200


@pytest.mark.parametrize(
    "endpoint",
    ["financial", "alerts", "kpis"],
)
def test_cache_control(client, endpoint):
    response = client.get(f"{URL}/{endpoint}")

    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "endpoint",
    ["financial", "alerts", "kpis"],
)
def test_http_methods(client, endpoint):
    response = client.post(f"{URL}/{endpoint}")

    assert response.status_code == 405


@pytest.mark.parametrize(
    "field",
    [
        "total_invoices",
        "unique_suppliers",
        "approved_invoices",
        "pending_invoices",
        "rejected_invoices",
        "high_risk_invoices",
        "critical_risk_invoices",
        "arithmetic_failures",
        "amount_anomalies",
    ],
)
def test_non_negative_metrics(metrics, field):
    assert metrics[field] >= 0


@pytest.mark.parametrize(
    "field",
    [
        "approval_rate",
        "rejection_rate",
        "pending_rate",
        "high_risk_rate",
    ],
)
def test_percentage_bounds(metrics, field):
    assert Decimal(str(metrics[field])) >= 0
    assert Decimal(str(metrics[field])) <= 100


def test_invoice_status_consistency(metrics):
    assert metrics["total_invoices"] == (
        metrics["approved_invoices"]
        + metrics["pending_invoices"]
        + metrics["rejected_invoices"]
    )


def test_supplier_count(metrics):
    assert metrics["unique_suppliers"] <= metrics["total_invoices"]


def test_risk_count(metrics):
    assert (
        metrics["high_risk_invoices"] + metrics["critical_risk_invoices"]
    ) <= metrics["total_invoices"]


def test_currency_consistency(metrics):
    count = sum(item["total_invoices"] for item in metrics["currencies"])

    assert count == metrics["total_invoices"]


def test_unique_currencies(metrics):
    currencies = [item["currency"] for item in metrics["currencies"]]

    assert len(currencies) == len(set(currencies))


@pytest.mark.parametrize(
    "field",
    [
        "approved_expenditure",
        "pending_amount",
        "rejected_amount",
        "approved_vat",
        "average_approved_invoice",
        "largest_approved_invoice",
    ],
)
def test_financial_amounts(metrics, field):
    for currency in metrics["currencies"]:
        assert Decimal(str(currency[field])) >= 0


def test_average_invoice_consistency(metrics):
    for currency in metrics["currencies"]:
        average = Decimal(str(currency["average_approved_invoice"]))
        largest = Decimal(str(currency["largest_approved_invoice"]))

        assert average <= largest


def test_status_percentage_total(metrics):
    total = (
        Decimal(str(metrics["approval_rate"]))
        + Decimal(str(metrics["pending_rate"]))
        + Decimal(str(metrics["rejection_rate"]))
    )

    if metrics["total_invoices"]:
        assert abs(total - Decimal("100")) <= Decimal("0.02")
    else:
        assert total == 0


def test_alert_count(client):
    data = client.get(f"{URL}/alerts").json()

    assert data["total_alerts"] == len(data["alerts"])


def test_alert_structure(client):
    data = client.get(f"{URL}/alerts").json()

    assert isinstance(data["alerts"], list)

    assert all(isinstance(alert, str) and alert.strip() for alert in data["alerts"])


def test_kpi_consistency(client, metrics):
    data = client.get(f"{URL}/kpis").json()

    assert data["total_invoices"] == metrics["total_invoices"]
    assert data["approved"] == metrics["approved_invoices"]
    assert data["pending"] == metrics["pending_invoices"]
    assert data["rejected"] == metrics["rejected_invoices"]


@pytest.mark.parametrize(
    ("value", "total", "expected"),
    [
        (0, 0, "0.00"),
        (0, 100, "0.00"),
        (1, 2, "50.00"),
        (1, 3, "33.33"),
        (2, 3, "66.67"),
        (100, 100, "100.00"),
        (25, 100, "25.00"),
    ],
)
def test_percentage_calculation(value, total, expected):
    result = FinancialIntelligenceService.percentage(value, total)

    assert result == Decimal(expected)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, "0.00"),
        (0, "0.00"),
        (100, "100.00"),
        ("125.555", "125.56"),
        ("999.994", "999.99"),
    ],
)
def test_money_precision(value, expected):
    result = FinancialIntelligenceService.money(value)

    assert result == Decimal(expected)


@pytest.mark.parametrize(
    "endpoint",
    ["financial", "alerts", "kpis"],
)
def test_database_failure(client, endpoint):
    with patch(
        "app.api.v1.intelligence.FinancialIntelligenceService.generate_metrics",
        side_effect=SQLAlchemyError("Database unavailable"),
    ):
        response = client.get(f"{URL}/{endpoint}")

    assert response.status_code == 503


def test_openapi_registration(client):
    paths = client.get("/openapi.json").json()["paths"]

    for endpoint in ["financial", "alerts", "kpis"]:
        assert f"{URL}/{endpoint}" in paths
