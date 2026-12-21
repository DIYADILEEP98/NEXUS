"""NEXUS - Financial intelligence API."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi import Depends as RBACDepends
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.permissions import require_permissions
from app.core.permissions import Permission
from app.database.dependencies import get_db
from app.services.financial_intelligence import (
    FinancialIntelligenceService,
    FinancialMetrics,
)
from app.services.management_recommendations import (
    ManagementRecommendationService,
    ManagementReport,
)

router = APIRouter(
    prefix="/api/v1/intelligence",
    tags=["Business Intelligence"],
)

DatabaseSession = Annotated[Session, Depends(get_db)]


def load_metrics(db: Session) -> FinancialMetrics:
    """Retrieve verified financial metrics."""

    try:
        return FinancialIntelligenceService(db).generate_metrics()

    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail="Financial intelligence unavailable.",
        ) from exc


@router.get(
    "/financial",
    response_model=FinancialMetrics,
    summary="Retrieve financial intelligence metrics",
    dependencies=[RBACDepends(require_permissions(Permission.FINANCE_ANALYZE))],
)
def financial_intelligence(
    response: Response,
    db: DatabaseSession,
):
    response.headers["Cache-Control"] = "no-store"

    return load_metrics(db)


@router.get(
    "/alerts",
    summary="Retrieve financial risk alerts",
    dependencies=[RBACDepends(require_permissions(Permission.FINANCE_READ))],
)
def financial_alerts(
    response: Response,
    db: DatabaseSession,
):
    response.headers["Cache-Control"] = "no-store"

    metrics = load_metrics(db)

    return {
        "generated_at": metrics.generated_at,
        "total_alerts": len(metrics.alerts),
        "critical_invoices": metrics.critical_risk_invoices,
        "high_risk_invoices": metrics.high_risk_invoices,
        "arithmetic_failures": metrics.arithmetic_failures,
        "amount_anomalies": metrics.amount_anomalies,
        "alerts": metrics.alerts,
    }


@router.get(
    "/kpis",
    summary="Retrieve management performance indicators",
    dependencies=[RBACDepends(require_permissions(Permission.FINANCE_READ))],
)
def management_kpis(
    response: Response,
    db: DatabaseSession,
):
    response.headers["Cache-Control"] = "no-store"

    metrics = load_metrics(db)

    return {
        "generated_at": metrics.generated_at,
        "total_invoices": metrics.total_invoices,
        "unique_suppliers": metrics.unique_suppliers,
        "approved": metrics.approved_invoices,
        "pending": metrics.pending_invoices,
        "rejected": metrics.rejected_invoices,
        "approval_rate": metrics.approval_rate,
        "rejection_rate": metrics.rejection_rate,
        "pending_rate": metrics.pending_rate,
        "high_risk_rate": metrics.high_risk_rate,
        "currencies": metrics.currencies,
    }


@router.get(
    "/recommendations",
    response_model=ManagementReport,
    summary="Generate management recommendations",
    dependencies=[RBACDepends(require_permissions(Permission.FINANCE_ANALYZE))],
)
def management_recommendations(
    response: Response,
    db: DatabaseSession,
) -> ManagementReport:
    """Generate prioritized business recommendations."""

    response.headers["Cache-Control"] = "no-store"

    metrics = load_metrics(db)

    return ManagementRecommendationService.generate(metrics)
