"""
NEXUS - Database Readiness API

Checks PostgreSQL connectivity and application readiness.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.dependencies import get_db

# ==========================================
# API Router
# ==========================================

router = APIRouter(
    tags=["Health"],
)


# ==========================================
# Response Schema
# ==========================================


class ReadinessResponse(BaseModel):
    """Application readiness information."""

    status: str
    service: str
    version: str
    components: dict[str, str]


# ==========================================
# Readiness Endpoint
# ==========================================


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Check application and database readiness",
    responses={
        503: {
            "model": ReadinessResponse,
            "description": "Database unavailable",
        }
    },
)
def readiness_check(
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> ReadinessResponse:
    """Verify that PostgreSQL can execute a query."""

    try:
        # Execute a lightweight database query.
        db.execute(text("SELECT 1")).scalar_one()

        return ReadinessResponse(
            status="ready",
            service=settings.APP_NAME,
            version=settings.APP_VERSION,
            components={
                "api": "healthy",
                "database": "connected",
            },
        )

    except SQLAlchemyError, OSError:
        # Mark the service as temporarily unavailable.
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

        return ReadinessResponse(
            status="not_ready",
            service=settings.APP_NAME,
            version=settings.APP_VERSION,
            components={
                "api": "healthy",
                "database": "disconnected",
            },
        )
