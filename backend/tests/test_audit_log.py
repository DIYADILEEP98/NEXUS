"""NEXUS - Audit logging integration tests."""

from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.repositories.audit_log import AuditLogRepository
from app.schemas.audit_event import (
    AuditAction,
    AuditEvent,
    AuditOutcome,
    AuditSeverity,
)
from app.services.audit_log import AuditLogService


@pytest.fixture
def repository(db_session):
    return AuditLogRepository(db_session)


@pytest.fixture
def event():
    return AuditEvent(
        action=AuditAction.TASK_EXECUTED,
        outcome=AuditOutcome.SUCCESS,
        actor_id=uuid4(),
        resource_id=uuid4(),
        resource_type="task",
        status_code=200,
        duration_ms=1250.5,
    )


def test_create_event(repository, event):
    saved = repository.create(event)

    assert saved.event_id == event.event_id
    assert saved.action == "task_executed"
    assert saved.outcome == "success"
    assert saved.severity == "info"


def test_event_retrieval(repository, event, db_session):
    repository.create(event)
    db_session.expunge_all()

    saved = repository.get_by_id(event.event_id)

    assert saved is not None
    assert saved.actor_id == event.actor_id
    assert saved.resource_id == event.resource_id


def test_missing_event(repository):
    assert repository.get_by_id(uuid4()) is None


def test_event_count(repository, event):
    before = repository.count()

    repository.create(event)

    assert repository.count() == before + 1


def test_service_record(db_session, event):
    service = AuditLogService(db_session)

    assert service.record(event) == event.event_id


@pytest.mark.parametrize(
    "field",
    ["actor_id", "request_id", "resource_id"],
)
def test_event_filters(repository, event, field):
    repository.create(event)

    results = repository.list_events(**{field: getattr(event, field)})

    assert len(results) == 1
    assert results[0].event_id == event.event_id


def test_action_filter(repository, event):
    repository.create(event)

    results = repository.list_events(
        actor_id=event.actor_id,
        action="task_executed",
    )

    assert len(results) == 1


def test_outcome_filter(repository, event):
    repository.create(event)

    results = repository.list_events(
        actor_id=event.actor_id,
        outcome="denied",
    )

    assert results == []


@pytest.mark.parametrize(
    ("offset", "limit"),
    [
        (-1, 10),
        (0, 0),
        (0, 101),
        (0, -1),
    ],
)
def test_invalid_pagination(repository, offset, limit):
    with pytest.raises(ValueError):
        repository.list_events(offset=offset, limit=limit)


@pytest.mark.parametrize(
    "status_code",
    [99, 600, -1, 1000],
)
def test_invalid_status_code(status_code):
    with pytest.raises(ValidationError):
        AuditEvent(
            action=AuditAction.LOGIN,
            outcome=AuditOutcome.SUCCESS,
            resource_type="authentication",
            status_code=status_code,
        )


@pytest.mark.parametrize(
    "duration",
    [-1, float("inf"), float("nan")],
)
def test_invalid_duration(duration):
    with pytest.raises(ValidationError):
        AuditEvent(
            action=AuditAction.LOGIN,
            outcome=AuditOutcome.SUCCESS,
            resource_type="authentication",
            duration_ms=duration,
        )


def test_frozen_event(event):
    with pytest.raises(ValidationError):
        event.severity = AuditSeverity.CRITICAL


def test_duplicate_event(repository, event, db_session):
    repository.create(event)
    db_session.expunge_all()

    with pytest.raises(DBAPIError) as error, db_session.begin_nested():
        repository.create(event)

    assert error.value.orig.args[0]["C"] == "23505"


@pytest.mark.parametrize(
    ("privilege", "expected"),
    [
        ("SELECT", True),
        ("INSERT", True),
        ("UPDATE", False),
        ("DELETE", False),
        ("TRUNCATE", False),
    ],
)
def test_audit_permissions(db_session, privilege, expected):
    allowed = db_session.scalar(
        text("""
            SELECT has_table_privilege(
                current_user,
                'nexus.audit_logs',
                :privilege
            )
        """),
        {"privilege": privilege},
    )

    assert allowed is expected


def test_update_blocked(db_session):
    with pytest.raises(DBAPIError) as error, db_session.begin_nested():
        db_session.execute(
            text("""
                UPDATE nexus.audit_logs
                SET severity = 'critical'
                WHERE FALSE
            """)
        )

    assert error.value.orig.args[0]["C"] == "42501"


def test_delete_blocked(db_session):
    with pytest.raises(DBAPIError) as error, db_session.begin_nested():
        db_session.execute(text("DELETE FROM nexus.audit_logs WHERE FALSE"))

    assert error.value.orig.args[0]["C"] == "42501"


def test_sensitive_fields_rejected():
    with pytest.raises(ValidationError):
        AuditEvent.model_validate(
            {
                "action": "login",
                "outcome": "success",
                "resource_type": "authentication",
                "password": "dummy-test-value",
            }
        )


def test_event_timestamp(event):
    assert event.timestamp.tzinfo is not None


def test_unique_event_ids(event):
    other = AuditEvent(
        action=AuditAction.LOGIN,
        outcome=AuditOutcome.SUCCESS,
        resource_type="authentication",
    )

    assert event.event_id != other.event_id
    assert event.request_id != other.request_id
