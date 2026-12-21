"""NEXUS - Financial reporting API."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi import Depends as RBACDepends
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.permissions import require_permissions
from app.core.permissions import Permission
from app.database.dependencies import get_db
from app.services.financial_report import FinancialReportService

router = APIRouter(
    prefix="/api/v1/reports",
    tags=["Financial Reports"],
)

EXCEL_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get(
    "/financial/excel",
    summary="Download financial Excel dashboard",
    response_class=Response,
    responses={
        200: {
            "content": {
                EXCEL_MEDIA_TYPE: {"schema": {"type": "string", "format": "binary"}}
            },
            "description": "Financial Excel workbook",
        },
        503: {"description": "Database unavailable"},
    },
    dependencies=[RBACDepends(require_permissions(Permission.FINANCE_READ))],
)
def download_financial_report(
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    """Generate and download the financial report."""

    try:
        service = FinancialReportService(db)
        content = service.generate()

    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail="Financial report database unavailable.",
        ) from exc

    except (ValueError, OSError) as exc:
        raise HTTPException(
            status_code=500,
            detail="Financial report generation failed.",
        ) from exc

    if not content:
        raise HTTPException(
            status_code=500,
            detail="Generated financial report is empty.",
        )

    timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")

    filename = f"NEXUS_Financial_Report_{timestamp}.xlsx"

    return Response(
        content=content,
        media_type=EXCEL_MEDIA_TYPE,
        headers={
            "Content-Disposition": (f'attachment; filename="{filename}"'),
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get(
    "/formats",
    summary="Retrieve supported report formats",
    dependencies=[RBACDepends(require_permissions(Permission.FINANCE_READ))],
)
def report_formats():
    """Return available financial reporting capabilities."""

    return {
        "supported_formats": ["xlsx"],
        "available_reports": ["financial"],
        "worksheets": [
            "Dashboard",
            "Invoice Register",
            "Supplier Analysis",
            "Risk Analysis",
            "Currency Summary",
            "Audit Exceptions",
        ],
        "charts_enabled": True,
        "multi_currency": True,
    }
