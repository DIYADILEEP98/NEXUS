"""NEXUS - Deterministic financial validation guardrails."""

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext
from typing import Any


class FinancialValidationError(ValueError):
    """Financial input or AI output validation failed."""


class FinancialGuardrail:
    """Validate financial calculations independently of the LLM."""

    MONEY_PRECISION = Decimal("0.01")
    PERCENT_PRECISION = Decimal("0.01")
    MAX_AMOUNT = Decimal("999999999999.99")

    @staticmethod
    def parse_number(
        value: Any,
        field: str,
    ) -> Decimal:
        """Convert a finite numeric value to Decimal."""

        if isinstance(value, bool):
            raise FinancialValidationError(f"Invalid numeric value for {field}.")

        if not isinstance(value, (int, float, str, Decimal)):
            raise FinancialValidationError(f"Invalid numeric type for {field}.")

        raw = str(value).strip()

        if not re.fullmatch(r"-?[0-9]{1,20}(\.[0-9]{1,12})?", raw):
            raise FinancialValidationError(f"Invalid numeric format for {field}.")

        try:
            number = Decimal(raw)
        except InvalidOperation as exc:
            raise FinancialValidationError(f"Invalid amount for {field}.") from exc

        if not number.is_finite():
            raise FinancialValidationError(f"Non-finite value for {field}.")

        return number

    @classmethod
    def parse_amount(
        cls,
        value: Any,
        field: str,
    ) -> Decimal:
        """Validate monetary inputs."""

        amount = cls.parse_number(value, field)

        if amount < 0:
            raise FinancialValidationError(f"{field} cannot be negative.")

        if amount > cls.MAX_AMOUNT:
            raise FinancialValidationError(f"{field} exceeds the supported limit.")

        if amount != amount.quantize(cls.MONEY_PRECISION):
            raise FinancialValidationError(
                f"{field} must have at most two decimal places."
            )

        return amount.quantize(cls.MONEY_PRECISION)

    @classmethod
    def calculate(
        cls,
        variables: dict[str, str],
    ) -> dict[str, Decimal | None]:
        """Calculate authoritative financial metrics."""

        revenue = cls.parse_amount(
            variables.get("revenue"),
            "revenue",
        )

        expenses = cls.parse_amount(
            variables.get("expenses"),
            "expenses",
        )

        with localcontext() as context:
            context.prec = 40

            profit = (revenue - expenses).quantize(
                cls.MONEY_PRECISION,
                rounding=ROUND_HALF_UP,
            )

            margin = (
                (profit / revenue * Decimal("100")).quantize(
                    cls.PERCENT_PRECISION,
                    rounding=ROUND_HALF_UP,
                )
                if revenue != 0
                else None
            )

        return {
            "revenue": revenue,
            "expenses": expenses,
            "profit": profit,
            "profit_margin_percentage": margin,
        }

    @classmethod
    def validate(
        cls,
        variables: dict[str, str],
        result: dict[str, Any],
    ) -> dict[str, Any]:
        """Verify AI-generated financial metrics."""

        if not isinstance(result, dict):
            raise FinancialValidationError("Financial output must be a JSON object.")

        expected = cls.calculate(variables)

        for field, correct_value in expected.items():
            if field not in result:
                raise FinancialValidationError(f"Missing financial field: {field}")

            actual = result[field]

            if correct_value is None:
                if actual is not None:
                    raise FinancialValidationError(
                        "Zero revenue requires a null profit margin."
                    )
                continue

            actual_value = cls.parse_number(actual, field)

            if actual_value != correct_value:
                raise FinancialValidationError(f"Financial mismatch detected: {field}")

        currency = variables.get("currency", "AED").strip().upper()

        if not re.fullmatch(r"[A-Z]{3}", currency):
            raise FinancialValidationError("Invalid currency code.")

        revenue = expected["revenue"]
        expenses = expected["expenses"]
        profit = expected["profit"]
        margin = expected["profit_margin_percentage"]

        margin_text = (
            f"{margin:.2f}%"
            if margin is not None
            else "undefined because revenue is zero"
        )

        observations = [
            f"Revenue is {currency} {revenue:,.2f}.",
            f"Expenses are {currency} {expenses:,.2f}.",
            f"Profit is {currency} {profit:,.2f}.",
            f"Profit margin is {margin_text}.",
        ]

        recommendations = result.get("recommendations", [])

        if not isinstance(recommendations, list) or not all(
            isinstance(item, str) and item.strip() for item in recommendations
        ):
            raise FinancialValidationError(
                "Recommendations must be a list of non-empty strings."
            )

        return {
            "revenue": float(revenue),
            "expenses": float(expenses),
            "profit": float(profit),
            "profit_margin_percentage": (float(margin) if margin is not None else None),
            "financial_observations": observations,
            "recommendations": recommendations,
            "validation": {
                "numeric_checks_passed": True,
                "calculation_engine": "python_decimal",
                "observations_generated_by": "deterministic_engine",
                "recommendations_verified": False,
            },
        }
