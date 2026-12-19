"""
NEXUS - Task Lifecycle Service.

Coordinates task state transitions, execution,
approval, cancellation and retry management.
"""

from uuid import UUID

from pydantic import JsonValue

from app.core.task_exceptions import (
    InvalidTaskStateError,
    TaskApprovalError,
    TaskAssignmentError,
)
from app.models.enums import TaskStatus
from app.models.task import Task
from app.schemas.task import (
    TaskApproval,
    TaskCancellation,
    TaskResponse,
)
from app.services.task import TaskService
from app.workflows.task_state_machine import TaskStateMachine


class TaskLifecycleService(TaskService):
    """Manage transactional task lifecycle operations."""

    # ==========================================
    # Transition Validation
    # ==========================================

    def _validate_transition(
        self,
        task: Task,
        target: TaskStatus,
    ) -> None:
        """Validate a state transition."""

        TaskStateMachine.validate_transition(
            current=task.status,
            target=target,
            retry_count=task.retry_count,
        )

    # ==========================================
    # Execution Eligibility
    # ==========================================

    def _validate_execution_agent(self, task: Task):
        """Ensure an active agent is assigned."""

        if task.agent_id is None:
            raise TaskAssignmentError("Task must have an assigned agent")

        return self._validate_agent(task.agent_id)

    # ==========================================
    # Queue Task
    # ==========================================

    def queue_task(self, task_id: UUID) -> TaskResponse:
        """Queue a pending task for execution."""

        with self._transaction():
            task = self._get_task(
                task_id,
                lock=True,
            )

            if task.status != TaskStatus.PENDING:
                raise InvalidTaskStateError("Only pending tasks can be queued")

            self._validate_transition(
                task,
                TaskStatus.QUEUED,
            )

            self._validate_execution_agent(task)

            queued = self.repository.mark_queued(task)

            result = TaskResponse.model_validate(queued)

        return result

    # ==========================================
    # Start Task
    # ==========================================

    def start_task(self, task_id: UUID) -> TaskResponse:
        """Start execution of a queued task."""

        with self._transaction():
            task = self._get_task(
                task_id,
                lock=True,
            )

            if task.status != TaskStatus.QUEUED:
                raise InvalidTaskStateError("Only queued tasks can be started")

            self._validate_transition(
                task,
                TaskStatus.RUNNING,
            )

            self._validate_execution_agent(task)

            running = self.repository.mark_running(task)

            result = TaskResponse.model_validate(running)

        return result

    # ==========================================
    # Request Human Approval
    # ==========================================

    def request_approval(
        self,
        task_id: UUID,
        proposed_output: dict[str, JsonValue],
    ) -> TaskResponse:
        """Submit proposed results for human review."""

        with self._transaction():
            task = self._get_task(
                task_id,
                lock=True,
            )

            self._validate_transition(
                task,
                TaskStatus.AWAITING_APPROVAL,
            )

            self._validate_execution_agent(task)

            if not proposed_output:
                raise TaskApprovalError("Approval requires proposed output")

            task.output_data = proposed_output

            pending = self.repository.mark_awaiting_approval(task)

            result = TaskResponse.model_validate(pending)

        return result

    # ==========================================
    # Approve Task
    # ==========================================

    def approve_task(
        self,
        task_id: UUID,
        decision: TaskApproval,
    ) -> TaskResponse:
        """Approve the stored proposal and finalize results."""

        with self._transaction():
            task = self._get_task(
                task_id,
                lock=True,
            )

            if task.status != TaskStatus.AWAITING_APPROVAL:
                raise TaskApprovalError("Task is not awaiting approval")

            if not decision.approved:
                raise TaskApprovalError("Approval decision must be true")

            if not task.output_data:
                raise TaskApprovalError("No proposed output available")

            self._validate_execution_agent(task)

            self._validate_transition(
                task,
                TaskStatus.RUNNING,
            )

            approved_output = dict(task.output_data)

            running = self.repository.mark_running(task)

            self._validate_transition(
                running,
                TaskStatus.COMPLETED,
            )

            completed = self.repository.mark_completed(
                running,
                approved_output,
            )

            result = TaskResponse.model_validate(completed)

        return result

    # ==========================================
    # Reject Task
    # ==========================================

    def reject_task(
        self,
        task_id: UUID,
        decision: TaskApproval,
    ) -> TaskResponse:
        """Reject proposed results and cancel execution."""

        with self._transaction():
            task = self._get_task(
                task_id,
                lock=True,
            )

            if task.status != TaskStatus.AWAITING_APPROVAL:
                raise TaskApprovalError("Task is not awaiting approval")

            if decision.approved:
                raise TaskApprovalError("Rejection decision must be false")

            if not decision.comments:
                raise TaskApprovalError("Rejection requires an explanation")

            self._validate_transition(
                task,
                TaskStatus.CANCELLED,
            )

            task.output_data = None

            cancelled = self.repository.cancel(
                task,
                decision.comments,
            )

            result = TaskResponse.model_validate(cancelled)

        return result

    # ==========================================
    # Complete Task
    # ==========================================

    def complete_task(
        self,
        task_id: UUID,
        output_data: dict[str, JsonValue],
    ) -> TaskResponse:
        """Complete a task that does not require approval."""

        with self._transaction():
            task = self._get_task(
                task_id,
                lock=True,
            )

            self._validate_transition(
                task,
                TaskStatus.COMPLETED,
            )

            agent = self._validate_execution_agent(task)

            if agent.requires_approval:
                raise TaskApprovalError("Human approval is required before completion")

            completed = self.repository.mark_completed(
                task,
                output_data,
            )

            result = TaskResponse.model_validate(completed)

        return result

    # ==========================================
    # Record Failure
    # ==========================================

    def fail_task(
        self,
        task_id: UUID,
        error_message: str,
    ) -> TaskResponse:
        """Record unsuccessful execution."""

        if not error_message.strip():
            raise ValueError("Error message cannot be empty")

        with self._transaction():
            task = self._get_task(
                task_id,
                lock=True,
            )

            self._validate_transition(
                task,
                TaskStatus.FAILED,
            )

            failed = self.repository.mark_failed(
                task,
                error_message.strip(),
            )

            result = TaskResponse.model_validate(failed)

        return result

    # ==========================================
    # Retry Task
    # ==========================================

    def retry_task(self, task_id: UUID) -> TaskResponse:
        """Retry a failed task within the retry limit."""

        with self._transaction():
            task = self._get_task(
                task_id,
                lock=True,
            )

            if task.status != TaskStatus.FAILED:
                raise InvalidTaskStateError("Only failed tasks can be retried")

            self._validate_transition(
                task,
                TaskStatus.QUEUED,
            )

            self._validate_execution_agent(task)

            retried = self.repository.retry(task)

            result = TaskResponse.model_validate(retried)

        return result

    # ==========================================
    # Cancel Task
    # ==========================================

    def cancel_task(
        self,
        task_id: UUID,
        cancellation: TaskCancellation,
    ) -> TaskResponse:
        """Cancel an eligible task."""

        with self._transaction():
            task = self._get_task(
                task_id,
                lock=True,
            )

            self._validate_transition(
                task,
                TaskStatus.CANCELLED,
            )

            task.output_data = None

            cancelled = self.repository.cancel(
                task,
                cancellation.reason,
            )

            result = TaskResponse.model_validate(cancelled)

        return result
