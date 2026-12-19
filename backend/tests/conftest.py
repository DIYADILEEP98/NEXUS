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
