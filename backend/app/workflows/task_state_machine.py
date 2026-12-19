"""
NEXUS - Task Lifecycle State Machine.

Defines valid task transitions, retry eligibility
and terminal execution states.
"""

from types import MappingProxyType
from typing import ClassVar

from app.core.task_exceptions import (
    InvalidTaskStateError,
    TaskRetryLimitError,
)
from app.models.enums import TaskStatus


class TaskStateMachine:
    """Centralized task lifecycle validation."""

    MAX_RETRIES: ClassVar[int] = 3

    TRANSITIONS: ClassVar[MappingProxyType[TaskStatus, frozenset[TaskStatus]]] = (
        MappingProxyType(
            {
                TaskStatus.PENDING: frozenset(
                    {
                        TaskStatus.QUEUED,
                        TaskStatus.CANCELLED,
                    }
                ),
                TaskStatus.QUEUED: frozenset(
                    {
                        TaskStatus.RUNNING,
                        TaskStatus.CANCELLED,
                    }
                ),
                TaskStatus.RUNNING: frozenset(
                    {
                        TaskStatus.AWAITING_APPROVAL,
                        TaskStatus.COMPLETED,
                        TaskStatus.FAILED,
                        TaskStatus.CANCELLED,
                    }
                ),
                TaskStatus.AWAITING_APPROVAL: frozenset(
                    {
                        TaskStatus.RUNNING,
                        TaskStatus.CANCELLED,
                    }
                ),
                TaskStatus.FAILED: frozenset(
                    {
                        TaskStatus.QUEUED,
                    }
                ),
                TaskStatus.COMPLETED: frozenset(),
                TaskStatus.CANCELLED: frozenset(),
            }
        )
    )

    TERMINAL_STATES: ClassVar[frozenset[TaskStatus]] = frozenset(
        {
            TaskStatus.COMPLETED,
            TaskStatus.CANCELLED,
        }
    )

    # ==========================================
    # Retrieve Allowed Transitions
    # ==========================================

    @classmethod
    def allowed_transitions(
        cls,
        current: TaskStatus,
        *,
        retry_count: int = 0,
    ) -> frozenset[TaskStatus]:
        """Return currently permitted destination states."""

        cls._validate_retry_count(retry_count)

        if current == TaskStatus.FAILED and retry_count >= cls.MAX_RETRIES:
            return frozenset()

        return cls.TRANSITIONS[current]

    # ==========================================
    # Validate Retry Count
    # ==========================================

    @staticmethod
    def _validate_retry_count(retry_count: int) -> None:
        """Prevent invalid retry counters."""

        if retry_count < 0:
            raise ValueError("Retry count cannot be negative")

    # ==========================================
    # Check Transition
    # ==========================================

    @classmethod
    def can_transition(
        cls,
        current: TaskStatus,
        target: TaskStatus,
        *,
        retry_count: int = 0,
    ) -> bool:
        """Check whether a transition is permitted."""

        return target in cls.allowed_transitions(
            current,
            retry_count=retry_count,
        )

    # ==========================================
    # Enforce Transition
    # ==========================================

    @classmethod
    def validate_transition(
        cls,
        current: TaskStatus,
        target: TaskStatus,
        *,
        retry_count: int = 0,
    ) -> None:
        """Raise an exception for invalid transitions."""

        cls._validate_retry_count(retry_count)

        if (
            current == TaskStatus.FAILED
            and target == TaskStatus.QUEUED
            and retry_count >= cls.MAX_RETRIES
        ):
            raise TaskRetryLimitError(
                f"Maximum retry limit of {cls.MAX_RETRIES} reached"
            )

        if not cls.can_transition(
            current,
            target,
            retry_count=retry_count,
        ):
            raise InvalidTaskStateError(
                f"Invalid task transition: {current.value} -> {target.value}"
            )

    # ==========================================
    # Terminal State Detection
    # ==========================================

    @classmethod
    def is_terminal(
        cls,
        status: TaskStatus,
        *,
        retry_count: int = 0,
    ) -> bool:
        """Determine whether a task has finished permanently."""

        cls._validate_retry_count(retry_count)

        if status in cls.TERMINAL_STATES:
            return True

        return status == TaskStatus.FAILED and retry_count >= cls.MAX_RETRIES

    # ==========================================
    # Retry Eligibility
    # ==========================================

    @classmethod
    def can_retry(
        cls,
        status: TaskStatus,
        retry_count: int,
    ) -> bool:
        """Determine whether a failed task can retry."""

        cls._validate_retry_count(retry_count)

        return status == TaskStatus.FAILED and retry_count < cls.MAX_RETRIES

    # ==========================================
    # Cancellation Eligibility
    # ==========================================

    @classmethod
    def can_cancel(cls, status: TaskStatus) -> bool:
        """Determine whether a task can be cancelled."""

        return cls.can_transition(
            status,
            TaskStatus.CANCELLED,
        )

    # ==========================================
    # Approval State Detection
    # ==========================================

    @staticmethod
    def requires_decision(status: TaskStatus) -> bool:
        """Check whether a task awaits human approval."""

        return status == TaskStatus.AWAITING_APPROVAL
