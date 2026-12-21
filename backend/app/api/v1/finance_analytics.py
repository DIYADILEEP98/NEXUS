"""NEXUS financial analytics endpoints."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database.dependencies import get_db
from app.api.permissions import require_permissions
from app.core.permissions import Permission


router = APIRouter(
    prefix="/api/v1/finance",
    tags=["Finance Analytics"],
    dependencies=[
        Depends(
            require_permissions(
                Permission.FINANCE_READ
            )
        )
    ],
)


@router.get("/summary")
def financial_summary(
    response: Response,
    db: Session = Depends(get_db),
):

    response.headers["Cache-Control"] = "no-store"

    result = db.execute(text("""
        SELECT
            count(*) AS transactions,

            COALESCE(
                sum(amount) FILTER (
                    WHERE kind = 'revenue'
                ), 0
            ) AS revenue,

            COALESCE(
                sum(amount) FILTER (
                    WHERE kind = 'expense'
                ), 0
            ) AS expenses,

            count(DISTINCT department) AS departments,

            min(posted) AS start_date,

            max(posted) AS end_date

        FROM nexus.fin_ledger
    """)).mappings().one()

    revenue = result["revenue"]
    expenses = result["expenses"]

    surplus = revenue - expenses

    margin = (
        round(surplus / revenue * 100, 2)
        if revenue else None
    )

    return {
        "transactions": result["transactions"],
        "revenue": str(revenue),
        "expenses": str(expenses),
        "operating_surplus": str(surplus),
        "surplus_margin_pct": margin,
        "departments": result["departments"],
        "currency": "AED",
        "start_date": result["start_date"],
        "end_date": result["end_date"],
    }


@router.get("/monthly")
def monthly_finance(
    response: Response,
    db: Session = Depends(get_db),
):

    response.headers["Cache-Control"] = "no-store"

    rows = db.execute(text("""
        SELECT
            to_char(posted, 'YYYY-MM') AS period,

            COALESCE(
                sum(amount) FILTER (
                    WHERE kind = 'revenue'
                ), 0
            ) AS revenue,

            COALESCE(
                sum(amount) FILTER (
                    WHERE kind = 'expense'
                ), 0
            ) AS expenses

        FROM nexus.fin_ledger

        GROUP BY 1

        ORDER BY 1
    """)).mappings()

    return {
        "currency": "AED",
        "items": [
            {
                "period": row["period"],
                "revenue": str(row["revenue"]),
                "expenses": str(row["expenses"]),
                "surplus": str(
                    row["revenue"] - row["expenses"]
                ),
            }
            for row in rows
        ]
    }


@router.get("/departments")
def department_expenses(
    response: Response,
    db: Session = Depends(get_db),
):

    response.headers["Cache-Control"] = "no-store"

    rows = db.execute(text("""
        SELECT
            department,

            count(*) AS transaction_count,

            sum(amount) AS expenses,

            round(avg(amount), 2) AS average_expense

        FROM nexus.fin_ledger

        WHERE kind = 'expense'

        GROUP BY department

        ORDER BY expenses DESC
    """)).mappings()

    return {
        "currency": "AED",
        "items": [
            {
                "department": row["department"],
                "transactions": row["transaction_count"],
                "expenses": str(row["expenses"]),
                "average_expense": str(
                    row["average_expense"]
                ),
            }
            for row in rows
        ]
    }


@router.get("/budgets")
def budget_variance(
    response: Response,
    db: Session = Depends(get_db),
):

    response.headers["Cache-Control"] = "no-store"

    rows = db.execute(text("""
        WITH actual AS (
            SELECT
                to_char(posted, 'YYYY-MM') AS period,
                department,
                sum(amount) AS spent
            FROM nexus.fin_ledger
            WHERE kind = 'expense'
            GROUP BY 1, 2
        )

        SELECT
            b.period,
            b.department,
            b.budget,

            COALESCE(a.spent, 0) AS spent,

            COALESCE(a.spent, 0) - b.budget
                AS variance,

            round(
                COALESCE(a.spent, 0)
                / b.budget * 100,
                2
            ) AS utilization

        FROM nexus.fin_budgets b

        LEFT JOIN actual a
            ON a.period = b.period
            AND a.department = b.department

        ORDER BY b.period, b.department
    """)).mappings()

    return {
        "currency": "AED",
        "items": [
            {
                "period": row["period"],
                "department": row["department"],
                "budget": str(row["budget"]),
                "actual": str(row["spent"]),
                "variance": str(row["variance"]),
                "utilization_pct": row["utilization"],
                "status": (
                    "over_budget"
                    if row["variance"] > 0
                    else "within_budget"
                ),
            }
            for row in rows
        ]
    }


@router.get(
    "/anomalies",
    summary="Retrieve financial anomaly investigation records"
)
def financial_anomalies(response: Response):

    from fastapi import HTTPException

    from app.finance.anomalies import get_anomalies

    response.headers["Cache-Control"] = "no-store"

    try:
        return get_anomalies()

    except FileNotFoundError as exc:

        raise HTTPException(
            status_code=503,
            detail="Financial anomaly reports are unavailable."
        ) from exc

    except (
        ValueError,
        KeyError,
        TypeError,
        OSError
    ) as exc:

        raise HTTPException(
            status_code=503,
            detail="Financial anomaly report validation failed."
        ) from exc


@router.get(
    "/evidence/{transaction_id}",
    summary="Retrieve historical vendor investigation evidence",
    dependencies=[
        Depends(
            require_permissions(
                Permission.FINANCE_ANALYZE
            )
        )
    ],
)
def financial_evidence(
    transaction_id: str,
    response: Response,
    db: Session = Depends(get_db),
):

    import re

    from decimal import Decimal, ROUND_HALF_UP
    from statistics import median
    from fastapi import HTTPException

    response.headers["Cache-Control"] = "no-store"

    if not re.fullmatch(r"T[0-9]{6}", transaction_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid transaction ID.",
        )

    transaction = db.execute(
        text("""
            SELECT
                id,
                posted,
                department,
                category,
                party,
                amount,
                currency,
                batch
            FROM nexus.fin_ledger
            WHERE id = :transaction_id
            AND kind = 'expense'
        """),
        {
            "transaction_id": transaction_id
        }
    ).mappings().first()

    if transaction is None:
        raise HTTPException(
            status_code=404,
            detail="Expense transaction not found.",
        )

    history = db.execute(
        text("""
            SELECT amount
            FROM nexus.fin_ledger
            WHERE party = :vendor
            AND kind = 'expense'
            AND posted < :posted
            AND currency = :currency
            AND batch = :batch
            ORDER BY posted
        """),
        {
            "vendor": transaction["party"],
            "posted": transaction["posted"],
            "currency": transaction["currency"],
            "batch": transaction["batch"],
        }
    ).scalars().all()

    amount = Decimal(transaction["amount"])

    historical_median = (
        median(history) if history else None
    )

    maximum = max(history) if history else None

    multiple = (
        amount / historical_median
        if historical_median
        else None
    )

    def rounded(value):
        if value is None:
            return None

        return str(
            value.quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP
            )
        )

    return {
        "transaction_id": transaction["id"],
        "date": transaction["posted"].isoformat(),
        "department": transaction["department"],
        "category": transaction["category"],
        "vendor": transaction["party"],
        "amount": rounded(amount),
        "currency": transaction["currency"],
        "count": len(history),
        "median": rounded(historical_median),
        "maximum": rounded(maximum),
        "multiple": rounded(multiple),
        "human_review_required": True,
    }
