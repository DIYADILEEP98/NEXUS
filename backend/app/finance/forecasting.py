"""NEXUS predictive financial analytics."""

from decimal import Decimal as D, ROUND_HALF_UP

from sqlalchemy import text
from sqlalchemy.orm import Session

def money(value):
    return value.quantize(
        D("0.01"),
        rounding=ROUND_HALF_UP
    )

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

MONTHS = [
    f"{year}-{month:02}"
    for year in range(2024, 2027)
    for month in range(1, 13)
]

MODELS = [
    "last",
    "mean3",
    "seasonal",
    "seasonal_shift",
]


def build_forecast(ledger):

    expected = {
        (month, kind)
        for month in MONTHS
        for kind in ("revenue", "expense")
    }

    if set(ledger) != expected:
        raise ValueError("Incomplete financial ledger.")

    metrics = {}
    future = {}

    for kind in ("revenue", "expense"):

        historical = [
            ledger[month, kind]
            for month in MONTHS
        ]

        validation = {
            model: score(
                historical,
                model,
                [18, 21, 24, 27]
            )
            for model in MODELS
        }

        best = min(
            MODELS,
            key=lambda model: validation[model]["mae_aed"]
        )

        metrics[kind] = {
            "total": sum(historical),
            "model": best,
            "validation": validation,
            "test": score(
                historical,
                best,
                [30, 33]
            ),
            "seasonal_test": score(
                historical,
                "seasonal",
                [30, 33]
            ),
        }

        future[kind] = predict(
            historical,
            best
        )

    history = [
        {
            "month": month,
            "revenue": ledger[month, "revenue"],
            "expenses": ledger[month, "expense"],
        }
        for month in MONTHS
    ]

    forecast = []

    for index, (revenue, expenses) in enumerate(
        zip(
            future["revenue"],
            future["expense"],
            strict=True
        ),
        1
    ):
        forecast.append({
            "month": f"2027-0{index}",
            "revenue": revenue,
            "expenses": expenses,
            "surplus": revenue - expenses,
        })

    quarter = {
        key: sum(row[key] for row in forecast)
        for key in ("revenue", "expenses", "surplus")
    }

    quarter["margin"] = (
        money(
            100 * quarter["surplus"] / quarter["revenue"]
        )
        if quarter["revenue"]
        else None
    )

    return {
        "currency": "AED",
        "dataset": "Synthetic finance-v1",
        "period": "Q1 2027",
        "historical_months": len(history),
        "forecast_horizon": 3,
        "history": history,
        "forecast": forecast,
        "series": metrics,
        "quarter": quarter,
    }


def get_financial_forecast(db: Session):

    rows = db.execute(
        text("""
            SELECT
                TO_CHAR(posted, 'YYYY-MM') AS month,
                kind,
                SUM(amount) AS total,
                COUNT(*) AS transactions
            FROM nexus.fin_ledger
            WHERE batch = 'finance-v1'
              AND currency = 'AED'
              AND kind IN ('revenue', 'expense')
            GROUP BY
                TO_CHAR(posted, 'YYYY-MM'),
                kind
            ORDER BY month
        """)
    ).mappings().all()

    if sum(row["transactions"] for row in rows) != 100000:
        raise ValueError(
            "Expected the complete finance-v1 ledger."
        )

    ledger = {
        (row["month"], row["kind"]): D(str(row["total"]))
        for row in rows
    }

    return build_forecast(ledger)
