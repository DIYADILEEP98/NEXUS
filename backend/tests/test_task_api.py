"""NEXUS Task REST API integration tests."""

from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.database.dependencies import get_db
from app.main import app
from app.repositories import TaskRepository

TASKS = "/api/v1/tasks"
AGENTS = "/api/v1/agents"


@pytest.fixture
def client(_task_database_identity, db_session):
    """Use an isolated database transaction."""

    def override_get_db():
        yield db_session

    with (
        patch.dict(
            app.dependency_overrides,
            {get_db: override_get_db},
        ),
        TestClient(app) as test_client,
    ):
        yield test_client


@pytest.fixture
def create_agent(client):
    def create(requires_approval=False):
        response = client.post(
            AGENTS,
            json={
                "name": f"API Agent {uuid4().hex}",
                "agent_type": "research",
                "requires_approval": requires_approval,
            },
        )

        assert response.status_code == 201

        agent_id = response.json()["id"]

        activated = client.post(f"{AGENTS}/{agent_id}/activate")

        assert activated.status_code == 200

        return agent_id

    return create


@pytest.fixture
def create_task(client):
    def create(agent_id=None):
        response = client.post(
            TASKS,
            json={
                "title": f"API Task {uuid4().hex}",
                "priority": "high",
                "agent_id": agent_id,
                "input_data": {
                    "country": "UAE",
                    "industry": "Manufacturing",
                },
            },
        )

        assert response.status_code == 201

        return response.json()

    return create


@pytest.fixture
def running_task(client, create_agent, create_task):
    task = create_task(create_agent())

    url = f"{TASKS}/{task['id']}"

    assert client.post(f"{url}/queue").status_code == 200
    assert client.post(f"{url}/start").status_code == 200

    return url


def test_create_task_api(create_task):
    task = create_task()

    assert task["status"] == "pending"
    assert task["priority"] == "high"
    assert task["retry_count"] == 0
    assert task["agent_id"] is None


def test_get_task_api(client, create_task):
    task = create_task()

    response = client.get(f"{TASKS}/{task['id']}")

    assert response.status_code == 200
    assert response.json()["title"] == task["title"]


def test_update_task_api(client, create_task):
    task = create_task()

    response = client.patch(
        f"{TASKS}/{task['id']}",
        json={
            "title": "Updated API Task",
            "priority": "critical",
        },
    )

    assert response.status_code == 200
    assert response.json()["priority"] == "critical"
    assert response.json()["title"] == "Updated API Task"


