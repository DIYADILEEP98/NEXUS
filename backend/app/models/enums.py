"""
NEXUS - Application Enumerations

Standardised values for AI agents,
business tasks and execution states.
"""

from enum import StrEnum

# ==========================================
# AI Agent Types
# ==========================================


class AgentType(StrEnum):
    """Supported AI agent categories."""

    ORCHESTRATOR = "orchestrator"
    RESEARCH = "research"
    SALES = "sales"
    FINANCE = "finance"
    DOCUMENT = "document"
    ANALYTICS = "analytics"
    COMMUNICATION = "communication"
    SUPPORT = "support"
    VALIDATION = "validation"
    CUSTOM = "custom"


# ==========================================
# Agent Status
# ==========================================


class AgentStatus(StrEnum):
    """Operational status of an AI agent."""

    ACTIVE = "active"
    INACTIVE = "inactive"
    DISABLED = "disabled"


# ==========================================
# Task Status
# ==========================================


class TaskStatus(StrEnum):
    """Execution lifecycle of a task."""

    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


# ==========================================
# Task Priority
# ==========================================


class TaskPriority(StrEnum):
    """Business task priority levels."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"
