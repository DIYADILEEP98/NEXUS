"""
NEXUS - Autonomous Enterprise AI Agent Platform

Main entry point for the FastAPI backend application.
"""

from fastapi import FastAPI, status
from pydantic import BaseModel

from app.api.exception_handlers import register_exception_handlers
from app.api.health import router as health_router
from app.api.task_exception_handlers import register_task_exception_handlers
from app.api.v1.agents import router as agent_router
from app.api.v1.execution import router as execution_router
from app.api.v1.llm import router as llm_router
from app.api.v1.tasks import router as task_router
from app.api.v1.tools import router as tools_router
from app.core.config import settings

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