def test_list_tasks_api(client, create_task):
    task = create_task()

    response = client.get(
        TASKS,
        params={
            "search": task["title"],
            "priority": "high",
            "page": 1,
            "page_size": 10,
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total"] == 1
    assert result["items"][0]["id"] == task["id"]


def test_task_assignment_api(
    client,
    create_agent,
    create_task,
):
    agent_id = create_agent()
    task = create_task()

    url = f"{TASKS}/{task['id']}"

    assigned = client.post(
        f"{url}/assign",
        json={"agent_id": agent_id},
    )

    assert assigned.status_code == 200
    assert assigned.json()["agent_id"] == agent_id

    unassigned = client.post(f"{url}/unassign")

    assert unassigned.status_code == 200
    assert unassigned.json()["agent_id"] is None


def test_complete_task_api(client, running_task):
    response = client.post(
        f"{running_task}/complete",
        json={
            "output_data": {
                "simulation": True,
                "qualified_leads": 18,
            }
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "completed"

    saved = client.get(running_task).json()

    assert saved["output_data"]["qualified_leads"] == 18


def test_approval_workflow_api(
    client,
    create_agent,
    create_task,
):
    task = create_task(create_agent(True))

    url = f"{TASKS}/{task['id']}"

    assert client.post(f"{url}/queue").status_code == 200
    assert client.post(f"{url}/start").status_code == 200

    output = {
        "output_data": {
            "simulation": True,
            "revenue": 150000,
        }
    }

    blocked = client.post(
        f"{url}/complete",
        json=output,
    )

    assert blocked.status_code == 409

    pending = client.post(
        f"{url}/request-approval",
        json=output,
    )

    assert pending.status_code == 200
    assert pending.json()["status"] == "awaiting_approval"

    approved = client.post(
        f"{url}/approve",
        json={
            "approved": True,
            "comments": "Verified",
        },
    )

    assert approved.status_code == 200
    assert approved.json()["status"] == "completed"
    assert approved.json()["output_data"]["revenue"] == 150000


def test_rejection_workflow_api(
    client,
    create_agent,
    create_task,
):
    task = create_task(create_agent(True))

    url = f"{TASKS}/{task['id']}"

    assert client.post(f"{url}/queue").status_code == 200
    assert client.post(f"{url}/start").status_code == 200

    pending = client.post(
        f"{url}/request-approval",
        json={"output_data": {"simulation": True}},
    )

    assert pending.status_code == 200

    rejected = client.post(
        f"{url}/reject",
        json={
            "approved": False,
            "comments": "Insufficient evidence",
        },
    )

    assert rejected.status_code == 200
    assert rejected.json()["status"] == "cancelled"
    assert rejected.json()["output_data"] is None


def test_failure_retry_api(client, running_task):
    failed = client.post(
        f"{running_task}/fail",
        json={"error_message": "Temporary timeout"},
    )

    assert failed.status_code == 200
    assert failed.json()["status"] == "failed"

    retried = client.post(f"{running_task}/retry")

    assert retried.status_code == 200
    assert retried.json()["status"] == "queued"
    assert retried.json()["retry_count"] == 1


def test_retry_limit_api(client, running_task):
    for _ in range(3):
        failed = client.post(
            f"{running_task}/fail",
            json={"error_message": "Temporary failure"},
        )

        assert failed.status_code == 200

        assert client.post(f"{running_task}/retry").status_code == 200

        assert client.post(f"{running_task}/start").status_code == 200

    client.post(
        f"{running_task}/fail",
        json={"error_message": "Final failure"},
    )

    blocked = client.post(f"{running_task}/retry")

    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "TASK_RETRY_LIMIT"


def test_cancel_task_api(client, create_task):
    task = create_task()

    response = client.post(
        f"{TASKS}/{task['id']}/cancel",
        json={"reason": "Request withdrawn"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


def test_invalid_transition_api(client, create_task):
    task = create_task()

    response = client.post(f"{TASKS}/{task['id']}/start")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INVALID_TASK_STATE"


def test_unassigned_execution_api(client, create_task):
    task = create_task()

    response = client.post(f"{TASKS}/{task['id']}/queue")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "TASK_ASSIGNMENT_ERROR"


def test_missing_task_api(client):
    response = client.get(f"{TASKS}/{uuid4()}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "TASK_NOT_FOUND"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("title", ""),
        ("title", "   "),
        ("priority", "unknown"),
        ("agent_id", "invalid"),
        ("retry_count", 10),
        ("status", "completed"),
        ("input_data", "invalid"),
    ],
)
def test_invalid_task_payload(client, field, value):
    payload = {"title": "Validation test"}

    payload[field] = value

    response = client.post(TASKS, json=payload)

    assert response.status_code == 422


@pytest.mark.parametrize(
    "params",
    [
        {"page": 0},
        {"page_size": 0},
        {"page_size": 101},
    ],
)
def test_invalid_task_api_pagination(client, params):
    response = client.get(TASKS, params=params)

    assert response.status_code == 422


def test_task_database_failure_api(client):
    with patch.object(
        TaskRepository,
        "list_tasks",
        side_effect=SQLAlchemyError("Confidential database failure"),
    ):
        response = client.get(TASKS)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "TASK_DATABASE_ERROR"
    assert "Confidential database failure" not in response.text


@pytest.fixture
def _task_database_identity(
    db_session,
    _business_identity,
):
    """Provide an existing database user for agent ownership."""

    from uuid import uuid4

    from app.core.passwords import password_service
    from app.repositories.user import UserRepository

    account = UserRepository(db_session).create(
        email=f"task-manager-{uuid4().hex}@example.com",
        full_name="Task Test Manager",
        password_hash=password_service.hash_password(
            password_service.generate_password()
        ),
    )

    _business_identity.id = account.id
    _business_identity.email = account.email

    db_session.commit()

    return _business_identity
