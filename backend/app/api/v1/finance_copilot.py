"""NEXUS authenticated financial copilot API."""

import time

import httpx

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.permissions import require_permissions
from app.core.permissions import Permission
from app.database.dependencies import get_db
from app.finance.forecasting import get_financial_forecast
from app.finance.copilot import classify_question
from app.finance.scenario import scenario


router = APIRouter(
    prefix="/api/v1/finance",
    tags=["AI Financial Copilot"],
    dependencies=[
        Depends(
            require_permissions(
                Permission.FINANCE_READ,
                Permission.FINANCE_ANALYZE,
                Permission.LLM_EXECUTE,
            )
        )
    ],
)


class CopilotRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    question: str = Field(
        min_length=5,
        max_length=500,
    )


@router.post("/copilot")
def financial_copilot(
    payload: CopilotRequest,
    response: Response,
    db: Session = Depends(get_db),
):

    response.headers["Cache-Control"] = "no-store"

    started = time.perf_counter()

    try:
        intent = classify_question(payload.question)

    except (
        httpx.HTTPError,
        ValueError,
        KeyError,
        TypeError,
    ) as exc:

        raise HTTPException(
            status_code=503,
            detail="AI model unavailable or returned invalid output.",
        ) from exc

    if intent == "unsupported":
        raise HTTPException(
            status_code=422,
            detail=(
                "Ask about Q1 2027 forecasts or a single "
                "percentage change in revenue or expenses."
            ),
        )

    try:
        forecast = get_financial_forecast(db)

    except ValueError as exc:
        raise HTTPException(
            status_code=503,
            detail="Financial forecast unavailable.",
        ) from exc

    try:
        result = scenario(
            forecast["quarter"],
            payload.question,
            intent,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    change = result["change"]

    if intent == "summary":
        explanation = (
            "The baseline forecast uses historical revenue "
            "and expenditure from the synthetic financial ledger."
        )

    elif change > 0:
        explanation = (
            f"Operating surplus increases by "
            f"AED {change:,.2f} under this assumption."
        )

    elif change < 0:
        explanation = (
            f"Operating surplus decreases by "
            f"AED {abs(change):,.2f} under this assumption."
        )

    else:
        explanation = "Operating surplus remains unchanged."

    return {
        "question": payload.question,
        "intent": intent,
        "model": "qwen3:4b",
        "period": "Q1 2027",
        "baseline": forecast["quarter"],
        "result": result,
        "explanation": explanation,
        "source": "NEXUS synthetic finance-v1 ledger",
        "calculation_method": "Python Decimal",
        "historical_months": 36,
        "human_review_required": True,
        "latency_ms": round(
            (time.perf_counter() - started) * 1000,
            2,
        ),
    }
