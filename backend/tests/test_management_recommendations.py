"""NEXUS - Management recommendation tests."""

from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.main import app
from app.services.financial_intelligence import FinancialMetrics
from app.services.management_recommendations import (
    ManagementRecommendationService,
)

URL = "/api/v1/intelligence/recommendations"


def make_metrics(**changes):
    values = {
        "generated_at": datetime.now(UTC),
        "total_invoices": 100,
        "unique_suppliers": 10,
        "approved_invoices": 100,
        "pending_invoices": 0,
        "rejected_invoices": 0,
        "high_risk_invoices": 0,
        "critical_risk_invoices": 0,
        "arithmetic_failures": 0,
        "amount_anomalies": 0,
        "approval_rate": Decimal("100"),
        "rejection_rate": Decimal("0"),
        "pending_rate": Decimal("0"),
        "high_risk_rate": Decimal("0"),
        "currencies": [],
        "alerts": [],
    }

    values.update(changes)

    return FinancialMetrics(**values)


def generate(**changes):
    return ManagementRecommendationService.generate(make_metrics(**changes))


@pytest.fixture
def client(
    _business_identity,
):
    with TestClient(app) as test_client:
        yield test_client


def test_normal_operations():
    report = generate()

    assert report.overall_attention == "low"
    assert report.total_recommendations == 1


def test_human_review():
    assert generate().human_review_required is True


def test_empty_database():
    report = generate(
        total_invoices=0,
        approved_invoices=0,
        unique_suppliers=0,
        approval_rate=0,
    )

    assert report.overall_attention == "medium"


@pytest.mark.parametrize(
    ("field", "priority"),
    [
        ("critical_risk_invoices", "critical"),
        ("high_risk_invoices", "high"),
        ("arithmetic_failures", "critical"),
        ("amount_anomalies", "high"),
    ],
)
def test_risk_classification(field, priority):
    report = generate(**{field: 5})

    assert report.overall_attention == priority


@pytest.mark.parametrize("rate", [50, 60, 75, 90, 100])
def test_high_pending_rate(rate):
    report = generate(
        pending_rate=rate,
        pending_invoices=rate,
        approved_invoices=100 - rate,
        approval_rate=100 - rate,
    )

    assert report.overall_attention == "high"


@pytest.mark.parametrize("rate", [1, 10, 25, 49])
def test_moderate_pending_rate(rate):
    report = generate(
        pending_rate=rate,
        pending_invoices=rate,
        approved_invoices=100 - rate,
        approval_rate=100 - rate,
    )

    assert report.overall_attention == "medium"


@pytest.mark.parametrize("rate", [20, 30, 50, 100])
def test_rejection_threshold(rate):
    report = generate(
        rejection_rate=rate,
        rejected_invoices=rate,
        approved_invoices=100 - rate,
        approval_rate=100 - rate,
    )

    assert any(item.category == "Supplier quality" for item in report.recommendations)


def test_multiple_currencies():
    currencies = [
        {
            "currency": code,
            "total_invoices": 50,
            "approved_expenditure": 10000,
            "pending_amount": 0,
            "rejected_amount": 0,
            "approved_vat": 500,
            "average_approved_invoice": 200,
            "largest_approved_invoice": 500,
        }
        for code in ["AED", "USD"]
    ]

    report = generate(currencies=currencies)

    assert any(
        item.category == "Currency management" for item in report.recommendations
    )


def test_priority_order():
    report = generate(
        critical_risk_invoices=2,
        high_risk_invoices=4,
        amount_anomalies=3,
        arithmetic_failures=1,
    )

    assert report.recommendations[0].priority == "critical"
    assert report.critical_actions == 2
    assert report.high_priority_actions == 2


def test_recommendation_count():
    report = generate(
        critical_risk_invoices=2,
        high_risk_invoices=4,
    )

    assert report.total_recommendations == len(report.recommendations)


def test_department_assignment():
    report = generate(arithmetic_failures=3)

    assert report.recommendations[0].responsible_department == ("Accounts Payable")


def test_api_success(client):
    response = client.get(URL)

    assert response.status_code == 200


def test_api_human_review(client):
    response = client.get(URL)

    assert response.json()["human_review_required"] is True


def test_api_cache_policy(client):
    response = client.get(URL)

    assert response.headers["cache-control"] == "no-store"


def test_api_response_structure(client):
    data = client.get(URL).json()

    assert "recommendations" in data
    assert "overall_attention" in data
    assert "critical_actions" in data
    assert "high_priority_actions" in data


def test_database_failure(client):
    with patch(
        "app.api.v1.intelligence.FinancialIntelligenceService.generate_metrics",
        side_effect=SQLAlchemyError("Database unavailable"),
    ):
        response = client.get(URL)

    assert response.status_code == 503


def test_invalid_http_method(client):
    assert client.post(URL).status_code == 405


def test_openapi_registration(client):
    paths = client.get("/openapi.json").json()["paths"]

    assert URL in paths
    assert "get" in paths[URL]
