"""NEXUS financial forecast API."""

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.api.permissions import require_permissions
from app.core.permissions import Permission
from app.database.dependencies import get_db
from app.finance.forecasting import get_financial_forecast


router = APIRouter(
    prefix="/api/v1/finance",
    tags=["Financial Forecasting"],
    dependencies=[
        Depends(
            require_permissions(
                Permission.FINANCE_READ,
                Permission.FINANCE_ANALYZE,
            )
        )
    ],
)


@router.get("/forecast")
def financial_forecast(
    response: Response,
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"

    try:
        return get_financial_forecast(db)

    except ValueError as exc:
        raise HTTPException(
            status_code=503,
            detail="Financial ledger is incomplete or invalid.",
        ) from exc
