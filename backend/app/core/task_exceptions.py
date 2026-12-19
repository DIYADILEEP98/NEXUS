"""NEXUS task management exceptions."""

from uuid import UUID

from app.core.exceptions import NexusError


class TaskNotFoundError(NexusError):
    """Raised when a task cannot be found."""

    def __init__(self, task_id: UUID):
        self.task_id = task_id
        super().__init__(f"Task {task_id} was not found")


class InvalidTaskStateError(NexusError):
    """Raised when a task operation is invalid."""


class TaskAssignmentError(NexusError):
    """Raised when agent assignment fails."""


class TaskRetryLimitError(NexusError):
    """Raised when the retry limit is reached."""


class TaskApprovalError(NexusError):
    """Raised when an approval decision is invalid."""


class TaskDatabaseError(NexusError):
    """Raised when a task database operation fails."""
