"""
NEXUS - Task Repository Integration Tests.

Verifies task persistence, filtering, assignment,
execution states, retries and cancellation.
"""

from uuid import uuid4

import pytest

from app.models.enums import (
    AgentType,
    TaskPriority,
    TaskStatus,
)
from app.repositories import AgentRepository, TaskRepository
from app.schemas import AgentCreate, TaskCreate, TaskUpdate

# ==========================================
# Shared Fixtures
# ==========================================


@pytest.fixture
def repo(db_session):
    return TaskRepository(db_session)


@pytest.fixture
def marker():
    return uuid4().hex


@pytest.fixture
def agent(db_session):
    repository = AgentRepository(db_session)

    return repository.create(
        AgentCreate(
            name=f"Task Test Agent {uuid4().hex}",
            agent_type=AgentType.RESEARCH,
        )
    )


@pytest.fixture
def create_task(repo, marker):
    def create(**changes):
        fields = {
            "title": f"Research Task {marker}",
            "description": "Automated repository testing",
            "priority": "medium",
            "input_data": {
                "country": "UAE",
                "industry": "Manufacturing",
            },
        }

        fields.update(changes)

        return repo.create(TaskCreate.model_validate(fields))

    return create


@pytest.fixture
def task(create_task):
    return create_task()


# ==========================================
# Task Creation
# ==========================================


def test_task_creation(task):
    assert task.id is not None
    assert task.status == TaskStatus.PENDING
    assert task.priority == TaskPriority.MEDIUM
    assert task.retry_count == 0
    assert task.agent_id is None
    assert task.created_at is not None
    assert task.updated_at is not None
    assert task.started_at is None
    assert task.completed_at is None


def test_task_retrieval(repo, task, db_session):
    task_id = task.id
    title = task.title

    db_session.expunge_all()

    result = repo.get_by_id(task_id)

    assert result is not None
    assert result.title == title
    assert result.id == task_id


def test_missing_task(repo):
    assert repo.get_by_id(uuid4()) is None


def test_task_retrieval_with_lock(repo, task):
    result = repo.get_by_id(
        task.id,
        lock=True,
    )

    assert result is not None
    assert result.id == task.id


# ==========================================
# JSONB Storage
# ==========================================


def test_task_json_storage(
    repo,
    create_task,
    db_session,
):
    data = {
        "country": "UAE",
        "maximum_companies": 50,
        "filters": {
            "active": True,
            "regions": ["Dubai", "Abu Dhabi"],
        },
    }

    saved = create_task(input_data=data)

    task_id = saved.id

    db_session.expunge_all()

    result = repo.get_by_id(task_id)

    assert result is not None
    assert result.input_data == data


# ==========================================
# Task Updates
# ==========================================


def test_task_update(repo, task):
    updated = repo.update(
        task,
        TaskUpdate(
            title="Updated Research Task",
            priority=TaskPriority.HIGH,
        ),
    )

    assert updated.title == "Updated Research Task"
    assert updated.priority == TaskPriority.HIGH
    assert updated.input_data["country"] == "UAE"


def test_clear_task_description(repo, task):
    updated = repo.update(
        task,
        TaskUpdate(description=None),
    )

    assert updated.description is None


# ==========================================
# Agent Assignment
# ==========================================


def test_assign_agent(repo, task, agent):
    assigned = repo.assign_agent(
        task,
        agent.id,
    )

    assert assigned.agent_id == agent.id
    assert assigned.agent is not None
    assert assigned.agent.name == agent.name


def test_unassign_agent(repo, task, agent):
    repo.assign_agent(task, agent.id)

    result = repo.unassign_agent(task)

    assert result.agent_id is None
    assert result.agent is None


# ==========================================
# Search and Filtering
# ==========================================


def test_task_search(repo, task, marker):
    results = repo.list_tasks(
        search=marker.upper(),
    )

    assert len(results) == 1
    assert results[0].id == task.id


def test_task_count(repo, marker, create_task):
    assert repo.count(search=marker) == 0

    create_task()
    create_task()

    assert repo.count(search=marker) == 2


def test_task_status_filter(
    repo,
    marker,
    create_task,
):
    first = create_task()
    create_task()

    repo.mark_queued(first)

    results = repo.list_tasks(
        search=marker,
        status=TaskStatus.QUEUED,
    )

    assert len(results) == 1
    assert results[0].id == first.id


def test_task_priority_filter(
    repo,
    marker,
    create_task,
):
    first = create_task(priority="critical")
    create_task(priority="low")

    results = repo.list_tasks(
        search=marker,
        priority=TaskPriority.CRITICAL,
    )

    assert len(results) == 1
    assert results[0].id == first.id


def test_task_agent_filter(
    repo,
    marker,
    create_task,
    agent,
):
    first = create_task(agent_id=agent.id)
    create_task()

    results = repo.list_tasks(
        search=marker,
        agent_id=agent.id,
    )

    assert len(results) == 1
    assert results[0].id == first.id


