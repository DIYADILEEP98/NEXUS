"""
NEXUS - Database Dependencies

Provides database sessions to FastAPI endpoints
using dependency injection.
"""

from collections.abc import Generator

from sqlalchemy.orm import Session

from app.database.session import create_session


def get_db() -> Generator[Session]:
    """Provide a database session for an API request."""

    db = create_session()

    try:
        # Provide the session to the API endpoint.
        yield db

    except Exception:
        # Reverse uncommitted changes when an error occurs.
        db.rollback()
        raise

    finally:
        # Release database resources.
        db.close()
