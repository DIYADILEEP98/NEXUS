"""
NEXUS - Agent Repository.

Provides database operations for AI agent management,
filtering, pagination and archival.
"""

from uuid import UUID

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.enums import AgentStatus, AgentType
from app.schemas.agent import AgentCreate, AgentUpdate


class AgentRepository:
    """Database access layer for AI agents."""

    def __init__(self, db: Session) -> None:
        """Initialize the repository with a database session."""

        self.db = db

    # ==========================================
    # Create Agent
    # ==========================================

    def create(self, data: AgentCreate) -> Agent:
        """Create and persist a new AI agent."""

        agent = Agent(**data.model_dump())

        self.db.add(agent)
        self.db.flush()
        self.db.refresh(agent)

        return agent

    # ==========================================
    # Retrieve Agent
    # ==========================================

    def get_by_id(
        self,
        agent_id: UUID,
        *,
        include_archived: bool = False,
    ) -> Agent | None:
        """Retrieve an agent by its unique identifier."""

        query = select(Agent).where(Agent.id == agent_id)

        if not include_archived:
            query = query.where(Agent.is_archived.is_(False))

        return self.db.scalar(query)

    # ==========================================
    # Shared Query Filters
    # ==========================================

    def _build_query(
        self,
        *,
        search: str | None = None,
        agent_type: AgentType | None = None,
        status: AgentStatus | None = None,
        department: str | None = None,
        include_archived: bool = False,
    ) -> Select[tuple[Agent]]:
        """Build a reusable filtered agent query."""

        query = select(Agent)

        if not include_archived:
            query = query.where(Agent.is_archived.is_(False))

        if agent_type is not None:
            query = query.where(Agent.agent_type == agent_type)

        if status is not None:
            query = query.where(Agent.status == status)

        if department and department.strip():
            query = query.where(
                func.lower(Agent.department) == department.strip().lower()
            )

        if search and search.strip():
            search_term = search.strip()

            query = query.where(
                or_(
                    Agent.name.icontains(
                        search_term,
                        autoescape=True,
                    ),
                    Agent.description.icontains(
                        search_term,
                        autoescape=True,
                    ),
                    Agent.department.icontains(
                        search_term,
                        autoescape=True,
                    ),
                )
            )

        return query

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
    ) -> list[Agent]:
        """Retrieve filtered and paginated agents."""

        if page < 1:
            raise ValueError("Page must be greater than or equal to 1")

        if not 1 <= page_size <= 100:
            raise ValueError("Page size must be between 1 and 100")

        query = self._build_query(
            search=search,
            agent_type=agent_type,
            status=status,
            department=department,
            include_archived=include_archived,
        )

        offset = (page - 1) * page_size

        query = (
            query.order_by(
                Agent.created_at.desc(),
                Agent.id.desc(),
            )
            .offset(offset)
            .limit(page_size)
        )

        return list(self.db.scalars(query).all())

    # ==========================================
    # Count Agents
    # ==========================================

    def count(
        self,
        *,
        search: str | None = None,
        agent_type: AgentType | None = None,
        status: AgentStatus | None = None,
        department: str | None = None,
        include_archived: bool = False,
    ) -> int:
        """Count agents matching the supplied filters."""

        query = self._build_query(
            search=search,
            agent_type=agent_type,
            status=status,
            department=department,
            include_archived=include_archived,
        )

        count_query = select(func.count()).select_from(query.subquery())

        return self.db.execute(count_query).scalar_one()

    # ==========================================
    # Update Agent
    # ==========================================

    def update(
        self,
        agent: Agent,
        data: AgentUpdate,
    ) -> Agent:
        """Update explicitly supplied agent fields."""

        if agent.is_archived:
            raise ValueError("Archived agents cannot be updated")

        update_data = data.model_dump(exclude_unset=True)

        for field, value in update_data.items():
            setattr(agent, field, value)

        self.db.flush()
        self.db.refresh(agent)

        return agent

    # ==========================================
    # Archive Agent
    # ==========================================

    def archive(self, agent: Agent) -> Agent:
        """Archive an agent without deleting its records."""

        if agent.is_archived:
            return agent

        agent.is_archived = True
        agent.status = AgentStatus.INACTIVE

        self.db.flush()
        self.db.refresh(agent)

        return agent

    # ==========================================
    # Restore Agent
    # ==========================================

    def restore(self, agent: Agent) -> Agent:
        """Restore an archived agent in inactive state."""

        if not agent.is_archived:
            return agent

        agent.is_archived = False
        agent.status = AgentStatus.INACTIVE

        self.db.flush()
        self.db.refresh(agent)

        return agent
