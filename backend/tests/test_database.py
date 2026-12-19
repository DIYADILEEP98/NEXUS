"""
NEXUS - Database Integration Tests

Verifies PostgreSQL connectivity, database permissions,
ORM models, relationships, constraints and JSONB storage.
"""

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.models import (
    Agent,
    AgentStatus,
    AgentType,
    Task,
    TaskPriority,
    TaskStatus,
)

# ==========================================
# Shared Test Utilities
# ==========================================


def assert_check_constraint(
    db_session: Session,
    constraint_name: str,
) -> None:
    """
    Verify that PostgreSQL rejects invalid data
    through the expected CHECK constraint.

    PostgreSQL SQLSTATE 23514 indicates
    a check constraint violation.
    """

    with pytest.raises(DBAPIError) as error:
        db_session.flush()

    try:
        # Extract original PostgreSQL error information.
        details = error.value.orig.args[0]

        # Verify pg8000 error structure.
        assert isinstance(details, dict)

        # Verify PostgreSQL check constraint violation.
        assert details.get("C") == "23514"

        # Verify the exact constraint that failed.
        assert details.get("n") == constraint_name

    finally:
        # Restore the session after a failed transaction.
        db_session.rollback()


# ==========================================
# TC11 - Database Connectivity
# ==========================================


def test_database_connection(db_session: Session):
    """Verify SQL query execution."""

    result = db_session.execute(text("SELECT 1")).scalar_one()

    assert result == 1


# ==========================================
# TC12 - Database Identity
# ==========================================


def test_database_identity(db_session: Session):
    """Verify database, application user and schema."""

    result = db_session.execute(
        text(
            """
            SELECT
                current_database(),
                current_user,
                current_schema()
            """
        )
    ).one()

    assert result[0] == "nexus_db"
    assert result[1] == "nexus_user"
    assert result[2] == "nexus"


# ==========================================
# TC13 - Database Permissions
# ==========================================


def test_database_permissions(db_session: Session):
    """Verify application table privileges."""

    tables = (
        "nexus.agents",
        "nexus.tasks",
    )

    expected_permissions = {
        "SELECT": True,
        "INSERT": True,
        "UPDATE": True,
        "DELETE": False,
        "TRUNCATE": False,
    }

    query = text(
        """
        SELECT has_table_privilege(
            current_user,
            :table_name,
            :privilege
        )
        """
    )

    for table in tables:
        for privilege, expected in expected_permissions.items():
            allowed = db_session.execute(
                query,
                {
                    "table_name": table,
                    "privilege": privilege,
                },
            ).scalar_one()

            assert allowed is expected, (
                f"Unexpected permission for {table}: "
                f"{privilege} expected {expected}, "
                f"received {allowed}"
            )


# ==========================================
# TC14 - Agent Creation
# ==========================================


def test_create_agent(db_session: Session):
    """Verify AI agent creation and default values."""

    agent = Agent(
        name="Test Research Agent",
        agent_type=AgentType.RESEARCH,
        department="Sales",
    )

    db_session.add(agent)
    db_session.flush()

    assert agent.id is not None
    assert agent.name == "Test Research Agent"
    assert agent.agent_type == AgentType.RESEARCH
    assert agent.department == "Sales"
    assert agent.status == AgentStatus.INACTIVE
    assert agent.requires_approval is True
    assert agent.is_archived is False
    assert agent.temperature == pytest.approx(0.3)
    assert agent.max_steps == 10
    assert agent.created_at is not None
    assert agent.updated_at is not None


# ==========================================
# TC15 - Task Creation
# ==========================================


def test_create_task(db_session: Session):
    """Verify task creation and default values."""

    task = Task(
        title="Test Business Research Task",
        description="Automated database test",
    )

    db_session.add(task)
    db_session.flush()

    assert task.id is not None
    assert task.title == "Test Business Research Task"
    assert task.description == "Automated database test"
    assert task.status == TaskStatus.PENDING
    assert task.priority == TaskPriority.MEDIUM
    assert task.retry_count == 0
    assert task.agent_id is None
    assert task.created_at is not None
    assert task.updated_at is not None
    assert task.started_at is None
    assert task.completed_at is None


# ==========================================
# TC16 - Agent and Task Relationship
# ==========================================


def test_agent_task_relationship(db_session: Session):
    """Verify agent assignment and ORM relationships."""

    agent = Agent(
        name="Test Finance Agent",
        agent_type=AgentType.FINANCE,
    )

    task = Task(
        title="Analyse monthly expenses",
        priority=TaskPriority.HIGH,
        agent=agent,
    )

    db_session.add_all([agent, task])
    db_session.flush()

    agent_id = agent.id
    task_id = task.id

    # Clear cached ORM objects before reading.
    db_session.expunge_all()

    # Retrieve the saved task from PostgreSQL.
    saved_task = db_session.get(Task, task_id)

    assert saved_task is not None
    assert saved_task.agent_id == agent_id
    assert saved_task.agent is not None
    assert saved_task.agent.name == "Test Finance Agent"
    assert saved_task.agent.agent_type == AgentType.FINANCE
    assert saved_task.priority == TaskPriority.HIGH

    # Verify the reverse relationship.
    assert saved_task in saved_task.agent.tasks


# ==========================================
# TC17 - Invalid Temperature
# ==========================================


def test_invalid_temperature(db_session: Session):
    """Verify rejection of invalid AI temperatures."""

    agent = Agent(
        name="Invalid Temperature Test",
        agent_type=AgentType.RESEARCH,
        temperature=5.0,
    )

    db_session.add(agent)

    assert_check_constraint(
        db_session,
        "ck_agents_valid_temperature",
    )


# ==========================================
# TC18 - Invalid Execution Steps
# ==========================================


def test_invalid_max_steps(db_session: Session):
    """Verify rejection of invalid execution limits."""

    agent = Agent(
        name="Invalid Max Steps Test",
        agent_type=AgentType.RESEARCH,
        max_steps=0,
    )

    db_session.add(agent)

    assert_check_constraint(
        db_session,
        "ck_agents_valid_max_steps",
    )


# ==========================================
# TC19 - JSONB Data Storage
# ==========================================


def test_jsonb_storage(db_session: Session):
    """Verify structured AI task data storage."""

    sample_input = {
        "country": "UAE",
        "industry": "Manufacturing",
        "maximum_companies": 50,
        "minimum_score": 75,
        "filters": {
            "active": True,
            "regions": [
                "Dubai",
                "Abu Dhabi",
            ],
        },
    }

    task = Task(
        title="JSONB Storage Test",
        input_data=sample_input,
    )

    db_session.add(task)
    db_session.flush()

    task_id = task.id

    # Clear cached ORM objects.
    db_session.expunge_all()

    # Retrieve structured data from PostgreSQL.
    saved_task = db_session.execute(select(Task).where(Task.id == task_id)).scalar_one()

    assert saved_task.input_data == sample_input
    assert saved_task.input_data is not None
    assert saved_task.input_data["country"] == "UAE"
    assert saved_task.input_data["minimum_score"] == 75
    assert saved_task.input_data["filters"]["active"] is True
    assert "Dubai" in saved_task.input_data["filters"]["regions"]


# ==========================================
# TC20 - Negative Retry Count
# ==========================================


def test_negative_retry_count(db_session: Session):
    """Verify rejection of negative retry counts."""

    task = Task(
        title="Invalid Retry Count Test",
        retry_count=-1,
    )

    db_session.add(task)

    assert_check_constraint(
        db_session,
        "ck_tasks_valid_retry_count",
    )
