"""
NEXUS - Task Service Layer.

Manages task business rules, assignment,
transaction handling and retrieval.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.exceptions import InvalidPaginationError
from app.core.task_exceptions import (
    InvalidTaskStateError,
    TaskAssignmentError,
    TaskDatabaseError,
    TaskNotFoundError,
)
from app.models.agent import Agent
from app.models.enums import (
    AgentStatus,
    TaskPriority,
    TaskStatus,
)
from app.models.task import Task
from app.repositories import AgentRepository, TaskRepository
from app.schemas.task import (
    TaskCreate,
    TaskListResponse,
    TaskResponse,
    TaskSummary,
    TaskUpdate,
)


class TaskService:
    """Manage task-related business operations."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repository = TaskRepository(db)
        self.agent_repository = AgentRepository(db)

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

            raise TaskDatabaseError("Task database operation failed") from error

        except Exception:
            self.db.rollback()
            raise

    # ==========================================
    # Internal Task Retrieval
    # ==========================================

    def _get_task(
        self,
        task_id: UUID,
        *,
        lock: bool = False,
    ) -> Task:
        """Retrieve a task or raise an exception."""

        task = self.repository.get_by_id(
            task_id,
            lock=lock,
        )

        if task is None:
            raise TaskNotFoundError(task_id)

        return task

    # ==========================================
    # Agent Validation
    # ==========================================

    def _validate_agent(
        self,
        agent_id: UUID,
    ) -> Agent:
        """Validate that an agent is available for assignment."""

        agent = self.agent_repository.get_by_id(
            agent_id,
            include_archived=True,
        )

        if agent is None:
            raise TaskAssignmentError("Assigned agent does not exist")

        self.db.refresh(
            agent,
            with_for_update=True,
        )

        if agent.is_archived:
            raise TaskAssignmentError("Archived agents cannot receive tasks")

        if agent.status == AgentStatus.DISABLED:
            raise TaskAssignmentError("Disabled agents cannot receive tasks")

        if agent.status != AgentStatus.ACTIVE:
            raise TaskAssignmentError("Agent must be active before assignment")

        return agent

    # ==========================================
    # Verify Task Editability
    # ==========================================

    @staticmethod
    def _validate_editable(task: Task) -> None:
        """Only pending tasks may be modified."""

        if task.status != TaskStatus.PENDING:
            raise InvalidTaskStateError("Only pending tasks can be modified")

    # ==========================================
    # Create Task
    # ==========================================

    def create_task(
        self,
        data: TaskCreate,
    ) -> TaskResponse:
        """Create a task with optional agent assignment."""

        with self._transaction():
            if data.agent_id is not None:
                self._validate_agent(data.agent_id)

            task = self.repository.create(data)

            result = TaskResponse.model_validate(task)

        return result

    # ==========================================
    # Retrieve Task
    # ==========================================

    def get_task(
        self,
        task_id: UUID,
    ) -> TaskResponse:
        """Retrieve a task by UUID."""

        try:
            task = self._get_task(task_id)

            return TaskResponse.model_validate(task)

        except SQLAlchemyError as error:
            self.db.rollback()

            raise TaskDatabaseError("Unable to retrieve task") from error

    # ==========================================
    # List Tasks
    # ==========================================

    def list_tasks(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        search: str | None = None,
        status: TaskStatus | None = None,
        priority: TaskPriority | None = None,
        agent_id: UUID | None = None,
        unassigned_only: bool = False,
    ) -> TaskListResponse:
        """Retrieve filtered and paginated tasks."""

        if page < 1:
            raise InvalidPaginationError("Page must be at least 1")

        if not 1 <= page_size <= 100:
            raise InvalidPaginationError("Page size must be between 1 and 100")

        if agent_id is not None and unassigned_only:
            raise TaskAssignmentError(
                "Cannot filter by agent and unassigned tasks together"
            )

        try:
            tasks = self.repository.list_tasks(
                page=page,
                page_size=page_size,
                search=search,
                status=status,
                priority=priority,
                agent_id=agent_id,
                unassigned_only=unassigned_only,
            )

            total = self.repository.count(
                search=search,
                status=status,
                priority=priority,
                agent_id=agent_id,
                unassigned_only=unassigned_only,
            )

            return TaskListResponse(
                items=[TaskSummary.model_validate(task) for task in tasks],
                total=total,
                page=page,
                page_size=page_size,
                total_pages=(total + page_size - 1) // page_size,
            )

        except SQLAlchemyError as error:
            self.db.rollback()

            raise TaskDatabaseError("Unable to retrieve tasks") from error

    # ==========================================
    # Update Task
    # ==========================================

    def update_task(
        self,
        task_id: UUID,
        data: TaskUpdate,
    ) -> TaskResponse:
        """Update a pending task."""

        with self._transaction():
            task = self._get_task(
                task_id,
                lock=True,
            )

            self._validate_editable(task)

            updated = self.repository.update(
                task,
                data,
            )

            result = TaskResponse.model_validate(updated)

        return result

    # ==========================================
    # Assign Agent
    # ==========================================

    def assign_agent(
        self,
        task_id: UUID,
        agent_id: UUID,
    ) -> TaskResponse:
        """Assign an active agent to a pending task."""

        with self._transaction():
            task = self._get_task(
                task_id,
                lock=True,
            )

            self._validate_editable(task)

            self._validate_agent(agent_id)

            assigned = self.repository.assign_agent(
                task,
                agent_id,
            )

            result = TaskResponse.model_validate(assigned)

        return result

    # ==========================================
    # Unassign Agent
    # ==========================================

    def unassign_agent(
        self,
        task_id: UUID,
    ) -> TaskResponse:
        """Remove an agent from a pending task."""

        with self._transaction():
            task = self._get_task(
                task_id,
                lock=True,
            )

            self._validate_editable(task)

            updated = self.repository.unassign_agent(task)

            result = TaskResponse.model_validate(updated)

        return result
