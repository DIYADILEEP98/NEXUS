"""NEXUS API exception handler tests."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import (
    InvalidPaginationError,
    NexusError,
)
from app.main import app
from app.services import AgentService


@pytest.mark.usefixtures("_business_identity")
def test_invalid_pagination_exception_handler():
    """Verify service-level pagination error handling."""

    with (
        patch.object(
            AgentService,
            "list_agents",
            side_effect=InvalidPaginationError("Invalid pagination parameters"),
        ),
        TestClient(app) as client,
    ):
        response = client.get("/api/v1/agents")

    assert response.status_code == 422

    data = response.json()

    assert data["error"]["code"] == "INVALID_PAGINATION"
    assert data["error"]["path"] == "/api/v1/agents"


@pytest.mark.usefixtures("_business_identity")
def test_unhandled_nexus_exception():
    """Verify fallback application error handling."""

    with (
        patch.object(
            AgentService,
            "list_agents",
            side_effect=NexusError("Confidential internal error details"),
        ),
        TestClient(app) as client,
    ):
        response = client.get("/api/v1/agents")

    assert response.status_code == 500

    data = response.json()

    assert data["error"]["code"] == "INTERNAL_ERROR"

    assert "Confidential internal error details" not in response.text
