"""NEXUS - Database-backed AI task execution tests."""

import json
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.core.task_exceptions import (
    InvalidTaskStateError,
    TaskAssignmentError,
)
from app.llm.exceptions import ProviderUnavailableError
from app.llm.prompts.engine import (
    PromptNotFoundError,
    PromptValidationError,
)
from app.llm.schemas import LLMProviderName, LLMResponse, TokenUsage
from app.models import Agent, AgentStatus, AgentType, Task, TaskStatus
from app.schemas.task import TaskApproval
from app.services.task_execution import TaskExecutionService


@pytest.fixture
def service(db_session: Session):
    return TaskExecutionService(db_session)


@pytest.fixture
def active_agent(db_session: Session):
    agent = Agent(
        name=f"Finance Agent {uuid4().hex[:8]}",
        agent_type=AgentType.FINANCE,
        status=AgentStatus.ACTIVE,
        model_provider="ollama",
        model_name="qwen3:4b",
        temperature=0.1,
        requires_approval=True,
    )

    db_session.add(agent)
    db_session.flush()

    return agent


@pytest.fixture
def queued_task(db_session: Session, active_agent):
    task = Task(
        title="Automated financial execution test",
        agent_id=active_agent.id,
        status=TaskStatus.QUEUED,
        input_data={
            "prompt_name": "financial_analysis",
            "prompt_version": 1,
            "variables": {
                "period": "December 2026",
                "currency": "AED",
                "revenue": "500000",
                "expenses": "350000",
            },
        },
    )

    db_session.add(task)
    db_session.flush()

    return task


def make_response(profit=150000):
    return LLMResponse(
        request_id=uuid4(),
        provider=LLMProviderName.OLLAMA,
        model="qwen3:4b",
        content=json.dumps(
            {
                "revenue": 500000,
                "expenses": 350000,
                "profit": profit,
                "profit_margin_percentage": 30,
                "recommendations": ["Monitor operating expenses."],
            }
        ),
        usage=TokenUsage(
            input_tokens=100,
            output_tokens=50,
        ),
        latency_ms=750,
        finish_reason="stop",
    )


@pytest.fixture
def mock_generate():
    with patch(
        "app.llm.providers.ollama.OllamaProvider.generate",
        new_callable=AsyncMock,
    ) as mock:
        mock.return_value = make_response()
        yield mock


def test_execution_awaiting_approval(service, queued_task, mock_generate):
    result = service.execute_task(queued_task.id)

    assert result.status == TaskStatus.AWAITING_APPROVAL
    assert result.output_data is not None
    assert result.output_data["result"]["profit"] == 150000
    assert result.completed_at is None

    mock_generate.assert_awaited_once()


def test_automatic_completion(
    service, queued_task, active_agent, db_session, mock_generate
):
    active_agent.requires_approval = False
    db_session.flush()

    result = service.execute_task(queued_task.id)

    assert result.status == TaskStatus.COMPLETED
    assert result.completed_at is not None


def test_output_persistence(service, queued_task, db_session, mock_generate):
    task_id = queued_task.id

    service.execute_task(task_id)

    db_session.expire_all()

    saved = db_session.get(Task, task_id)

    assert saved is not None
    assert saved.output_data is not None
    assert saved.output_data["model"] == "qwen3:4b"
    assert saved.output_data["total_tokens"] == 150
    assert saved.output_data["latency_ms"] == 750


def test_guardrail_integration(service, queued_task, mock_generate):
    result = service.execute_task(queued_task.id)

    validation = result.output_data["result"]["validation"]

    assert validation["numeric_checks_passed"] is True
    assert validation["attempts"] == 1
    assert validation["regenerated"] is False


def test_financial_regeneration(service, queued_task, mock_generate):
    mock_generate.side_effect = [
        make_response(profit=900000),
        make_response(),
    ]

    result = service.execute_task(queued_task.id)

    assert result.status == TaskStatus.AWAITING_APPROVAL
    assert result.output_data["result"]["profit"] == 150000
    assert result.output_data["total_tokens"] == 300
    assert mock_generate.await_count == 2


def test_exhausted_regeneration(service, queued_task, mock_generate):
    mock_generate.side_effect = [
        make_response(profit=900000),
        make_response(profit=800000),
    ]

    result = service.execute_task(queued_task.id)

    assert result.status == TaskStatus.FAILED
    assert result.error_message is not None
    assert mock_generate.await_count == 2


def test_provider_failure(service, queued_task, mock_generate):
    mock_generate.side_effect = ProviderUnavailableError("Provider offline")

    result = service.execute_task(queued_task.id)

    assert result.status == TaskStatus.FAILED
    assert result.error_message is not None


def test_sensitive_error_hidden(service, queued_task, mock_generate):
    mock_generate.side_effect = RuntimeError("Sensitive internal configuration")

    result = service.execute_task(queued_task.id)

    assert result.status == TaskStatus.FAILED
    assert "Sensitive internal" not in result.error_message


def test_human_approval(service, queued_task, mock_generate):
    task_id = queued_task.id

    proposed = service.execute_task(task_id)

    approved = service.approve_task(
        task_id,
        TaskApproval(
            approved=True,
            comments="Financial calculations verified.",
        ),
    )

    assert approved.status == TaskStatus.COMPLETED
    assert approved.completed_at is not None
    assert approved.output_data == proposed.output_data


