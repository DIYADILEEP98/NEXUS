"""
NEXUS - Task State Machine Tests.

Verifies lifecycle transitions, retry limits,
terminal states and approval requirements.
"""

import pytest

from app.core.task_exceptions import (
    InvalidTaskStateError,
    TaskRetryLimitError,
)
from app.models.enums import TaskStatus
from app.workflows.task_state_machine import TaskStateMachine

FSM = TaskStateMachine
S = TaskStatus


# ==========================================
# Expected Business Rules
# ==========================================

VALID_TRANSITIONS = {
    (S.PENDING, S.QUEUED),
    (S.PENDING, S.CANCELLED),
    (S.QUEUED, S.RUNNING),
    (S.QUEUED, S.CANCELLED),
    (S.RUNNING, S.AWAITING_APPROVAL),
    (S.RUNNING, S.COMPLETED),
    (S.RUNNING, S.FAILED),
    (S.RUNNING, S.CANCELLED),
    (S.AWAITING_APPROVAL, S.RUNNING),
    (S.AWAITING_APPROVAL, S.CANCELLED),
    (S.FAILED, S.QUEUED),
}


# ==========================================
# All 49 State Combinations
# ==========================================


@pytest.mark.parametrize("current", list(TaskStatus))
@pytest.mark.parametrize("target", list(TaskStatus))
def test_all_state_transitions(current, target):
    expected = (current, target) in VALID_TRANSITIONS

    assert (
        FSM.can_transition(
            current,
            target,
        )
        is expected
    )

    if expected:
        FSM.validate_transition(
            current,
            target,
        )
    else:
        with pytest.raises(InvalidTaskStateError):
            FSM.validate_transition(
                current,
                target,
            )


# ==========================================
# Retry Eligibility
# ==========================================


@pytest.mark.parametrize(
    ("retry_count", "expected"),
    [
        (0, True),
        (1, True),
        (2, True),
        (3, False),
        (4, False),
        (100, False),
    ],
)
def test_retry_eligibility(retry_count, expected):
    assert (
        FSM.can_retry(
            S.FAILED,
            retry_count,
        )
        is expected
    )


@pytest.mark.parametrize(
    "state",
    [
        S.PENDING,
        S.QUEUED,
        S.RUNNING,
        S.AWAITING_APPROVAL,
        S.COMPLETED,
        S.CANCELLED,
    ],
)
def test_non_failed_tasks_cannot_retry(state):
    assert FSM.can_retry(state, 0) is False


def test_retry_limit_enforcement():
    with pytest.raises(TaskRetryLimitError):
        FSM.validate_transition(
            S.FAILED,
            S.QUEUED,
            retry_count=3,
        )


def test_retry_limit_removes_transitions():
    result = FSM.allowed_transitions(
        S.FAILED,
        retry_count=3,
    )

    assert result == frozenset()


def test_negative_retry_count():
    with pytest.raises(
        ValueError,
        match="Retry count cannot be negative",
    ):
        FSM.can_retry(
            S.FAILED,
            -1,
        )


# ==========================================
# Terminal States
# ==========================================


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (S.PENDING, False),
        (S.QUEUED, False),
        (S.RUNNING, False),
        (S.AWAITING_APPROVAL, False),
        (S.FAILED, False),
        (S.COMPLETED, True),
        (S.CANCELLED, True),
    ],
)
def test_terminal_states(state, expected):
    assert FSM.is_terminal(state) is expected


def test_exhausted_failure_is_terminal():
    assert FSM.is_terminal(
        S.FAILED,
        retry_count=3,
    )


# ==========================================
# Cancellation Eligibility
# ==========================================


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (S.PENDING, True),
        (S.QUEUED, True),
        (S.RUNNING, True),
        (S.AWAITING_APPROVAL, True),
        (S.COMPLETED, False),
        (S.FAILED, False),
        (S.CANCELLED, False),
    ],
)
def test_cancellation_eligibility(state, expected):
    assert FSM.can_cancel(state) is expected


# ==========================================
# Human Approval
# ==========================================


@pytest.mark.parametrize("state", list(TaskStatus))
def test_approval_detection(state):
    expected = state == S.AWAITING_APPROVAL

    assert FSM.requires_decision(state) is expected


# ==========================================
# State Machine Integrity
# ==========================================


def test_all_states_defined():
    assert set(FSM.TRANSITIONS) == set(TaskStatus)


def test_transition_count():
    total = sum(len(targets) for targets in FSM.TRANSITIONS.values())

    assert total == 11


def test_default_retry_limit():
    assert FSM.MAX_RETRIES == 3


def test_immutable_transition_mapping():
    with pytest.raises(TypeError):
        FSM.TRANSITIONS[S.PENDING] = frozenset()


# ==========================================
# Successful Execution Workflow
# ==========================================


def test_successful_execution_workflow():
    workflow = [
        S.PENDING,
        S.QUEUED,
        S.RUNNING,
        S.AWAITING_APPROVAL,
        S.RUNNING,
        S.COMPLETED,
    ]

    for current, target in zip(
        workflow,
        workflow[1:],
        strict=False,
    ):
        FSM.validate_transition(current, target)

    assert FSM.is_terminal(workflow[-1])


# ==========================================
# Retry Recovery Workflow
# ==========================================


def test_retry_recovery_workflow():
    workflow = [
        S.PENDING,
        S.QUEUED,
        S.RUNNING,
        S.FAILED,
        S.QUEUED,
        S.RUNNING,
        S.COMPLETED,
    ]

    for current, target in zip(
        workflow,
        workflow[1:],
        strict=False,
    ):
        FSM.validate_transition(current, target)

    assert FSM.is_terminal(workflow[-1])
