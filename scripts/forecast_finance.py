"""NEXUS financial forecasting and model evaluation."""

import csv
import json

from datetime import date
from decimal import Decimal as D, ROUND_HALF_UP
from pathlib import Path


root = Path(__file__).resolve().parents[1]

source = root / "demo-data/finance-v1/transactions.csv"

out = root / "evaluations/finance/results/forecast_v1.json"

months = [
    f"{year}-{month:02}"
    for year in range(2024, 2027)
    for month in range(1, 13)
]

series = {
    "revenue": {},
    "expense": {},
}

seen = set()


def money(value):
    return value.quantize(
        D("0.01"),
        rounding=ROUND_HALF_UP
    )


print("=" * 65)
print("NEXUS FINANCIAL FORECASTING ENGINE")
print("=" * 65)

print("\n[1] Loading financial ledger...")

with source.open(
    encoding="utf-8-sig",
    newline=""
) as file:

    for row in csv.DictReader(file):

        tid = row["transaction_id"].strip()

        month = date.fromisoformat(
            row["date"]
        ).strftime("%Y-%m")

        amount = D(row["amount"])

        if (
            not tid
            or tid in seen
            or month not in months
            or row["currency"] != "AED"
            or not amount.is_finite()
            or amount < 0
            or money(amount) != amount
        ):
            raise ValueError(
                f"Invalid ledger row: {tid}"
            )

        seen.add(tid)

        values = series[row["type"]]

        values[month] = (
            values.get(month, D(0)) + amount
        )


if len(seen) != 100000:
    raise ValueError(
        "Expected 100000 unique transactions."
    )

if any(
    set(values) != set(months)
    for values in series.values()
):
    raise ValueError(
        "Missing monthly revenue or expense data."
    )


print(f"PASS: {len(seen):,} transactions validated")
print(f"PASS: {len(months)} historical months")
print("PASS: No duplicate transaction IDs")


def predict(values, model):
    """Generate a three-month forecast."""

    if model == "last":
        return [values[-1]] * 3

    if model == "mean3":
        average = money(
            sum(values[-3:]) / 3
        )
        return [average] * 3

    previous = values[-12:-9]

    if model == "seasonal":
        return previous

    if model != "seasonal_shift":
        raise ValueError("Unknown forecasting model")

    shift = (
        sum(values[-6:])
        - sum(values[-18:-12])
    ) / 6

    return [
        max(D("0.00"), money(value + shift))
        for value in previous
    ]


def score(values, model, starts):
    """Evaluate forecasts using rolling origins."""

    errors = []
    actual = []

    for position in starts:

        training = values[:position]

        forecast = predict(training, model)

        observed = values[
            position:position + 3
        ]

        for actual_value, prediction in zip(
            observed,
            forecast,
            strict=True
        ):
            errors.append(
                abs(actual_value - prediction)
            )

            actual.append(actual_value)

    mae = money(
        sum(errors) / len(errors)
    )

    wape = (
        money(100 * sum(errors) / sum(actual))
        if sum(actual)
        else None
    )

    return {
        "mae_aed": mae,
        "wape_pct": wape,
    }


models = [
    "last",
    "mean3",
    "seasonal",
    "seasonal_shift",
]


report = {
    "source": "Synthetic finance-v1",
    "currency": "AED",
    "validation": "2025-07 to 2026-06",
    "test": "2026-07 to 2026-12",
    "horizon_months": 3,
    "series": {},
    "forecast": [],
}


future = {}


print("\n[2] Comparing forecasting models...")


for name, values in series.items():

    historical = [
        values[month]
        for month in months
    ]

    scores = {
        model: score(
            historical,
            model,
            [18, 21, 24, 27]
        )
        for model in models
    }

    best = min(
        models,
        key=lambda model: scores[model]["mae_aed"]
    )

    test = score(
        historical,
        best,
        [30, 33]
    )

    baseline = score(
        historical,
        "seasonal",
        [30, 33]
    )

    report["series"][name] = {
        "total": sum(historical),
        "model": best,
        "validation": scores,
        "test": test,
        "seasonal_test": baseline,
    }

    future[name] = predict(
        historical,
        best
    )

    print("\n" + "-" * 65)
    print(name.upper())
    print("-" * 65)

    print(
        f"Historical total: AED {sum(historical):,.2f}"
    )

    for model, metrics in scores.items():

        print(
            f"{model:20s}"
            f" MAE: {metrics['mae_aed']:>12,.2f}"
            f" WAPE: {metrics['wape_pct']}%"
        )

    print(f"\nSelected model: {best}")

    print(
        f"Test MAE: AED {test['mae_aed']:,.2f}"
    )

    print(
        f"Test WAPE: {test['wape_pct']}%"
    )

    print(
        f"Seasonal baseline WAPE: "
        f"{baseline['wape_pct']}%"
    )


print("\n[3] Generating Q1 2027 forecasts...")

print("=" * 65)


for index in range(3):

    revenue = future["revenue"][index]

    expenses = future["expense"][index]

    surplus = revenue - expenses

    record = {
        "month": f"2027-0{index + 1}",
        "revenue": revenue,
        "expenses": expenses,
        "surplus": surplus,
    }

    report["forecast"].append(record)

    print(f"\nMonth: {record['month']}")
    print(f"Revenue:  AED {revenue:,.2f}")
    print(f"Expenses: AED {expenses:,.2f}")
    print(f"Surplus:  AED {surplus:,.2f}")


print("\n[4] Validating forecast arithmetic...")

for record in report["forecast"]:

    if record["revenue"] < 0:
        raise ValueError("Negative revenue forecast")

    if record["expenses"] < 0:
        raise ValueError("Negative expense forecast")

    if (
        record["revenue"] - record["expenses"]
        != record["surplus"]
    ):
        raise ValueError("Surplus calculation failed")


print("PASS: Forecast arithmetic validated")


out.parent.mkdir(
    parents=True,
    exist_ok=True
)

out.write_text(
    json.dumps(
        report,
        default=str,
        indent=2
    ),
    encoding="utf-8"
)


print("\n[5] Saving forecasting evidence...")
print(f"Saved: {out}")

print("\n" + "=" * 65)
print("NEXUS FORECASTING COMPLETED SUCCESSFULLY")
print("=" * 65)
