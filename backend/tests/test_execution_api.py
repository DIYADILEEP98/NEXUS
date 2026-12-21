"""NEXUS - AI execution REST API integration tests."""

import json
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.dependencies import get_db
from app.llm.exceptions import ProviderUnavailableError
from app.llm.schemas import LLMProviderName, LLMResponse, TokenUsage
from app.main import app
from app.models import Agent, AgentStatus, AgentType, Task, TaskStatus

BASE_URL = "/api/v1/tasks"


@pytest.fixture
def client(_business_identity, db_session: Session):
    """Use the isolated test database session."""

    previous = app.dependency_overrides.copy()

    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


@pytest.fixture
def execution_identity(db_session, _business_identity):
    """Create a database-backed execution test identity."""

    from app.core.passwords import password_service
    from app.repositories.user import UserRepository

    account = UserRepository(db_session).create(
        email=f"execution-{uuid4().hex}@example.com",
        full_name="Execution Test Manager",
        password_hash=password_service.hash_password(
            password_service.generate_password()
        ),
    )

    db_session.flush()

    _business_identity.id = account.id
    _business_identity.email = account.email

    return _business_identity


@pytest.fixture
def agent(db_session: Session, execution_identity):
    instance = Agent(
        owner_id=execution_identity.id,
        department=execution_identity.department,
        assigned_user_id=None,
        name=f"Execution API Agent {uuid4().hex[:8]}",
        agent_type=AgentType.FINANCE,
        status=AgentStatus.ACTIVE,
        model_provider="ollama",
        model_name="qwen3:4b",
        temperature=0.1,
        requires_approval=True,
    )

    db_session.add(instance)
    db_session.flush()

    return instance


@pytest.fixture
def task(db_session: Session, agent, execution_identity):
    instance = Task(
        owner_id=execution_identity.id,
        department=execution_identity.department,
        assigned_user_id=None,
        title="Execution API integration test",
        agent_id=agent.id,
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

    db_session.add(instance)
    db_session.flush()

    return instance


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
                "recommendations": ["Monitor costs."],
            }
        ),
        usage=TokenUsage(
            input_tokens=100,
            output_tokens=50,
        ),
        latency_ms=800,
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


def test_execute_success(client, task, mock_generate):
    response = client.post(f"{BASE_URL}/{task.id}/execute")

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "awaiting_approval"
    assert data["output_data"]["result"]["profit"] == 150000

    mock_generate.assert_awaited_once()


def test_execute_automatic_completion(client, task, agent, db_session, mock_generate):
    agent.requires_approval = False
    db_session.flush()

    response = client.post(f"{BASE_URL}/{task.id}/execute")

    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert response.json()["completed_at"] is not None


def test_execution_metrics(client, task, mock_generate):
    response = client.post(f"{BASE_URL}/{task.id}/execute")

    assert response.status_code == 200

    output = response.json()["output_data"]

    assert output["provider"] == "ollama"
    assert output["model"] == "qwen3:4b"
    assert output["input_tokens"] == 100
    assert output["output_tokens"] == 50
    assert output["total_tokens"] == 150
    assert output["latency_ms"] == 800
    assert output["finish_reason"] == "stop"


def test_execution_guardrails(client, task, mock_generate):
    response = client.post(f"{BASE_URL}/{task.id}/execute")

    assert response.status_code == 200

    result = response.json()["output_data"]["result"]

    assert result["validation"]["numeric_checks_passed"] is True
    assert result["validation"]["attempts"] == 1
    assert result["profit_margin_percentage"] == 30


def test_execution_regeneration(client, task, mock_generate):
    mock_generate.side_effect = [
        make_response(profit=999999),
        make_response(),
    ]

    response = client.post(f"{BASE_URL}/{task.id}/execute")

    assert response.status_code == 200

    output = response.json()["output_data"]

    assert output["result"]["validation"]["regenerated"] is True
    assert output["total_tokens"] == 300
    assert mock_generate.await_count == 2


def test_execution_regeneration_failure(client, task, mock_generate):
    mock_generate.side_effect = [
        make_response(profit=1),
        make_response(profit=2),
    ]

    response = client.post(f"{BASE_URL}/{task.id}/execute")

    assert response.status_code == 200
    assert response.json()["status"] == "failed"
    assert mock_generate.await_count == 2


def test_provider_unavailable(client, task, mock_generate):
    mock_generate.side_effect = ProviderUnavailableError("Provider unavailable")

    response = client.post(f"{BASE_URL}/{task.id}/execute")

    assert response.status_code == 200
    assert response.json()["status"] == "failed"
    assert response.json()["error_message"] is not None


def test_unknown_prompt(client, task, db_session, mock_generate):
    task.input_data = {
        "prompt_name": "unknown_prompt",
        "variables": {},
    }

    db_session.flush()

    response = client.post(f"{BASE_URL}/{task.id}/execute")

    assert response.status_code == 404

    mock_generate.assert_not_awaited()


def test_invalid_prompt_variables(client, task, db_session, mock_generate):
    task.input_data = {
        "prompt_name": "financial_analysis",
        "variables": {},
    }

    db_session.flush()

    response = client.post(f"{BASE_URL}/{task.id}/execute")

    assert response.status_code == 400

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
            "variables": [],
        },
    ],
)
def test_invalid_execution_configuration(
    client,
    task,
    db_session,
    mock_generate,
    input_data,
):
    task.input_data = input_data

    db_session.flush()

    response = client.post(f"{BASE_URL}/{task.id}/execute")

    assert response.status_code == 400

    mock_generate.assert_not_awaited()


