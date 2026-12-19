"""NEXUS - Financial guardrail automated tests."""

from decimal import Decimal

import pytest

from app.guardrails.financial import (
    FinancialGuardrail,
    FinancialValidationError,
)


@pytest.fixture
def variables():
    return {
        "period": "December 2026",
        "currency": "AED",
        "revenue": "500000",
        "expenses": "350000",
    }


@pytest.fixture
def valid_result():
    return {
        "revenue": 500000,
        "expenses": 350000,
        "profit": 150000,
        "profit_margin_percentage": 30,
        "financial_observations": [
            "Expenses are incorrectly reported.",
        ],
        "recommendations": [
            "Monitor operating expenses.",
        ],
    }


def test_profit_calculation(variables):
    result = FinancialGuardrail.calculate(variables)

    assert result["profit"] == Decimal("150000.00")


def test_margin_calculation(variables):
    result = FinancialGuardrail.calculate(variables)

    assert result["profit_margin_percentage"] == Decimal("30.00")


def test_zero_revenue(variables):
    variables["revenue"] = "0"

    result = FinancialGuardrail.calculate(variables)

    assert result["profit"] == Decimal("-350000.00")
    assert result["profit_margin_percentage"] is None


def test_zero_expenses(variables):
    variables["expenses"] = "0"

    result = FinancialGuardrail.calculate(variables)

    assert result["profit"] == Decimal("500000.00")
    assert result["profit_margin_percentage"] == Decimal("100.00")


def test_zero_revenue_and_expenses(variables):
    variables["revenue"] = "0"
    variables["expenses"] = "0"

    result = FinancialGuardrail.calculate(variables)

    assert result["profit"] == Decimal("0.00")
    assert result["profit_margin_percentage"] is None


def test_financial_loss(variables):
    variables["revenue"] = "100000"
    variables["expenses"] = "150000"

    result = FinancialGuardrail.calculate(variables)

    assert result["profit"] == Decimal("-50000.00")
    assert result["profit_margin_percentage"] == Decimal("-50.00")


def test_decimal_precision(variables):
    variables["revenue"] = "100.10"
    variables["expenses"] = "50.05"

    result = FinancialGuardrail.calculate(variables)

    assert result["profit"] == Decimal("50.05")
    assert result["profit_margin_percentage"] == Decimal("50.00")


def test_margin_rounding(variables):
    variables["revenue"] = "3"
    variables["expenses"] = "1"

    result = FinancialGuardrail.calculate(variables)

    assert result["profit_margin_percentage"] == Decimal("66.67")


@pytest.mark.parametrize(
    "value",
    [
        None,
        True,
        False,
        "",
        "abc",
        "NaN",
        "Infinity",
        "-Infinity",
        "1e10",
        "10,000",
        [],
        {},
        float("nan"),
        float("inf"),
    ],
)
def test_invalid_numbers(value):
    with pytest.raises(FinancialValidationError):
        FinancialGuardrail.parse_number(value, "revenue")


@pytest.mark.parametrize(
    "value",
    ["-1", "-1000", "0.001", "1000000000000"],
)
def test_invalid_amounts(value):
    with pytest.raises(FinancialValidationError):
        FinancialGuardrail.parse_amount(value, "revenue")


def test_maximum_amount():
    result = FinancialGuardrail.parse_amount(
        "999999999999.99",
        "revenue",
    )

    assert result == Decimal("999999999999.99")


def test_valid_financial_output(variables, valid_result):
    result = FinancialGuardrail.validate(
        variables,
        valid_result,
    )

    assert result["validation"]["numeric_checks_passed"] is True

    assert result["validation"]["recommendations_verified"] is False


def test_corrected_observations(variables, valid_result):
    result = FinancialGuardrail.validate(
        variables,
        valid_result,
    )

    observations = result["financial_observations"]

    assert "500,000.00" in observations[0]
    assert "350,000.00" in observations[1]
    assert "150,000.00" in observations[2]
    assert "30.00%" in observations[3]


@pytest.mark.parametrize(
    "field",
    [
        "revenue",
        "expenses",
        "profit",
        "profit_margin_percentage",
    ],
)
def test_missing_financial_fields(
    variables,
    valid_result,
    field,
):
    del valid_result[field]

    with pytest.raises(FinancialValidationError):
        FinancialGuardrail.validate(
            variables,
            valid_result,
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("revenue", 999999),
        ("expenses", 35000),
        ("profit", 900000),
        ("profit_margin_percentage", 95),
    ],
)
def test_incorrect_calculations(
    variables,
    valid_result,
    field,
    value,
):
    valid_result[field] = value

    with pytest.raises(
        FinancialValidationError,
        match="Financial mismatch",
    ):
        FinancialGuardrail.validate(
            variables,
            valid_result,
        )


def test_zero_revenue_null_margin(variables, valid_result):
    variables["revenue"] = "0"

    valid_result.update(
        {
            "revenue": 0,
            "profit": -350000,
            "profit_margin_percentage": None,
        }
    )

    result = FinancialGuardrail.validate(
        variables,
        valid_result,
    )

    assert result["profit_margin_percentage"] is None


def test_zero_revenue_invalid_margin(variables, valid_result):
    variables["revenue"] = "0"

    valid_result.update(
        {
            "revenue": 0,
            "profit": -350000,
            "profit_margin_percentage": 0,
        }
    )

    with pytest.raises(FinancialValidationError):
        FinancialGuardrail.validate(
            variables,
            valid_result,
        )


@pytest.mark.parametrize(
    "currency",
    ["", "123", "AE", "AEDX", "$$$"],
)
def test_invalid_currency(
    variables,
    valid_result,
    currency,
):
    variables["currency"] = currency

    with pytest.raises(FinancialValidationError):
        FinancialGuardrail.validate(
            variables,
            valid_result,
        )


@pytest.mark.parametrize(
    "recommendations",
    [None, "Invalid", [123], [""], ["   "], {}],
)
def test_invalid_recommendations(
    variables,
    valid_result,
    recommendations,
):
    valid_result["recommendations"] = recommendations

    with pytest.raises(FinancialValidationError):
        FinancialGuardrail.validate(
            variables,
            valid_result,
        )


def test_invalid_output_type(variables):
    with pytest.raises(FinancialValidationError):
        FinancialGuardrail.validate(variables, [])


def test_original_data_unchanged(variables, valid_result):
    original = valid_result.copy()

    FinancialGuardrail.validate(
        variables,
        valid_result,
    )

    assert valid_result == original
