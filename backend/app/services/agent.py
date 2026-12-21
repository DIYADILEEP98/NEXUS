"""
NEXUS - Agent Service Layer.

Manages agent business logic, transactions,
lifecycle operations and validation.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.exceptions import (
    AgentArchivedError,
    AgentDatabaseError,
    AgentNotFoundError,
    InvalidAgentStateError,
    InvalidPaginationError,
)
from app.models.agent import Agent
from app.models.enums import AgentStatus, AgentType
from app.repositories import AgentRepository
from app.schemas import (
    AgentCreate,
    AgentListResponse,
    AgentResponse,
    AgentSummary,
    AgentUpdate,
)


class AgentService:
    """Manage AI agent business operations."""

    def __init__(
        self,
        db: Session,
        *,
        repository: AgentRepository | None = None,
    ) -> None:
        self.db = db
        self.repository = repository if repository is not None else AgentRepository(db)

    # ==========================================
    # Transaction Management
    # ==========================================

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        """Commit successful operations and rollback failures."""

        try:
            yield
            self.db.commit()

        except SQLAlchemyError as error:
            self.db.rollback()

            raise AgentDatabaseError("Agent database operation failed") from error

        except Exception:
            self.db.rollback()
            raise

    # ==========================================
    # Internal Agent Retrieval
    # ==========================================

    def _get_agent(
        self,
        agent_id: UUID,
        *,
        include_archived: bool = False,
        lock: bool = False,
    ) -> Agent:
        """Retrieve an agent or raise a business exception."""

        agent = self.repository.get_by_id(
            agent_id,
            include_archived=True,
        )

        if agent is None:
            raise AgentNotFoundError(agent_id)

        if lock:
            self.db.refresh(agent, with_for_update=True)

        if agent.is_archived and not include_archived:
            raise AgentArchivedError(agent_id)

        return agent

    # ==========================================
    # Create Agent
    # ==========================================

    def create_agent(
        self,
        data: AgentCreate,
    ) -> AgentResponse:
        """Create a new agent."""

        with self._transaction():
            agent = self.repository.create(data)

            result = AgentResponse.model_validate(agent)

        return result

    # ==========================================
    # Retrieve Agent
    # ==========================================

    def get_agent(
        self,
        agent_id: UUID,
        *,
        include_archived: bool = False,
    ) -> AgentResponse:
        """Retrieve an individual agent."""

        try:
            agent = self._get_agent(
                agent_id,
                include_archived=include_archived,
            )

            return AgentResponse.model_validate(agent)

        except SQLAlchemyError as error:
            self.db.rollback()

            raise AgentDatabaseError("Unable to retrieve agent") from error

    # ==========================================
    # List Agents
    # ==========================================

    def list_agents(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        search: str | None = None,
        agent_type: AgentType | None = None,
        status: AgentStatus | None = None,
        department: str | None = None,
        include_archived: bool = False,
    ) -> AgentListResponse:
        """Retrieve filtered and paginated agents."""

        if page < 1:
            raise InvalidPaginationError("Page must be greater than or equal to 1")

        if not 1 <= page_size <= 100:
            raise InvalidPaginationError("Page size must be between 1 and 100")

        try:
            agents = self.repository.list_agents(
                page=page,
                page_size=page_size,
                search=search,
                agent_type=agent_type,
                status=status,
                department=department,
                include_archived=include_archived,
            )

            total = self.repository.count(
                search=search,
                agent_type=agent_type,
                status=status,
                department=department,
                include_archived=include_archived,
            )

            return AgentListResponse(
                items=[AgentSummary.model_validate(agent) for agent in agents],
                total=total,
                page=page,
                page_size=page_size,
                total_pages=(total + page_size - 1) // page_size,
            )

        except SQLAlchemyError as error:
            self.db.rollback()

            raise AgentDatabaseError("Unable to retrieve agents") from error

    # ==========================================
    # Update Agent
    # ==========================================

    def update_agent(
        self,
        agent_id: UUID,
        data: AgentUpdate,
    ) -> AgentResponse:
        """Update an existing agent configuration."""

        with self._transaction():
            agent = self._get_agent(
                agent_id,
                lock=True,
            )

            if (
                agent.status == AgentStatus.DISABLED
                and data.status == AgentStatus.ACTIVE
            ):
                raise InvalidAgentStateError(
                    "Disabled agents must be re-enabled before activation"
                )

            updated = self.repository.update(agent, data)

            result = AgentResponse.model_validate(updated)

        return result

    # ==========================================
    # Activate Agent
    # ==========================================

    def activate_agent(
        self,
        agent_id: UUID,
    ) -> AgentResponse:
        """Activate an available agent."""

        return self.update_agent(
            agent_id,
            AgentUpdate(status=AgentStatus.ACTIVE),
        )

    # ==========================================
    # Deactivate Agent
    # ==========================================

    def deactivate_agent(
        self,
        agent_id: UUID,
    ) -> AgentResponse:
        """Move an agent into the inactive state."""

        return self.update_agent(
            agent_id,
            AgentUpdate(status=AgentStatus.INACTIVE),
        )

    # ==========================================
    # Disable Agent
    # ==========================================

    def disable_agent(
        self,
        agent_id: UUID,
    ) -> AgentResponse:
        """Disable an agent."""

        return self.update_agent(
            agent_id,
            AgentUpdate(status=AgentStatus.DISABLED),
        )

    # ==========================================
    # Archive Agent
    # ==========================================

    def archive_agent(
        self,
        agent_id: UUID,
    ) -> AgentResponse:
        """Archive an agent while preserving its records."""

        with self._transaction():
            agent = self._get_agent(
                agent_id,
                include_archived=True,
                lock=True,
            )

            archived = self.repository.archive(agent)

            result = AgentResponse.model_validate(archived)

        return result

    # ==========================================
    # Restore Agent
    # ==========================================

    def restore_agent(
        self,
        agent_id: UUID,
    ) -> AgentResponse:
        """Restore an archived agent."""

        with self._transaction():
            agent = self._get_agent(
                agent_id,
                include_archived=True,
                lock=True,
            )

            restored = self.repository.restore(agent)

            result = AgentResponse.model_validate(restored)

        return result