def test_human_rejection(service, queued_task, mock_generate):
    task_id = queued_task.id

    service.execute_task(task_id)

    rejected = service.reject_task(
        task_id,
        TaskApproval(
            approved=False,
            comments="Additional financial review required.",
        ),
    )

    assert rejected.status == TaskStatus.CANCELLED
    assert rejected.output_data is None


def test_failed_task_recovery(service, queued_task, mock_generate):
    task_id = queued_task.id

    mock_generate.side_effect = ProviderUnavailableError("Temporary outage")

    failed = service.execute_task(task_id)

    assert failed.status == TaskStatus.FAILED

    retried = service.retry_task(task_id)

    assert retried.status == TaskStatus.QUEUED
    assert retried.retry_count == 1

    mock_generate.side_effect = None
    mock_generate.return_value = make_response()

    recovered = service.execute_task(task_id)

    assert recovered.status == TaskStatus.AWAITING_APPROVAL


@pytest.mark.parametrize(
    "task_status",
    [
        TaskStatus.PENDING,
        TaskStatus.RUNNING,
        TaskStatus.COMPLETED,
        TaskStatus.CANCELLED,
        TaskStatus.FAILED,
        TaskStatus.AWAITING_APPROVAL,
    ],
)
def test_invalid_execution_states(
    service,
    queued_task,
    db_session,
    mock_generate,
    task_status,
):
    queued_task.status = task_status
    db_session.flush()

    with pytest.raises(InvalidTaskStateError):
        service.execute_task(queued_task.id)

    mock_generate.assert_not_awaited()


def test_unassigned_task(service, queued_task, db_session, mock_generate):
    queued_task.agent_id = None
    db_session.flush()

    with pytest.raises(TaskAssignmentError):
        service.execute_task(queued_task.id)

    mock_generate.assert_not_awaited()


@pytest.mark.parametrize(
    "agent_status",
    [AgentStatus.INACTIVE, AgentStatus.DISABLED],
)
def test_unavailable_agent(
    service,
    queued_task,
    active_agent,
    db_session,
    mock_generate,
    agent_status,
):
    active_agent.status = agent_status
    db_session.flush()

    with pytest.raises(TaskAssignmentError):
        service.execute_task(queued_task.id)

    mock_generate.assert_not_awaited()


def test_archived_agent(service, queued_task, active_agent, db_session, mock_generate):
    active_agent.is_archived = True
    db_session.flush()

    with pytest.raises(TaskAssignmentError):
        service.execute_task(queued_task.id)

    mock_generate.assert_not_awaited()


def test_unsupported_provider(
    service, queued_task, active_agent, db_session, mock_generate
):
    active_agent.model_provider = "unsupported"
    db_session.flush()

    with pytest.raises(ValueError):
        service.execute_task(queued_task.id)

    mock_generate.assert_not_awaited()


@pytest.mark.parametrize(
    "input_data",
    [
        None,
        {},
        {"prompt_name": 123},
        {"prompt_name": "financial_analysis"},
        {
            "prompt_name": "financial_analysis",
            "variables": "invalid",
        },
    ],
)
def test_invalid_task_input(
    service,
    queued_task,
    db_session,
    mock_generate,
    input_data,
):
    queued_task.input_data = input_data
    db_session.flush()

    with pytest.raises(ValueError):
        service.execute_task(queued_task.id)

    mock_generate.assert_not_awaited()


def test_unknown_prompt(service, queued_task, db_session, mock_generate):
    queued_task.input_data = {
        "prompt_name": "unknown_prompt",
        "variables": {},
    }

    db_session.flush()

    with pytest.raises(PromptNotFoundError):
        service.execute_task(queued_task.id)

    mock_generate.assert_not_awaited()


def test_missing_prompt_variables(service, queued_task, db_session, mock_generate):
    queued_task.input_data = {
        "prompt_name": "financial_analysis",
        "variables": {},
    }

    db_session.flush()

    with pytest.raises(PromptValidationError):
        service.execute_task(queued_task.id)

    mock_generate.assert_not_awaited()


def test_duplicate_execution_prevention(service, queued_task, mock_generate):
    task_id = queued_task.id

    service.execute_task(task_id)

    with pytest.raises(InvalidTaskStateError):
        service.execute_task(task_id)

    mock_generate.assert_awaited_once()


def test_stale_execution_protection(service, queued_task, db_session):
    snapshot = service._prepare_execution(queued_task.id)

    task = db_session.get(Task, snapshot.task_id)

    task.status = TaskStatus.CANCELLED
    db_session.flush()

    with pytest.raises(InvalidTaskStateError):
        service._get_current_attempt(snapshot)


def test_retry_attempt_protection(service, queued_task, db_session):
    snapshot = service._prepare_execution(queued_task.id)

    task = db_session.get(Task, snapshot.task_id)

    task.retry_count += 1
    db_session.flush()

    with pytest.raises(InvalidTaskStateError):
        service._get_current_attempt(snapshot)


def test_agent_configuration(service, queued_task):
    snapshot = service._prepare_execution(queued_task.id)

    assert snapshot.execution.model == "qwen3:4b"
    assert snapshot.execution.temperature == 0.1
    assert snapshot.execution.prompt_name == "financial_analysis"
    assert snapshot.execution.prompt_version == 1
    assert snapshot.requires_approval is True