def test_unassigned_task_filter(
    repo,
    marker,
    create_task,
    agent,
):
    first = create_task()
    create_task(agent_id=agent.id)

    results = repo.list_tasks(
        search=marker,
        unassigned_only=True,
    )

    assert len(results) == 1
    assert results[0].id == first.id


def test_no_task_results(repo, marker):
    assert repo.list_tasks(search=marker) == []


# ==========================================
# Priority Ordering
# ==========================================


def test_task_priority_ordering(
    repo,
    marker,
    create_task,
):
    create_task(priority="low")
    create_task(priority="high")
    create_task(priority="critical")
    create_task(priority="medium")

    results = repo.list_tasks(search=marker)

    priorities = [item.priority for item in results]

    assert priorities == [
        TaskPriority.CRITICAL,
        TaskPriority.HIGH,
        TaskPriority.MEDIUM,
        TaskPriority.LOW,
    ]


# ==========================================
# Pagination
# ==========================================


def test_task_pagination(
    repo,
    marker,
    create_task,
):
    ids = {create_task(title=f"Pagination {marker} {index}").id for index in range(5)}

    pages = [
        repo.list_tasks(
            search=marker,
            page=page,
            page_size=2,
        )
        for page in range(1, 5)
    ]

    assert [len(page) for page in pages] == [
        2,
        2,
        1,
        0,
    ]

    returned_ids = {item.id for page in pages for item in page}

    assert returned_ids == ids


@pytest.mark.parametrize(
    ("page", "size"),
    [
        (0, 10),
        (-1, 10),
        (1, 0),
        (1, -5),
        (1, 101),
    ],
)
def test_invalid_task_pagination(
    repo,
    page,
    size,
):
    with pytest.raises(ValueError):
        repo.list_tasks(
            page=page,
            page_size=size,
        )


# ==========================================
# Execution Lifecycle
# ==========================================


def test_queue_task(repo, task):
    result = repo.mark_queued(task)

    assert result.status == TaskStatus.QUEUED


def test_start_task(repo, task):
    repo.mark_queued(task)

    result = repo.mark_running(task)

    assert result.status == TaskStatus.RUNNING
    assert result.started_at is not None
    assert result.completed_at is None


def test_task_awaiting_approval(repo, task):
    repo.mark_running(task)

    result = repo.mark_awaiting_approval(task)

    assert result.status == TaskStatus.AWAITING_APPROVAL


def test_resume_task(repo, task):
    repo.mark_running(task)

    original_start = task.started_at

    repo.mark_awaiting_approval(task)

    resumed = repo.mark_running(task)

    assert resumed.status == TaskStatus.RUNNING
    assert resumed.started_at == original_start


def test_complete_task(repo, task):
    repo.mark_running(task)

    output = {
        "companies_found": 50,
        "qualified_leads": 15,
        "success": True,
    }

    result = repo.mark_completed(task, output)

    assert result.status == TaskStatus.COMPLETED
    assert result.output_data == output
    assert result.error_message is None
    assert result.completed_at is not None
    assert result.completed_at >= result.started_at


def test_failed_task(repo, task):
    repo.mark_running(task)

    result = repo.mark_failed(
        task,
        "Simulated execution failure",
    )

    assert result.status == TaskStatus.FAILED
    assert result.error_message == ("Simulated execution failure")
    assert result.completed_at is not None


def test_cancel_task(repo, task):
    result = repo.cancel(
        task,
        "Business requirements changed",
    )

    assert result.status == TaskStatus.CANCELLED
    assert result.completed_at is not None
    assert result.error_message == ("Business requirements changed")


# ==========================================
# Retry Management
# ==========================================


def test_retry_failed_task(repo, task):
    repo.mark_running(task)
    repo.mark_failed(task, "Temporary failure")

    result = repo.retry(task)

    assert result.status == TaskStatus.QUEUED
    assert result.retry_count == 1
    assert result.error_message is None
    assert result.output_data is None
    assert result.started_at is None
    assert result.completed_at is None


def test_multiple_task_retries(repo, task):
    for attempt in range(3):
        repo.mark_running(task)
        repo.mark_failed(task, "Temporary failure")

        result = repo.retry(task)

        assert result.retry_count == attempt + 1

    assert task.retry_count == 3


# ==========================================
# Complete Task Workflow
# ==========================================


def test_complete_task_workflow(
    repo,
    task,
    agent,
    db_session,
):
    repo.assign_agent(task, agent.id)

    repo.mark_queued(task)

    repo.mark_running(task)

    repo.mark_awaiting_approval(task)

    repo.mark_running(task)

    output = {
        "status": "success",
        "qualified_leads": 25,
    }

    repo.mark_completed(task, output)

    task_id = task.id
    agent_id = agent.id

    db_session.expunge_all()

    saved = repo.get_by_id(task_id)

    assert saved is not None
    assert saved.agent_id == agent_id
    assert saved.status == TaskStatus.COMPLETED
    assert saved.output_data == output
    assert saved.started_at is not None
    assert saved.completed_at is not None
    assert saved.retry_count == 0
