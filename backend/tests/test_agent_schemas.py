"""
NEXUS - Agent Schema Validation Tests.

Verifies agent creation, input validation,
partial updates, serialization and pagination.
"""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.models.enums import AgentStatus, AgentType
from app.schemas.agent import (
    AgentCreate,
    AgentListResponse,
    AgentResponse,
    AgentSummary,
    AgentUpdate,
)

# ==========================================
# Agent Creation
# ==========================================


def test_valid_agent_creation():
    """Verify agent creation and default settings."""

    agent = AgentCreate(
        name="Market Research Agent",
        agent_type=AgentType.RESEARCH,
        department="Sales",
    )

    assert agent.name == "Market Research Agent"
    assert agent.agent_type == AgentType.RESEARCH
    assert agent.department == "Sales"
    assert agent.temperature == pytest.approx(0.3)
    assert agent.max_steps == 10
    assert agent.requires_approval is True


# ==========================================
# Boundary Validation
# ==========================================


@pytest.mark.parametrize(
    ("temperature", "max_steps"),
    [
        (0.0, 1),
        (2.0, 100),
    ],
)
def test_valid_agent_boundaries(temperature, max_steps):
    """Verify minimum and maximum permitted values."""

    agent = AgentCreate(
        name="Boundary Test Agent",
        agent_type=AgentType.RESEARCH,
        temperature=temperature,
        max_steps=max_steps,
    )

    assert agent.temperature == temperature
    assert agent.max_steps == max_steps


# ==========================================
# Invalid Agent Creation
# ==========================================


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", ""),
        ("name", "   "),
        ("name", "A" * 151),
        ("temperature", -0.1),
        ("temperature", 2.1),
        ("temperature", float("nan")),
        ("max_steps", 0),
        ("max_steps", 101),
        ("agent_type", "invalid_agent"),
        ("department", "A" * 101),
    ],
)
def test_invalid_agent_creation(field, value):
    """Reject invalid agent configuration values."""

    payload = {
        "name": "Validation Agent",
        "agent_type": "research",
    }

    payload[field] = value

    with pytest.raises(ValidationError) as error:
        AgentCreate.model_validate(payload)

    assert any(item["loc"] == (field,) for item in error.value.errors())


# ==========================================
# Unexpected Input Fields
# ==========================================


def test_reject_unknown_fields():
    """Prevent unexpected API input fields."""

    payload = {
        "name": "Research Agent",
        "agent_type": "research",
        "is_admin": True,
    }

    with pytest.raises(ValidationError) as error:
        AgentCreate.model_validate(payload)

    assert error.value.errors()[0]["type"] == "extra_forbidden"


# ==========================================
# Agent Updates
# ==========================================


def test_valid_partial_update():
    """Verify partial configuration updates."""

    update = AgentUpdate(
        temperature=0.7,
        max_steps=20,
    )

    result = update.model_dump(exclude_unset=True)

    assert result == {
        "temperature": 0.7,
        "max_steps": 20,
    }


def test_empty_agent_update():
    """Reject empty update requests."""

    with pytest.raises(
        ValidationError,
        match="At least one field must be provided",
    ):
        AgentUpdate()


def test_nullable_field_update():
    """Allow optional fields to be cleared."""

    update = AgentUpdate(description=None)

    assert update.model_dump(exclude_unset=True) == {
        "description": None,
    }


# ==========================================
# Non-Nullable Field Protection
# ==========================================


@pytest.mark.parametrize(
    "field",
    [
        "name",
        "agent_type",
        "status",
        "temperature",
        "max_steps",
        "requires_approval",
    ],
)
def test_reject_null_required_fields(field):
    """Prevent null values in required database fields."""

    with pytest.raises(
        ValidationError,
        match=f"{field} cannot be null",
    ):
        AgentUpdate.model_validate({field: None})


# ==========================================
# Response Serialization
# ==========================================


def test_agent_response_serialization():
    """Verify response serialization and summary fields."""

    agent_id = uuid4()
    timestamp = datetime.now(UTC)

    agent = AgentResponse(
        id=agent_id,
        name="Finance Intelligence Agent",
        agent_type=AgentType.FINANCE,
        department="Finance",
        status=AgentStatus.ACTIVE,
        model_provider="openai",
        model_name=None,
        is_archived=False,
        requires_approval=True,
        system_prompt="Analyse financial reports.",
        created_at=timestamp,
        updated_at=timestamp,
    )

    result = agent.model_dump(mode="json")

    assert result["id"] == str(agent_id)
    assert result["agent_type"] == "finance"
    assert result["status"] == "active"
    assert result["is_archived"] is False

    summary = AgentSummary.model_validate(agent)

    assert summary.id == agent_id
    assert summary.department == "Finance"
    assert "system_prompt" not in summary.model_dump()

    page = AgentListResponse(
        items=[summary],
        total=1,
        page=1,
        page_size=10,
        total_pages=1,
    )

    assert page.total == 1
    assert len(page.items) == 1


# ==========================================
# Pagination Validation
# ==========================================


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("page", 0),
        ("page_size", 101),
        ("total", -1),
    ],
)
def test_invalid_pagination(field, value):
    """Reject invalid pagination parameters."""

    payload = {
        "items": [],
        "total": 0,
        "page": 1,
        "page_size": 10,
        "total_pages": 0,
    }

    payload[field] = value

    with pytest.raises(ValidationError) as error:
        AgentListResponse.model_validate(payload)

    assert any(item["loc"] == (field,) for item in error.value.errors())
