"""NEXUS - PostgreSQL concurrency and transaction tests."""

from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.database.session import create_session
from app.models import Agent, AgentType, Task, TaskStatus
from app.services.task_execution import TaskExecutionService


def test_independent_database_sessions():
    """Verify separate database connections."""

    with create_session() as first, create_session() as second:
        first_pid = first.execute(text("SELECT pg_backend_pid()")).scalar_one()

        second_pid = second.execute(text("SELECT pg_backend_pid()")).scalar_one()

        assert first_pid != second_pid


def test_postgresql_row_lock():
    """Verify exclusive task locking across database sessions."""

    with create_session() as first, create_session() as second:
        try:
            first.execute(text("SET LOCAL lock_timeout = '2s'"))

            task_id = first.execute(
                select(Task.id)
                .order_by(Task.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            ).scalar_one_or_none()

            if task_id is None:
                pytest.skip("No committed task available for lock testing.")

            with pytest.raises(DBAPIError) as error:
                second.execute(
                    select(Task.id)
                    .where(Task.id == task_id)
                    .with_for_update(nowait=True)
                ).scalar_one()

            details = error.value.orig.args[0]

            assert isinstance(details, dict)
            assert details["C"] == "55P03"

        finally:
            second.rollback()
            first.rollback()


def test_lock_release_after_rollback():
    """Verify rollback releases PostgreSQL row locks."""

    with create_session() as first, create_session() as second:
        try:
            task_id = first.execute(
                select(Task.id)
                .order_by(Task.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            ).scalar_one_or_none()

            if task_id is None:
                pytest.skip("No committed task available for lock testing.")

            first.rollback()

            acquired_id = second.execute(
                select(Task.id).where(Task.id == task_id).with_for_update(nowait=True)
            ).scalar_one()

            assert acquired_id == task_id

        finally:
            first.rollback()
            second.rollback()


def test_execution_service_row_lock():
    """Verify the execution service acquires a task row lock."""

    with create_session() as first, create_session() as second:
        try:
            first.execute(text("SET LOCAL lock_timeout = '2s'"))

            task_id = first.execute(
                select(Task.id).order_by(Task.id).limit(1)
            ).scalar_one_or_none()

            if task_id is None:
                pytest.skip("No committed task available for lock testing.")

            service = TaskExecutionService(first)

            task = service._get_task(
                task_id,
                lock=True,
            )

            assert task.id == task_id

            with pytest.raises(DBAPIError) as error:
                second.execute(
                    select(Task.id)
                    .where(Task.id == task_id)
                    .with_for_update(nowait=True)
                ).scalar_one()

            details = error.value.orig.args[0]

            assert isinstance(details, dict)
            assert details["C"] == "55P03"

        finally:
            second.rollback()
            first.rollback()


def test_uncommitted_data_isolation():
    """Verify uncommitted agents remain invisible externally."""

    with create_session() as first, create_session() as second:
        try:
            agent = Agent(
                name=f"Isolation Agent {uuid4().hex[:8]}",
                agent_type=AgentType.FINANCE,
            )

            first.add(agent)
            first.flush()

            agent_id = agent.id

            assert first.get(Agent, agent_id) is not None
            assert second.get(Agent, agent_id) is None

            first.rollback()

            assert second.get(Agent, agent_id) is None

        finally:
            first.rollback()
            second.rollback()


def test_agent_transaction_rollback():
    """Verify rollback removes uncommitted agent records."""

    with create_session() as session:
        try:
            agent = Agent(
                name=f"Rollback Agent {uuid4().hex[:8]}",
                agent_type=AgentType.RESEARCH,
            )

            session.add(agent)
            session.flush()

            agent_id = agent.id

            assert session.get(Agent, agent_id) is not None

            session.rollback()

            assert session.get(Agent, agent_id) is None

        finally:
            session.rollback()


def test_task_transaction_rollback():
    """Verify rollback removes uncommitted task records."""

    with create_session() as session:
        try:
            task = Task(
                title=f"Rollback Task {uuid4().hex[:8]}",
                status=TaskStatus.PENDING,
            )

            session.add(task)
            session.flush()

            task_id = task.id

            assert session.get(Task, task_id) is not None

            session.rollback()

            assert session.get(Task, task_id) is None

        finally:
            session.rollback()


def test_nested_transaction_rollback(db_session: Session):
    """Verify savepoint rollback restores task state."""

    task = Task(
        title="Nested transaction verification",
        status=TaskStatus.PENDING,
    )

    db_session.add(task)
    db_session.flush()

    task_id = task.id

    nested = db_session.begin_nested()

    task.status = TaskStatus.QUEUED
    db_session.flush()

    assert task.status == TaskStatus.QUEUED

    nested.rollback()

    db_session.expire_all()

    restored = db_session.get(Task, task_id)

    assert restored is not None
    assert restored.status == TaskStatus.PENDING


def test_database_isolation_level():
    """Verify PostgreSQL transaction isolation."""

    with create_session() as session:
        level = session.execute(text("SHOW transaction_isolation")).scalar_one()

        assert level in {
            "read committed",
            "repeatable read",
            "serializable",
        }


def test_session_recovery_after_database_error():
    """Verify failed transactions recover after rollback."""

    with create_session() as session:
        with pytest.raises(DBAPIError):
            session.execute(text("SELECT 1 / 0"))

        session.rollback()

        result = session.execute(text("SELECT 1")).scalar_one()

        assert result == 1
