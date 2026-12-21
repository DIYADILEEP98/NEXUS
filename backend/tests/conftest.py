"""
NEXUS - Shared Pytest Fixtures

Provides isolated database sessions for
PostgreSQL integration testing.
"""

from collections.abc import Generator

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database.session import get_engine


@pytest.fixture
def db_session() -> Generator[Session]:
    """Create an isolated database session for each test."""

    engine = get_engine()

    # Open a database connection.
    with engine.connect() as connection:
        # Begin an outer transaction.
        transaction = connection.begin()

        # Create a session using a savepoint.
        session = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:
            # Verify the expected database and account.
            database, user = session.execute(
                text("SELECT current_database(), current_user")
            ).one()

            if database != "nexus_db" or user != "nexus_user":
                pytest.fail("Unexpected database or application account.")

            # Provide the session to the test.
            yield session

        finally:
            # Close the SQLAlchemy session.
            session.close()

            # Undo all test changes.
            if transaction.is_active:
                transaction.rollback()


@pytest.fixture
def _business_identity(monkeypatch):
    """Provide a verified test manager for business API tests."""

    from datetime import UTC, datetime
    from uuid import uuid4

    from app.api.v1.auth import get_current_user
    from app.main import app
    from app.models.user import UserRole
    from app.schemas.auth import UserResponse

    now = datetime.now(UTC)

    user = UserResponse(
        id=uuid4(),
        email="manager@example.com",
        full_name="NEXUS Test Manager",
        role=UserRole.MANAGER,
        department="Testing",
        is_active=True,
        is_verified=True,
        created_at=now,
        updated_at=now,
    )

    def authenticated_user():
        return user

    monkeypatch.setitem(
        app.dependency_overrides,
        get_current_user,
        authenticated_user,
    )

    return user


@pytest.fixture(autouse=True)
def isolated_security_audit(monkeypatch):
    """Capture automatic security audit events during tests."""

    from app.middleware import security_audit

    captured = []

    class TestAuditService:
        @staticmethod
        def record_independent(event):
            captured.append(event)
            return event.event_id

    monkeypatch.setattr(
        security_audit,
        "AuditLogService",
        TestAuditService,
    )

    return captured
