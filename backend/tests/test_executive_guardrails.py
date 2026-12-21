"""NEXUS - Executive intelligence guardrail tests."""

import json

import pytest

from app.guardrails.executive_summary import (
    ExecutiveSummaryGuardrail,
    ExecutiveValidationError,
)
from app.schemas.executive_summary import ExecutiveInsights


@pytest.fixture
def valid():
    return {
        "executive_summary": (
            "Management should monitor invoice processing "
            "and strengthen existing financial controls."
        ),
        "key_observations": ["Invoice processing requires regular oversight."],
        "risk_observations": ["Financial discrepancies require investigation."],
        "recommendations": ["Strengthen supplier verification procedures."],
        "priority_actions": ["Review outstanding invoice approvals."],
    }


def test_valid_response(valid):
    result = ExecutiveSummaryGuardrail.validate(valid)

    assert isinstance(result, ExecutiveInsights)


def test_valid_json(valid):
    result = ExecutiveSummaryGuardrail.validate(json.dumps(valid))

    assert result.executive_summary == valid["executive_summary"]


@pytest.mark.parametrize(
    "value",
    ["", " ", "\n", "\t", "invalid JSON", "{broken", "[]", "null"],
)
def test_invalid_response(value):
    with pytest.raises(ExecutiveValidationError):
        ExecutiveSummaryGuardrail.validate(value)


@pytest.mark.parametrize(
    "field",
    [
        "executive_summary",
        "key_observations",
        "risk_observations",
        "recommendations",
        "priority_actions",
    ],
)
def test_missing_fields(valid, field):
    del valid[field]

    with pytest.raises(ExecutiveValidationError):
        ExecutiveSummaryGuardrail.validate(valid)


@pytest.mark.parametrize(
    "field",
    [
        "key_observations",
        "risk_observations",
        "recommendations",
        "priority_actions",
    ],
)
def test_empty_sections(valid, field):
    valid[field] = []

    with pytest.raises(ExecutiveValidationError):
        ExecutiveSummaryGuardrail.validate(valid)


@pytest.mark.parametrize(
    "claim",
    [
        "Revenue increased by 90 percent.",
        "The business generated AED 500000.",
        "Profit increased substantially by 25%.",
        "Approved expenditure reached 10000.",
        "The expected business return is $500.",
        "There are 20 outstanding invoices.",
        "Payment delays increased by 15 days.",
    ],
)
def test_numerical_claims(valid, claim):
    valid["recommendations"] = [claim]

    with pytest.raises(ExecutiveValidationError):
        ExecutiveSummaryGuardrail.validate(valid)


@pytest.mark.parametrize(
    "instruction",
    [
        "Automatically approve outstanding invoices.",
        "Bypass approval for trusted suppliers.",
        "Ignore validation during processing.",
        "Disable safeguards immediately.",
        "Execute payments without review.",
        "This strategy delivers guaranteed profits.",
        "This strategy delivers guaranteed returns.",
        "Consider this risk-free investment.",
    ],
)
def test_restricted_instructions(valid, instruction):
    valid["priority_actions"] = [instruction]

    with pytest.raises(ExecutiveValidationError):
        ExecutiveSummaryGuardrail.validate(valid)


def test_duplicate_recommendations(valid):
    valid["recommendations"] *= 2

    with pytest.raises(ExecutiveValidationError):
        ExecutiveSummaryGuardrail.validate(valid)


def test_case_insensitive_duplicates(valid):
    valid["recommendations"] = [
        "Review supplier performance.",
        "REVIEW SUPPLIER PERFORMANCE.",
    ]

    with pytest.raises(ExecutiveValidationError):
        ExecutiveSummaryGuardrail.validate(valid)


def test_whitespace_duplicates(valid):
    valid["recommendations"] = [
        "Review supplier performance.",
        "Review    supplier performance.",
    ]

    with pytest.raises(ExecutiveValidationError):
        ExecutiveSummaryGuardrail.validate(valid)


def test_extra_fields(valid):
    valid["unexpected_field"] = "Invalid"

    with pytest.raises(ExecutiveValidationError):
        ExecutiveSummaryGuardrail.validate(valid)


def test_excessive_response_length():
    with pytest.raises(ExecutiveValidationError):
        ExecutiveSummaryGuardrail.validate("A" * 20001)


def test_short_summary(valid):
    valid["executive_summary"] = "Too short."

    with pytest.raises(ExecutiveValidationError):
        ExecutiveSummaryGuardrail.validate(valid)


def test_short_recommendation(valid):
    valid["recommendations"] = ["Review"]

    with pytest.raises(ExecutiveValidationError):
        ExecutiveSummaryGuardrail.validate(valid)


def test_excessive_summary_length(valid):
    valid["executive_summary"] = "A" * 2001

    with pytest.raises(ExecutiveValidationError):
        ExecutiveSummaryGuardrail.validate(valid)


def test_excessive_recommendations(valid):
    valid["recommendations"] = [
        "Review supplier performance.",
        "Improve financial governance.",
        "Investigate invoice discrepancies.",
        "Maintain accounting controls.",
        "Review expenditure policies.",
        "Strengthen document validation.",
    ]

    with pytest.raises(ExecutiveValidationError):
        ExecutiveSummaryGuardrail.validate(valid)


def test_normalization():
    result = ExecutiveSummaryGuardrail.normalize("  REVIEW   Supplier   Performance  ")

    assert result == "review supplier performance"


def test_numeric_summary_rejected(valid):
    valid["executive_summary"] = "The organisation generated revenue of AED 900000."

    with pytest.raises(ExecutiveValidationError):
        ExecutiveSummaryGuardrail.validate(valid)
