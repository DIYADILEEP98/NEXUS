"""NEXUS application exceptions."""

from uuid import UUID


class NexusError(Exception):
    """Base exception for NEXUS business errors."""


class AgentNotFoundError(NexusError):
    """Raised when an agent cannot be found."""

    def __init__(self, agent_id: UUID):
        self.agent_id = agent_id
        super().__init__(f"Agent {agent_id} was not found")


class AgentArchivedError(NexusError):
    """Raised when an archived agent is modified."""

    def __init__(self, agent_id: UUID):
        self.agent_id = agent_id
        super().__init__(f"Agent {agent_id} is archived")


class InvalidAgentStateError(NexusError):
    """Raised when an agent transition is invalid."""


class AgentDatabaseError(NexusError):
    """Raised when an agent database operation fails."""


class InvalidPaginationError(NexusError):
    """Raised when pagination parameters are invalid."""
