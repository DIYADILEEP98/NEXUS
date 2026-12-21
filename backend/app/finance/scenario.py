"""NEXUS deterministic financial scenario engine."""

from decimal import Decimal as D, ROUND_HALF_UP
import re


def money(value):
    return D(str(value)).quantize(
        D("0.01"),
        rounding=ROUND_HALF_UP,
    )


def scenario(quarter, question, intent):

    revenue = money(quarter["revenue"])
    expenses = money(quarter["expenses"])

    baseline_surplus = revenue - expenses

    rates = re.findall(
        r"(?<![\d.,])(\d{1,3}(?:\.\d{1,2})?)\s*%",
        question,
    )

    if intent == "summary" and "%" not in question:

        assumption = "Baseline forecast"

    elif (
        intent in {
            "revenue_up",
            "revenue_down",
            "expenses_up",
            "expenses_down",
        }
        and len(rates) == question.count("%") == 1
    ):

        rate = D(rates[0])

        if not 0 < rate <= 100:
            raise ValueError(
                "Percentage must be greater than zero and at most 100."
            )

        field, direction = intent.split("_")

        factor = 1 + (
            rate if direction == "up" else -rate
        ) / 100

        if field == "revenue":
            revenue = money(revenue * factor)

        else:
            expenses = money(expenses * factor)

        assumption = (
            f"{field.title()} {direction} "
            f"{rate}%, other amount unchanged"
        )

    else:
        raise ValueError(
            "Ask for a forecast summary or one percentage change."
        )

    surplus = revenue - expenses

    margin = (
        money(100 * surplus / revenue)
        if revenue
        else None
    )

    return {
        "assumption": assumption,
        "revenue": revenue,
        "expenses": expenses,
        "surplus": surplus,
        "change": surplus - baseline_surplus,
        "margin": margin,
    }
