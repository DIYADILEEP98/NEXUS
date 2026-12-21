"""NEXUS - Task ownership and department isolation tests."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.core.passwords import password_service
from app.core.permissions import Permission
from app.core.query_policy import query_policy
from app.models import Task
from app.models.user import UserRole
from app.repositories.user import UserRepository
from app.schemas.auth import UserResponse


@pytest.fixture(scope="module")
def password_hash():
    return password_service.hash_password(password_service.generate_password())


@pytest.fixture
def resources(db_session, password_hash):
    repository = UserRepository(db_session)

    first = repository.create(
        email=f"finance-{uuid4().hex}@example.com",
        full_name="Finance User",
        password_hash=password_hash,
    )

    second = repository.create(
        email=f"sales-{uuid4().hex}@example.com",
        full_name="Sales User",
        password_hash=password_hash,
    )

    tasks = [
        Task(
            title="Owned Finance Task",
            department="Finance",
            owner_id=first.id,
        ),
        Task(
            title="Assigned Finance Task",
            department="Finance",
            owner_id=second.id,
            assigned_user_id=first.id,
        ),
        Task(
            title="Other Finance Task",
            department="Finance",
            owner_id=second.id,
        ),
        Task(
            title="Sales Department Task",
            department="Sales",
            owner_id=second.id,
        ),
        Task(
            title="Unassigned Legacy Task",
            department=None,
        ),
    ]

    db_session.add_all(tasks)
    db_session.flush()

    return first.id, tasks


def make_user(user_id, role):
    now = datetime.now(UTC)

    return UserResponse(
        id=user_id,
        email="task-security@example.com",
        full_name="Task Security User",
        role=role,
        department="Finance",
        is_active=True,
        is_verified=True,
        created_at=now,
        updated_at=now,
    )


def visible_tasks(db, user, tasks, permission):
    statement = select(Task).where(Task.id.in_([task.id for task in tasks]))

    statement = query_policy.apply(
        statement,
        user,
        permission,
        department_column=Task.department,
        owner_column=Task.owner_id,
        assigned_column=Task.assigned_user_id,
    )

    return set(db.scalars(statement).all())


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        (UserRole.ADMIN, [0, 1, 2, 3, 4]),
        (UserRole.MANAGER, [0, 1, 2]),
        (UserRole.ANALYST, [0, 1, 2]),
        (UserRole.OPERATOR, [0, 1]),
        (UserRole.VIEWER, [0, 1]),
    ],
)
def test_task_visibility(
    db_session,
    resources,
    role,
    expected,
):
    user_id, tasks = resources
    user = make_user(user_id, role)

    result = visible_tasks(
        db_session,
        user,
        tasks,
        Permission.TASK_READ,
    )

    print(f"\n{role.value.upper()} | Visible tasks: {len(result)}")

    assert result == {tasks[index] for index in expected}


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        (UserRole.ADMIN, 5),
        (UserRole.MANAGER, 3),
        (UserRole.ANALYST, 3),
        (UserRole.OPERATOR, 2),
        (UserRole.VIEWER, 0),
    ],
)
def test_task_execution_scope(
    db_session,
    resources,
    role,
    expected,
):
    user_id, tasks = resources
    user = make_user(user_id, role)

    result = visible_tasks(
        db_session,
        user,
        tasks,
        Permission.TASK_EXECUTE,
    )

    print(f"\n{role.value.upper()} | Executable tasks: {len(result)}")

    assert len(result) == expected


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        (UserRole.ADMIN, 5),
        (UserRole.MANAGER, 3),
        (UserRole.ANALYST, 0),
        (UserRole.OPERATOR, 0),
        (UserRole.VIEWER, 0),
    ],
)
def test_task_approval_scope(
    db_session,
    resources,
    role,
    expected,
):
    user_id, tasks = resources
    user = make_user(user_id, role)

    result = visible_tasks(
        db_session,
        user,
        tasks,
        Permission.TASK_APPROVE,
    )

    print(f"\n{role.value.upper()} | Approvable tasks: {len(result)}")

    assert len(result) == expected


@pytest.mark.parametrize("role", list(UserRole))
def test_inactive_user_denied(
    db_session,
    resources,
    role,
):
    user_id, tasks = resources
    user = make_user(user_id, role)
    user.is_active = False

    assert not visible_tasks(
        db_session,
        user,
        tasks,
        Permission.TASK_READ,
    )


@pytest.mark.parametrize("role", list(UserRole))
def test_unverified_user_denied(
    db_session,
    resources,
    role,
):
    user_id, tasks = resources
    user = make_user(user_id, role)
    user.is_verified = False

    assert not visible_tasks(
        db_session,
        user,
        tasks,
        Permission.TASK_READ,
    )


def test_cross_department_owner_denied(db_session, resources):
    user_id, tasks = resources

    user = make_user(user_id, UserRole.OPERATOR)

    tasks[3].owner_id = user_id
    db_session.flush()

    result = visible_tasks(
        db_session,
        user,
        tasks,
        Permission.TASK_READ,
    )

    assert tasks[3] not in result


def test_cross_department_assignment_denied(db_session, resources):
    user_id, tasks = resources

    user = make_user(user_id, UserRole.VIEWER)

    tasks[3].assigned_user_id = user_id
    db_session.flush()

    result = visible_tasks(
        db_session,
        user,
        tasks,
        Permission.TASK_READ,
    )

    assert tasks[3] not in result
