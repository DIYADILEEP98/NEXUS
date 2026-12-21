"""
NEXUS - Autonomous Enterprise AI Agent Platform

Main entry point for the FastAPI backend application.
"""

from app.api.v1.finance_reviews import router as finance_reviews_router
from app.api.v1.finance_forecast import router as finance_forecast_router
from app.api.v1.finance_copilot import router as finance_copilot_router
from fastapi import FastAPI, status
from pydantic import BaseModel

from app.api.exception_handlers import register_exception_handlers
from app.api.health import router as health_router
from app.api.task_exception_handlers import register_task_exception_handlers
from app.api.v1.agents import router as agent_router
from app.api.v1.audit_logs import router as audit_logs_router
from app.api.v1.auth import router as auth_router
from app.api.v1.documents import router as documents_router
from app.api.v1.execution import router as execution_router
from app.api.v1.files import router as files_router
from app.api.v1.finance_ingestion import router as finance_ingestion_router
from app.api.v1.finance_analytics import router as finance_analytics_router
from app.api.v1.intelligence import router as intelligence_router
from app.api.v1.invoice_batch import router as invoice_batch_router
from app.api.v1.invoice_upload import router as invoice_upload_router
from app.api.v1.invoices import router as invoices_router
from app.api.v1.knowledge import router as knowledge_router
from app.api.v1.knowledge_management import router as knowledge_management_router
from app.api.v1.knowledge_upload import router as knowledge_upload_router
from app.api.v1.llm import router as llm_router
from app.api.v1.ocr import router as ocr_router
from app.api.v1.rag import router as rag_router
from app.api.v1.reports import router as reports_router
from app.api.v1.security_analytics import router as security_analytics_router
from app.api.v1.security_indicators import router as security_indicators_router
from app.api.v1.tasks import router as task_router
from app.api.v1.tools import router as tools_router
from app.core.config import settings
from app.middleware.request_tracking import RequestTrackingMiddleware

# ==========================================
# Response schemas
# ==========================================


class ApplicationResponse(BaseModel):
    """Response containing application information."""

    application: str
    description: str
    version: str
    status: str


class HealthResponse(BaseModel):
    """Response containing backend health information."""

    status: str
    service: str
    version: str


# ==========================================
# FastAPI application initialisation
# ==========================================

app = FastAPI(
    title=settings.APP_NAME,
    description=settings.APP_DESCRIPTION,
    version=settings.APP_VERSION,
    debug=settings.DEBUG,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)


# Register agent management APIs
app.include_router(agent_router)
app.include_router(task_router)
register_task_exception_handlers(app)

# Register application exception handlers
register_exception_handlers(app)
# Register application routers.
app.include_router(health_router)

# ==========================================
# Application information endpoint
# ==========================================


@app.get(
    "/",
    response_model=ApplicationResponse,
    status_code=status.HTTP_200_OK,
    tags=["General"],
    summary="Get application information",
)
def root() -> ApplicationResponse:
    """Return basic information about NEXUS."""

    return ApplicationResponse(
        application=settings.APP_NAME,
        description=settings.APP_DESCRIPTION,
        version=settings.APP_VERSION,
        status="running",
    )


# ==========================================
# Health check endpoint
# ==========================================


@app.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    tags=["Health"],
    summary="Check backend health",
)
def health_check() -> HealthResponse:
    """Check whether the backend is responding."""

    return HealthResponse(
        status="healthy",
        service=settings.APP_NAME,
        version=settings.APP_VERSION,
    )


app.include_router(llm_router)


app.include_router(execution_router)


app.include_router(tools_router)


app.include_router(files_router)
app.include_router(finance_ingestion_router)
app.include_router(finance_analytics_router)
app.include_router(finance_forecast_router)
app.include_router(finance_copilot_router)
app.include_router(finance_reviews_router)
app.include_router(documents_router)
app.include_router(ocr_router)
app.include_router(invoice_upload_router)
app.include_router(invoice_batch_router)
app.include_router(invoices_router)
app.include_router(reports_router)
app.include_router(intelligence_router)
app.include_router(knowledge_router)
app.include_router(knowledge_upload_router)
app.include_router(knowledge_management_router)
app.include_router(rag_router)

app.include_router(auth_router)


app.add_middleware(RequestTrackingMiddleware)

app.include_router(audit_logs_router)

app.include_router(security_analytics_router)

app.include_router(security_indicators_router)