def test_missing_task(client, mock_generate):
    response = client.post(f"{BASE_URL}/{uuid4()}/execute")

    assert response.status_code == 404

    mock_generate.assert_not_awaited()


def test_invalid_uuid(client):
    response = client.post(f"{BASE_URL}/invalid-id/execute")

    assert response.status_code == 422


def test_unsupported_method(client, task):
    response = client.get(f"{BASE_URL}/{task.id}/execute")

    assert response.status_code == 405


@pytest.mark.parametrize(
    "task_status",
    [
        TaskStatus.PENDING,
        TaskStatus.RUNNING,
        TaskStatus.COMPLETED,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
        TaskStatus.AWAITING_APPROVAL,
    ],
)
def test_invalid_task_states(
    client,
    task,
    db_session,
    mock_generate,
    task_status,
):
    task.status = task_status
    db_session.flush()

    response = client.post(f"{BASE_URL}/{task.id}/execute")

    assert response.status_code == 409

    mock_generate.assert_not_awaited()


def test_duplicate_execution(client, task, mock_generate):
    task_id = task.id

    first = client.post(f"{BASE_URL}/{task_id}/execute")
    second = client.post(f"{BASE_URL}/{task_id}/execute")

    assert first.status_code == 200
    assert second.status_code == 409

    mock_generate.assert_awaited_once()


def test_database_persistence(client, task, db_session, mock_generate):
    task_id = task.id

    response = client.post(f"{BASE_URL}/{task_id}/execute")

    assert response.status_code == 200

    db_session.expire_all()

    saved = db_session.get(Task, task_id)

    assert saved is not None
    assert saved.status == TaskStatus.AWAITING_APPROVAL
    assert saved.output_data["result"]["profit"] == 150000


def test_execution_and_approval(client, task, mock_generate):
    task_id = task.id

    execution = client.post(f"{BASE_URL}/{task_id}/execute")

    assert execution.status_code == 200

    approval = client.post(
        f"{BASE_URL}/{task_id}/approve",
        json={
            "approved": True,
            "comments": "Financial results verified.",
        },
    )

    assert approval.status_code == 200
    assert approval.json()["status"] == "completed"

    assert approval.json()["output_data"] == execution.json()["output_data"]


def test_execution_and_rejection(client, task, mock_generate):
    task_id = task.id

    execution = client.post(f"{BASE_URL}/{task_id}/execute")

    assert execution.status_code == 200

    rejection = client.post(
        f"{BASE_URL}/{task_id}/reject",
        json={
            "approved": False,
            "comments": "Further review required.",
        },
    )

    assert rejection.status_code == 200
    assert rejection.json()["status"] == "cancelled"
    assert rejection.json()["output_data"] is None


def test_failed_task_retry(client, task, mock_generate):
    task_id = task.id

    mock_generate.side_effect = ProviderUnavailableError("Temporary failure")

    failed = client.post(f"{BASE_URL}/{task_id}/execute")

    assert failed.json()["status"] == "failed"

    retry = client.post(f"{BASE_URL}/{task_id}/retry")

    assert retry.status_code == 200
    assert retry.json()["status"] == "queued"
    assert retry.json()["retry_count"] == 1

    mock_generate.side_effect = None
    mock_generate.return_value = make_response()

    recovered = client.post(f"{BASE_URL}/{task_id}/execute")

    assert recovered.status_code == 200
    assert recovered.json()["status"] == "awaiting_approval"


def test_execution_openapi_registration(client):
    response = client.get("/openapi.json")

    assert response.status_code == 200

    paths = response.json()["paths"]

    endpoint = "/api/v1/tasks/{task_id}/execute"

    assert endpoint in paths
    assert "post" in paths[endpoint]


def test_cross_department_execution_denied(client, task, db_session, mock_generate):
    """Prevent execution of another department's task."""

    task.department = "Finance"
    db_session.commit()

    response = client.post(f"{BASE_URL}/{task.id}/execute")

    assert response.status_code == 404
    mock_generate.assert_not_awaited()

    db_session.refresh(task)
    assert task.status == TaskStatus.QUEUED


def test_cross_department_task_read_denied(client, task, db_session):
    """Prevent unauthorized task retrieval."""

    task.department = "Finance"
    db_session.flush()

    response = client.get(f"{BASE_URL}/{task.id}")

    assert response.status_code == 404


def test_cross_department_task_list_hidden(client, task, db_session):
    """Exclude unauthorized tasks from search results."""

    task.department = "Finance"
    task.title = f"Restricted-{uuid4().hex}"
    db_session.flush()

    response = client.get(
        BASE_URL,
        params={"search": task.title},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 0
    assert data["items"] == []


def test_cross_department_task_cancel_denied(client, task, db_session):
    """Prevent unauthorized task cancellation."""

    task.department = "Finance"
    db_session.commit()

    response = client.post(
        f"{BASE_URL}/{task.id}/cancel",
        json={"reason": "Security isolation test"},
    )

    assert response.status_code == 404

    db_session.refresh(task)
    assert task.status == TaskStatus.QUEUED


def test_viewer_execution_denied(client, task, execution_identity, mock_generate):
    """Viewers cannot execute AI tasks."""

    from app.models.user import UserRole

    execution_identity.role = UserRole.VIEWER

    response = client.post(f"{BASE_URL}/{task.id}/execute")

    assert response.status_code == 403
    mock_generate.assert_not_awaited()
