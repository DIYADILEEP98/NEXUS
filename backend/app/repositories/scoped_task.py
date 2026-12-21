"""NEXUS - Authenticated task repository."""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import Permission, permission_service
from app.core.query_policy import query_policy
from app.models.task import Task
from app.models.user import UserRole
from app.repositories.task import TaskRepository
from app.schemas.auth import UserResponse
from app.schemas.task import TaskCreate


class ScopedTaskRepository(TaskRepository):
    """Restrict task access by role, department and ownership."""

    def __init__(self, db: Session, user: UserResponse) -> None:
        super().__init__(db)
        self.user = user

    def _scope(self, statement):
        return query_policy.apply(
            statement,
            self.user,
            Permission.TASK_READ,
            department_column=Task.department,
            owner_column=Task.owner_id,
            assigned_column=Task.assigned_user_id,
        )

    def create(self, data: TaskCreate) -> Task:
        if (
            not self.user.is_active
            or not self.user.is_verified
            or not permission_service.has_permission(
                self.user.role,
                Permission.TASK_CREATE,
            )
        ):
            raise HTTPException(
                status_code=403,
                detail="Task creation denied.",
            )

        if self.user.role != UserRole.ADMIN and (
            not self.user.department or not self.user.department.strip()
        ):
            raise HTTPException(
                status_code=403,
                detail="Department assignment required.",
            )

        values = data.model_dump(exclude={"owner_id", "assigned_user_id", "department"})

        task = Task(
            **values,
            owner_id=self.user.id,
            assigned_user_id=None,
            department=self.user.department,
        )

        return self._save(task)

    def get_by_id(
        self,
        task_id: UUID,
        *,
        lock: bool = False,
    ) -> Task | None:
        statement = self._scope(select(Task).where(Task.id == task_id))

        if lock:
            statement = statement.with_for_update().execution_options(
                populate_existing=True
            )

        return self.db.scalar(statement)

    def _build_query(self, **kwargs):
        return self._scope(super()._build_query(**kwargs))
