"""
NEXUS - Agent Service Integration Tests.

Verifies business rules, agent lifecycle management,
transaction handling and database failure recovery.
"""

from unittest.mock import patch
from uuid import uuid4

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.core.exceptions import (
    AgentArchivedError,
    AgentDatabaseError,
    AgentNotFoundError,
    InvalidAgentStateError,
    InvalidPaginationError,
)
from app.models.enums import AgentStatus, AgentType
from app.schemas import AgentCreate, AgentUpdate
from app.services import AgentService

# ==========================================
# Shared Fixtures
# ==========================================


@pytest.fixture
def service(db_session):
    return AgentService(db_session)


@pytest.fixture
def agent(service):
    return service.create_agent(
        AgentCreate(
            name=f"Research Agent {uuid4().hex}",
            agent_type=AgentType.RESEARCH,
            department="Sales",
            description="Business intelligence research",
        )
    )


# ==========================================
# Agent Creation and Retrieval
# ==========================================


def test_service_create_agent(service):
    result = service.create_agent(
        AgentCreate(
            name="Financial Intelligence Agent",
            agent_type=AgentType.FINANCE,
            department="Finance",
        )
    )

    assert result.id is not None
    assert result.status == AgentStatus.INACTIVE
    assert result.requires_approval is True
    assert result.is_archived is False

    saved = service.get_agent(result.id)

    assert saved.name == result.name
    assert saved.agent_type == AgentType.FINANCE


# ==========================================
# Agent Update
# ==========================================


def test_service_update_agent(service, agent):
    result = service.update_agent(
        agent.id,
        AgentUpdate(
            name="Advanced Research Agent",
            temperature=0.8,
            max_steps=30,
        ),
    )

    assert result.name == "Advanced Research Agent"
    assert result.temperature == pytest.approx(0.8)
    assert result.max_steps == 30
    assert result.department == "Sales"

    saved = service.get_agent(agent.id)

    assert saved.name == result.name


# ==========================================
# Agent Lifecycle
# ==========================================


def test_service_agent_lifecycle(service, agent):
    activated = service.activate_agent(agent.id)

    assert activated.status == AgentStatus.ACTIVE

    deactivated = service.deactivate_agent(agent.id)

    assert deactivated.status == AgentStatus.INACTIVE

    disabled = service.disable_agent(agent.id)

    assert disabled.status == AgentStatus.DISABLED


def test_disabled_agent_activation_rejected(
    service,
    agent,
):
    service.disable_agent(agent.id)

    with pytest.raises(InvalidAgentStateError):
        service.activate_agent(agent.id)

    saved = service.get_agent(agent.id)

    assert saved.status == AgentStatus.DISABLED


def test_service_archive_and_restore(service, agent):
    service.activate_agent(agent.id)

    archived = service.archive_agent(agent.id)

    assert archived.is_archived is True
    assert archived.status == AgentStatus.INACTIVE

    with pytest.raises(AgentArchivedError):
        service.get_agent(agent.id)

    with pytest.raises(AgentArchivedError):
        service.update_agent(
            agent.id,
            AgentUpdate(name="Blocked Update"),
        )

    retrieved = service.get_agent(
        agent.id,
        include_archived=True,
    )

    assert retrieved.is_archived is True

    restored = service.restore_agent(agent.id)

    assert restored.is_archived is False
    assert restored.status == AgentStatus.INACTIVE


# ==========================================
# Pagination and Filtering
# ==========================================


def test_service_pagination(service):
    marker = uuid4().hex

    for index in range(5):
        service.create_agent(
            AgentCreate(
                name=f"Service {marker} {index}",
                agent_type=AgentType.RESEARCH,
                department="Sales",
            )
        )

    result = service.list_agents(
        search=marker,
        department="Sales",
        agent_type=AgentType.RESEARCH,
        page=1,
        page_size=2,
    )

    assert result.total == 5
    assert result.total_pages == 3
    assert result.page == 1
    assert result.page_size == 2
    assert len(result.items) == 2


@pytest.mark.parametrize(
    ("page", "page_size"),
    [
        (0, 20),
        (1, 0),
        (1, 101),
    ],
)
def test_service_invalid_pagination(
    service,
    page,
    page_size,
):
    with pytest.raises(InvalidPaginationError):
        service.list_agents(
            page=page,
            page_size=page_size,
        )


# ==========================================
# Missing Agent
# ==========================================


def test_service_agent_not_found(service):
    missing_id = uuid4()

    with pytest.raises(AgentNotFoundError) as error:
        service.get_agent(missing_id)

    assert error.value.agent_id == missing_id


# ==========================================
# Database Failure Simulation
# ==========================================


def test_service_create_database_failure(
    service,
    db_session,
):
    with (
        patch.object(
            service.repository,
            "create",
            side_effect=SQLAlchemyError("Simulated database failure"),
        ),
        patch.object(
            db_session,
            "rollback",
            wraps=db_session.rollback,
        ) as rollback,
        pytest.raises(AgentDatabaseError),
    ):
        service.create_agent(
            AgentCreate(
                name="Failure Test Agent",
                agent_type=AgentType.RESEARCH,
            )
        )

    rollback.assert_called_once()


def test_service_retrieval_database_failure(service):
    with (
        patch.object(
            service.repository,
            "get_by_id",
            side_effect=SQLAlchemyError("Database unavailable"),
        ),
        pytest.raises(AgentDatabaseError),
    ):
        service.get_agent(uuid4())


def test_service_listing_database_failure(service):
    with (
        patch.object(
            service.repository,
            "list_agents",
            side_effect=SQLAlchemyError("Database unavailable"),
        ),
        pytest.raises(AgentDatabaseError),
    ):
        service.list_agents()


# ==========================================
# Transaction Rollback
# ==========================================


def test_service_commit_failure_rollback(
    service,
    db_session,
):
    marker = uuid4().hex

    with (
        patch.object(
            db_session,
            "commit",
            side_effect=SQLAlchemyError("Simulated commit failure"),
        ),
        pytest.raises(AgentDatabaseError),
    ):
        service.create_agent(
            AgentCreate(
                name=f"Rollback Test {marker}",
                agent_type=AgentType.RESEARCH,
            )
        )

    result = service.list_agents(search=marker)

    assert result.total == 0
    assert result.items == []
