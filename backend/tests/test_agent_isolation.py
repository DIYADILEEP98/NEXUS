"""NEXUS - Agent database isolation tests."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.core.passwords import password_service
from app.core.permissions import Permission
from app.core.query_policy import query_policy
from app.models import Agent, AgentType
from app.models.user import UserRole
from app.repositories.user import UserRepository
from app.schemas.auth import UserResponse


@pytest.fixture(scope="module")
def password_hash():
    return password_service.hash_password(password_service.generate_password())


@pytest.fixture
def resources(db_session, password_hash):
    users = UserRepository(db_session)

    first = users.create(
        email=f"finance-{uuid4().hex}@example.com",
        full_name="Finance Test User",
        password_hash=password_hash,
    )

    second = users.create(
        email=f"sales-{uuid4().hex}@example.com",
        full_name="Sales Test User",
        password_hash=password_hash,
    )

    agents = [
        Agent(
            name="Owned Finance Agent",
            agent_type=AgentType.FINANCE,
            department="Finance",
            owner_id=first.id,
        ),
        Agent(
            name="Assigned Finance Agent",
            agent_type=AgentType.FINANCE,
            department="Finance",
            owner_id=second.id,
            assigned_user_id=first.id,
        ),
        Agent(
            name="Other Finance Agent",
            agent_type=AgentType.FINANCE,
            department="Finance",
            owner_id=second.id,
        ),
        Agent(
            name="Sales Agent",
            agent_type=AgentType.SALES,
            department="Sales",
            owner_id=second.id,
        ),
        Agent(
            name="Unassigned Agent",
            agent_type=AgentType.RESEARCH,
            department=None,
        ),
    ]

    db_session.add_all(agents)
    db_session.flush()

    return first.id, agents


def make_identity(user_id, role, department="Finance"):
    now = datetime.now(UTC)

    return UserResponse(
        id=user_id,
        email="isolation@example.com",
        full_name="Isolation Test",
        role=role,
        department=department,
        is_active=True,
        is_verified=True,
        created_at=now,
        updated_at=now,
    )


def visible_agents(db, user, agents):
    statement = select(Agent).where(Agent.id.in_([agent.id for agent in agents]))

    statement = query_policy.apply(
        statement,
        user,
        Permission.AGENT_READ,
        department_column=Agent.department,
        owner_column=Agent.owner_id,
        assigned_column=Agent.assigned_user_id,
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
def test_agent_visibility(
    db_session,
    resources,
    role,
    expected,
):
    user_id, agents = resources

    user = make_identity(user_id, role)

    result = visible_agents(db_session, user, agents)

    assert result == {agents[index] for index in expected}


@pytest.mark.parametrize(
    "role",
    [
        UserRole.MANAGER,
        UserRole.ANALYST,
        UserRole.OPERATOR,
        UserRole.VIEWER,
    ],
)
def test_missing_department_denied(
    db_session,
    resources,
    role,
):
    user_id, agents = resources

    user = make_identity(user_id, role, None)

    assert not visible_agents(db_session, user, agents)


@pytest.mark.parametrize("role", list(UserRole))
def test_disabled_account_denied(
    db_session,
    resources,
    role,
):
    user_id, agents = resources

    user = make_identity(user_id, role)
    user.is_active = False

    assert not visible_agents(db_session, user, agents)


@pytest.mark.parametrize("role", list(UserRole))
def test_unverified_account_denied(
    db_session,
    resources,
    role,
):
    user_id, agents = resources

    user = make_identity(user_id, role)
    user.is_verified = False

    assert not visible_agents(db_session, user, agents)


def test_cross_department_ownership_denied(
    db_session,
    resources,
):
    user_id, agents = resources

    user = make_identity(user_id, UserRole.OPERATOR)

    agents[3].owner_id = user_id

    db_session.flush()

    result = visible_agents(db_session, user, agents)

    assert agents[3] not in result


def test_cross_department_assignment_denied(
    db_session,
    resources,
):
    user_id, agents = resources

    user = make_identity(user_id, UserRole.VIEWER)

    agents[3].assigned_user_id = user_id

    db_session.flush()

    result = visible_agents(db_session, user, agents)

    assert agents[3] not in result
