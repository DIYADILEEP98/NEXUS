"""NEXUS - Secure task lifecycle and execution services."""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.user import UserRole
from app.repositories.scoped_agent import ScopedAgentRepository
from app.repositories.scoped_task import ScopedTaskRepository
from app.schemas.auth import UserResponse
from app.services.task_execution import TaskExecutionService
from app.services.task_lifecycle import TaskLifecycleService


class AssignmentAgentRepository(ScopedAgentRepository):
    """Lock authorized agents during task operations."""

    def get_by_id(self, agent_id, *, include_archived=False):
        statement = select(Agent).where(Agent.id == agent_id)

        if not include_archived:
            statement = statement.where(Agent.is_archived.is_(False))

        statement = (
            self._scope(statement)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        return self.db.scalar(statement)


class TaskSecurityMixin:
    """Apply authenticated repositories to task operations."""

    def __init__(self, db: Session, user: UserResponse):
        super().__init__(db)

        if not user.is_active or not user.is_verified:
            raise HTTPException(
                status_code=403,
                detail="Account access denied.",
            )

        self.user = user
        self.repository = ScopedTaskRepository(db, user)
        self.agent_repository = AssignmentAgentRepository(db, user)

    def _validate_agent(self, agent_id):
        agent = super()._validate_agent(agent_id)

        if (
            self.user.role != UserRole.ADMIN
            and agent.department != self.user.department
        ):
            raise HTTPException(
                status_code=403,
                detail="Cross-department assignment denied.",
            )

        return agent


class ScopedTaskLifecycleService(
    TaskSecurityMixin,
    TaskLifecycleService,
):
    """Authenticated task lifecycle operations."""


class ScopedTaskExecutionService(
    TaskSecurityMixin,
    TaskExecutionService,
):
    """Authenticated AI task execution."""
