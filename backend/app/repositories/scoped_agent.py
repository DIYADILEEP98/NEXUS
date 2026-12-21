"""NEXUS - Department-scoped agent repository."""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AgentNotFoundError
from app.core.permissions import Permission, permission_service
from app.core.query_policy import query_policy
from app.models.agent import Agent
from app.models.user import UserRole
from app.repositories.agent import AgentRepository
from app.schemas.agent import AgentCreate, AgentUpdate
from app.schemas.auth import UserResponse


class ScopedAgentRepository(AgentRepository):
    """Enforce authenticated resource ownership."""

    def __init__(
        self,
        db: Session,
        user: UserResponse,
    ) -> None:
        super().__init__(db)
        self.user = user

    def _scope(
        self,
        statement,
        permission: Permission = Permission.AGENT_READ,
    ):
        return query_policy.apply(
            statement,
            self.user,
            permission,
            department_column=Agent.department,
            owner_column=Agent.owner_id,
            assigned_column=Agent.assigned_user_id,
        )

    def _validate_department(
        self,
        department: str | None,
    ) -> str | None:
        if self.user.role == UserRole.ADMIN:
            return department

        if not self.user.department or not self.user.department.strip():
            raise HTTPException(
                status_code=403,
                detail="Department assignment required.",
            )

        if department is not None and department != self.user.department:
            raise HTTPException(
                status_code=403,
                detail="Cross-department access denied.",
            )

        return self.user.department

    def create(self, data: AgentCreate) -> Agent:
        if (
            not self.user.is_active
            or not self.user.is_verified
            or not permission_service.has_permission(
                self.user.role,
                Permission.AGENT_CREATE,
            )
        ):
            raise HTTPException(
                status_code=403,
                detail="Agent creation denied.",
            )

        values = data.model_dump(exclude={"owner_id", "assigned_user_id"})

        values["department"] = self._validate_department(data.department)

        agent = Agent(
            **values,
            owner_id=self.user.id,
            assigned_user_id=None,
        )

        self.db.add(agent)
        self.db.flush()
        self.db.refresh(agent)

        return agent

    def get_by_id(
        self,
        agent_id: UUID,
        *,
        include_archived: bool = False,
    ) -> Agent | None:
        statement = select(Agent).where(Agent.id == agent_id)

        if not include_archived:
            statement = statement.where(Agent.is_archived.is_(False))

        return self.db.scalar(self._scope(statement))

    def _build_query(self, **kwargs):
        statement = super()._build_query(**kwargs)

        return self._scope(statement)

    def _lock_authorized(
        self,
        agent_id: UUID,
        permission: Permission,
    ) -> Agent:
        statement = (
            select(Agent)
            .where(Agent.id == agent_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        agent = self.db.scalar(self._scope(statement, permission))

        if agent is None:
            raise AgentNotFoundError(agent_id)

        return agent

    def update(
        self,
        agent: Agent,
        data: AgentUpdate,
    ) -> Agent:
        agent = self._lock_authorized(
            agent.id,
            Permission.AGENT_UPDATE,
        )

        if "department" in data.model_fields_set:
            if self.user.role != UserRole.ADMIN:
                if data.department != self.user.department:
                    raise HTTPException(
                        status_code=403,
                        detail="Department reassignment denied.",
                    )

        return super().update(agent, data)

    def archive(self, agent: Agent) -> Agent:
        agent = self._lock_authorized(
            agent.id,
            Permission.AGENT_ARCHIVE,
        )

        return super().archive(agent)

    def restore(self, agent: Agent) -> Agent:
        agent = self._lock_authorized(
            agent.id,
            Permission.AGENT_ARCHIVE,
        )

        return super().restore(agent)
