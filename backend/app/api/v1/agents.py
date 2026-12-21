"""
NEXUS - Agent Management REST API.

Provides agent creation, retrieval, updates,
filtering, pagination and lifecycle management.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi import Depends as RBACDepends
from sqlalchemy.orm import Session

from app.api.permissions import require_permissions
from app.api.v1.auth import CurrentUser
from app.core.permissions import Permission
from app.database.dependencies import get_db
from app.models.enums import AgentStatus, AgentType
from app.repositories.scoped_agent import ScopedAgentRepository
from app.schemas import (
    AgentCreate,
    AgentListResponse,
    AgentResponse,
    AgentUpdate,
)
from app.services import AgentService

router = APIRouter(
    prefix="/api/v1/agents",
    tags=["Agents"],
    responses={
        404: {"description": "Agent not found"},
        409: {"description": "Invalid agent state"},
        503: {"description": "Database unavailable"},
    },
)


# ==========================================
# Service Dependency
# ==========================================


def get_agent_service(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> AgentService:
    """Provide an agent service instance."""

    return AgentService(
        db,
        repository=ScopedAgentRepository(db, user),
    )


AgentServiceDependency = Annotated[
    AgentService,
    Depends(get_agent_service),
]


# ==========================================
# Create Agent
# ==========================================


@router.post(
    "",
    response_model=AgentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an AI agent",
    dependencies=[RBACDepends(require_permissions(Permission.AGENT_CREATE))],
)
def create_agent(
    data: AgentCreate,
    service: AgentServiceDependency,
) -> AgentResponse:
    """Register a new AI agent in the inactive state."""

    return service.create_agent(data)


# ==========================================
# List Agents
# ==========================================


@router.get(
    "",
    response_model=AgentListResponse,
    summary="List and search AI agents",
    dependencies=[RBACDepends(require_permissions(Permission.AGENT_READ))],
)
def list_agents(
    service: AgentServiceDependency,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    search: Annotated[
        str | None,
        Query(max_length=200),
    ] = None,
    agent_type: AgentType | None = None,
    status: AgentStatus | None = None,
    department: Annotated[
        str | None,
        Query(max_length=100),
    ] = None,
    include_archived: bool = False,
) -> AgentListResponse:
    """Retrieve filtered and paginated AI agents."""

    return service.list_agents(
        page=page,
        page_size=page_size,
        search=search,
        agent_type=agent_type,
        status=status,
        department=department,
        include_archived=include_archived,
    )


# ==========================================
# Retrieve Agent
# ==========================================


@router.get(
    "/{agent_id}",
    response_model=AgentResponse,
    summary="Retrieve an AI agent",
    dependencies=[RBACDepends(require_permissions(Permission.AGENT_READ))],
)
def get_agent(
    agent_id: UUID,
    service: AgentServiceDependency,
    include_archived: bool = False,
) -> AgentResponse:
    """Retrieve an agent using its UUID."""

    return service.get_agent(
        agent_id,
        include_archived=include_archived,
    )


# ==========================================
# Update Agent
# ==========================================


@router.patch(
    "/{agent_id}",
    response_model=AgentResponse,
    summary="Update an AI agent",
    dependencies=[RBACDepends(require_permissions(Permission.AGENT_UPDATE))],
)
def update_agent(
    agent_id: UUID,
    data: AgentUpdate,
    service: AgentServiceDependency,
) -> AgentResponse:
    """Update explicitly supplied configuration fields."""

    return service.update_agent(agent_id, data)


# ==========================================
# Activate Agent
# ==========================================


@router.post(
    "/{agent_id}/activate",
    response_model=AgentResponse,
    summary="Activate an AI agent",
    dependencies=[RBACDepends(require_permissions(Permission.AGENT_UPDATE))],
)
def activate_agent(
    agent_id: UUID,
    service: AgentServiceDependency,
) -> AgentResponse:
    """Activate an eligible agent."""

    return service.activate_agent(agent_id)


# ==========================================
# Deactivate Agent
# ==========================================


@router.post(
    "/{agent_id}/deactivate",
    response_model=AgentResponse,
    summary="Deactivate an AI agent",
    dependencies=[RBACDepends(require_permissions(Permission.AGENT_UPDATE))],
)
def deactivate_agent(
    agent_id: UUID,
    service: AgentServiceDependency,
) -> AgentResponse:
    """Move an agent into the inactive state."""

    return service.deactivate_agent(agent_id)


# ==========================================
# Disable Agent
# ==========================================


@router.post(
    "/{agent_id}/disable",
    response_model=AgentResponse,
    summary="Disable an AI agent",
    dependencies=[RBACDepends(require_permissions(Permission.AGENT_UPDATE))],
)
def disable_agent(
    agent_id: UUID,
    service: AgentServiceDependency,
) -> AgentResponse:
    """Disable an agent."""

    return service.disable_agent(agent_id)


# ==========================================
# Archive Agent
# ==========================================


@router.post(
    "/{agent_id}/archive",
    response_model=AgentResponse,
    summary="Archive an AI agent",
    dependencies=[RBACDepends(require_permissions(Permission.AGENT_ARCHIVE))],
)
def archive_agent(
    agent_id: UUID,
    service: AgentServiceDependency,
) -> AgentResponse:
    """Archive an agent while preserving its history."""

    return service.archive_agent(agent_id)


# ==========================================
# Restore Agent
# ==========================================


@router.post(
    "/{agent_id}/restore",
    response_model=AgentResponse,
    summary="Restore an archived AI agent",
    dependencies=[RBACDepends(require_permissions(Permission.AGENT_ARCHIVE))],
)
def restore_agent(
    agent_id: UUID,
    service: AgentServiceDependency,
) -> AgentResponse:
    """Restore an archived agent."""

    return service.restore_agent(agent_id)
