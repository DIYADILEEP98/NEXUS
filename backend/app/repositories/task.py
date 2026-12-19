"""
NEXUS - Task Repository.

Provides database operations for task management,
assignment, filtering and execution tracking.
"""

from datetime import UTC, datetime
from uuid import UUID

from pydantic import JsonValue
from sqlalchemy import Select, case, func, or_, select
from sqlalchemy.orm import Session

from app.models.enums import TaskPriority, TaskStatus
from app.models.task import Task
from app.schemas.task import TaskCreate, TaskUpdate


class TaskRepository:
    """Database access layer for task management."""

    def __init__(self, db: Session) -> None:
        self.db = db

    # ==========================================
    # Persist Changes
    # ==========================================

    def _save(self, task: Task) -> Task:
        """Flush changes and refresh database values."""

        self.db.add(task)
        self.db.flush()
        self.db.refresh(task)

        return task

    # ==========================================
    # Create Task
    # ==========================================

    def create(self, data: TaskCreate) -> Task:
        """Create a new task."""

        task = Task(**data.model_dump())

        return self._save(task)

    # ==========================================
    # Retrieve Task
    # ==========================================

    def get_by_id(
        self,
        task_id: UUID,
        *,
        lock: bool = False,
    ) -> Task | None:
        """Retrieve a task with optional row locking."""

        query = select(Task).where(Task.id == task_id)

        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)

        return self.db.scalar(query)

    # ==========================================
    # Shared Query Filters
    # ==========================================

    def _build_query(
        self,
        *,
        search: str | None = None,
        status: TaskStatus | None = None,
        priority: TaskPriority | None = None,
        agent_id: UUID | None = None,
        unassigned_only: bool = False,
    ) -> Select[tuple[Task]]:
        """Build a filtered task query."""

        query = select(Task)

        if status is not None:
            query = query.where(Task.status == status)

        if priority is not None:
            query = query.where(Task.priority == priority)

        if agent_id is not None:
            query = query.where(Task.agent_id == agent_id)

        if unassigned_only:
            query = query.where(Task.agent_id.is_(None))

        if search and search.strip():
            term = search.strip()

            query = query.where(
                or_(
                    Task.title.icontains(
                        term,
                        autoescape=True,
                    ),
                    Task.description.icontains(
                        term,
                        autoescape=True,
                    ),
                )
            )

        return query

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
    ) -> list[Task]:
        """Retrieve tasks ordered by priority and age."""

        if page < 1:
            raise ValueError("Page must be at least 1")

        if not 1 <= page_size <= 100:
            raise ValueError("Page size must be between 1 and 100")

        query = self._build_query(
            search=search,
            status=status,
            priority=priority,
            agent_id=agent_id,
            unassigned_only=unassigned_only,
        )

        priority_order = case(
            (Task.priority == TaskPriority.CRITICAL, 1),
            (Task.priority == TaskPriority.HIGH, 2),
            (Task.priority == TaskPriority.MEDIUM, 3),
            (Task.priority == TaskPriority.LOW, 4),
            else_=5,
        )

        query = (
            query.order_by(
                priority_order,
                Task.created_at.asc(),
                Task.id.asc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )

        return list(self.db.scalars(query).all())

    # ==========================================
    # Count Tasks
    # ==========================================

    def count(
        self,
        *,
        search: str | None = None,
        status: TaskStatus | None = None,
        priority: TaskPriority | None = None,
        agent_id: UUID | None = None,
        unassigned_only: bool = False,
    ) -> int:
        """Count tasks matching supplied filters."""

        query = self._build_query(
            search=search,
            status=status,
            priority=priority,
            agent_id=agent_id,
            unassigned_only=unassigned_only,
        )

        count_query = select(func.count()).select_from(query.subquery())

        return self.db.execute(count_query).scalar_one()

    # ==========================================
    # Update Task
    # ==========================================

    def update(
        self,
        task: Task,
        data: TaskUpdate,
    ) -> Task:
        """Update explicitly supplied task fields."""

        changes = data.model_dump(exclude_unset=True)

        for field, value in changes.items():
            setattr(task, field, value)

        return self._save(task)

    # ==========================================
    # Assign Agent
    # ==========================================

    def assign_agent(
        self,
        task: Task,
        agent_id: UUID,
    ) -> Task:
        """Assign a task to an agent."""

        task.agent_id = agent_id

        return self._save(task)

    # ==========================================
    # Unassign Agent
    # ==========================================

    def unassign_agent(self, task: Task) -> Task:
        """Remove an agent assignment."""

        task.agent_id = None

        return self._save(task)

    # ==========================================
    # Queue Task
    # ==========================================

    def mark_queued(self, task: Task) -> Task:
        """Move a task into the execution queue."""

        task.status = TaskStatus.QUEUED

        return self._save(task)

    # ==========================================
    # Start Task Execution
    # ==========================================

    def mark_running(self, task: Task) -> Task:
        """Record task execution start."""

        task.status = TaskStatus.RUNNING

        if task.started_at is None:
            task.started_at = datetime.now(UTC)

        task.completed_at = None

        return self._save(task)

    # ==========================================
    # Request Human Approval
    # ==========================================

    def mark_awaiting_approval(
        self,
        task: Task,
    ) -> Task:
        """Pause execution for human approval."""

        task.status = TaskStatus.AWAITING_APPROVAL

        return self._save(task)

    # ==========================================
    # Complete Task
    # ==========================================

    def mark_completed(
        self,
        task: Task,
        output_data: dict[str, JsonValue],
    ) -> Task:
        """Store successful execution results."""

        task.status = TaskStatus.COMPLETED
        task.output_data = output_data
        task.error_message = None
        task.completed_at = datetime.now(UTC)

        return self._save(task)

    # ==========================================
    # Failed Task
    # ==========================================

    def mark_failed(
        self,
        task: Task,
        error_message: str,
    ) -> Task:
        """Record task execution failure."""

        task.status = TaskStatus.FAILED
        task.error_message = error_message
        task.completed_at = datetime.now(UTC)

        return self._save(task)

    # ==========================================
    # Cancel Task
    # ==========================================

    def cancel(
        self,
        task: Task,
        reason: str,
    ) -> Task:
        """Record task cancellation."""

        task.status = TaskStatus.CANCELLED
        task.error_message = reason
        task.completed_at = datetime.now(UTC)

        return self._save(task)

    # ==========================================
    # Retry Task
    # ==========================================

    def retry(self, task: Task) -> Task:
        """Prepare a failed task for another attempt."""

        task.retry_count += 1
        task.status = TaskStatus.QUEUED
        task.error_message = None
        task.output_data = None
        task.started_at = None
        task.completed_at = None

        return self._save(task)
