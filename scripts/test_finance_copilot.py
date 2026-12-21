import sys

from pathlib import Path
from decimal import Decimal as D

sys.path.insert(
    0,
    str(Path("backend").resolve())
)

from app.finance.scenario import scenario


quarter = {
    "revenue": D("2211395.04"),
    "expenses": D("1680761.70"),
}


cases = [
    (
        "Forecast summary",
        "summary",
        "530633.34",
    ),
    (
        "Revenue decreases by 10%",
        "revenue_down",
        "309493.84",
    ),
    (
        "Revenue increases by 10%",
        "revenue_up",
        "751772.84",
    ),
    (
        "Expenses increase by 10%",
        "expenses_up",
        "362557.17",
    ),
    (
        "Expenses decrease by 10%",
        "expenses_down",
        "698709.51",
    ),
]


for question, intent, expected in cases:

    result = scenario(
        quarter,
        question,
        intent
    )

    assert result["surplus"] == D(expected)

    print(
        f"PASS: {question} | "
        f"AED {result['surplus']:,.2f}"
    )


for question in [
    "Revenue decreases by 101%",
    "Revenue decreases by 0%",
    "Revenue changes by 10% and 20%",
    "Revenue decreases by 1000%",
    "Revenue decreases",
]:

    try:
        scenario(
            quarter,
            question,
            "revenue_down"
        )

    except ValueError:
        print("PASS: Invalid scenario rejected")
        continue

    raise AssertionError(question)


zero = scenario(
    quarter,
    "Revenue decreases by 100%",
    "revenue_down"
)

assert zero["margin"] is None

print("PASS: Zero revenue handled safely")
print("ALL FINANCIAL CALCULATION TESTS PASSED")
