"""
NEXUS - Readiness and Database Session Tests.

Verifies API readiness, database failures,
session creation, rollback and resource cleanup.
"""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.dependencies import get_db
from app.database.session import (
    create_session,
    get_engine,
    get_session_factory,
)
from app.main import app

# ==========================================
# TC21 - Readiness Success
# ==========================================


def test_readiness_success():
    """Verify readiness with a working database."""

    with TestClient(app) as client:
        response = client.get("/ready")

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "ready"
    assert data["service"] == settings.APP_NAME
    assert data["version"] == settings.APP_VERSION
    assert data["components"]["api"] == "healthy"
    assert data["components"]["database"] == "connected"


# ==========================================
# TC22 - Database Failure
# ==========================================


def test_readiness_database_failure():
    """Verify readiness during a database failure."""

    mock_session = MagicMock(spec=Session)

    mock_session.execute.side_effect = SQLAlchemyError("Database unavailable")

    with (
        patch(
            "app.database.dependencies.create_session",
            return_value=mock_session,
        ),
        TestClient(app) as client,
    ):
        response = client.get("/ready")

    assert response.status_code == 503

    data = response.json()

    assert data["status"] == "not_ready"
    assert data["components"]["api"] == "healthy"
    assert data["components"]["database"] == "disconnected"

    mock_session.close.assert_called_once()


# ==========================================
# TC23 - Network Failure
# ==========================================


def test_readiness_network_failure():
    """Verify readiness during a network failure."""

    mock_session = MagicMock(spec=Session)

    mock_session.execute.side_effect = OSError("Network connection failed")

    with (
        patch(
            "app.database.dependencies.create_session",
            return_value=mock_session,
        ),
        TestClient(app) as client,
    ):
        response = client.get("/ready")

    assert response.status_code == 503

    data = response.json()

    assert data["status"] == "not_ready"
    assert data["components"]["api"] == "healthy"
    assert data["components"]["database"] == "disconnected"

    mock_session.close.assert_called_once()


# ==========================================
# TC24 - Session Creation
# ==========================================


def test_database_session_creation():
    """Verify independent SQLAlchemy sessions."""

    with (
        create_session() as first_session,
        create_session() as second_session,
    ):
        assert isinstance(first_session, Session)
        assert isinstance(second_session, Session)

        assert first_session is not second_session
        assert first_session.autoflush is False
        assert first_session.expire_on_commit is False

        assert first_session.get_bind() is get_engine()


# ==========================================
# TC25 - Session Rollback and Cleanup
# ==========================================


def test_database_session_rollback():
    """Verify rollback and cleanup after an exception."""

    mock_session = MagicMock(spec=Session)

    with patch(
        "app.database.dependencies.create_session",
        return_value=mock_session,
    ):
        dependency = get_db()

        session = next(dependency)

        assert session is mock_session

        with pytest.raises(
            RuntimeError,
            match="Simulated execution failure",
        ):
            dependency.throw(RuntimeError("Simulated execution failure"))

    mock_session.rollback.assert_called_once()
    mock_session.close.assert_called_once()


# ==========================================
# TC26 - Engine and Session Factory Caching
# ==========================================


def test_database_engine_caching():
    """Verify database engine and factory reuse."""

    first_engine = get_engine()
    second_engine = get_engine()

    first_factory = get_session_factory()
    second_factory = get_session_factory()

    assert first_engine is second_engine
    assert first_factory is second_factory
