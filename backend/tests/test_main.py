"""
NEXUS - Backend API Tests

Automated tests for the application information,
health check and configuration functionality.
"""

import asyncio

import httpx
import pytest

from app.core.config import Settings, settings
from app.main import app


# ==========================================
# API testing helper
# ==========================================


async def send_request(method: str, path: str) -> httpx.Response:
    """Send a request directly to the FastAPI application."""

    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        return await client.request(method, path)


def request(method: str, path: str) -> httpx.Response:
    """Run an asynchronous API request from a normal test."""

    return asyncio.run(send_request(method, path))


# ==========================================
# Application information tests
# ==========================================


def test_root_status_code():
    """TC01: Verify root endpoint availability."""

    response = request("GET", "/")

    assert response.status_code == 200


def test_application_name():
    """TC02: Verify the application name."""

    response = request("GET", "/")

    data = response.json()

    assert data["application"] == settings.APP_NAME


def test_application_status():
    """TC03: Verify application running status."""

    response = request("GET", "/")

    data = response.json()

    assert data["status"] == "running"


def test_application_version():
    """TC04: Verify the configured application version."""

    response = request("GET", "/")

    data = response.json()

    assert data["version"] == settings.APP_VERSION


def test_response_content_type():
    """TC05: Verify JSON response format."""

    response = request("GET", "/")

    assert response.headers["content-type"].startswith(
        "application/json"
    )


# ==========================================
# Health endpoint tests
# ==========================================


def test_health_status_code():
    """TC06: Verify health endpoint availability."""

    response = request("GET", "/health")

    assert response.status_code == 200


def test_health_response():
    """TC07: Verify health response contents."""

    response = request("GET", "/health")

    data = response.json()

    assert data == {
        "status": "healthy",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
    }


# ==========================================
# Error handling tests
# ==========================================


def test_invalid_endpoint():
    """TC08: Verify handling of unknown endpoints."""

    response = request("GET", "/invalid-endpoint")

    assert response.status_code == 404


def test_unsupported_method():
    """TC09: Verify unsupported HTTP methods."""

    response = request("POST", "/health")

    assert response.status_code == 405


# ==========================================
# Configuration tests
# ==========================================


def test_environment_override(
    monkeypatch: pytest.MonkeyPatch,
):
    """TC10: Verify environment variable overrides."""

    monkeypatch.setenv("APP_NAME", "NEXUS_TEST")

    test_settings = Settings()

    assert test_settings.APP_NAME == "NEXUS_TEST"