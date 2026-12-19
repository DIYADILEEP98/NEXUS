"""NEXUS - Tool framework exceptions."""

from app.core.exceptions import NexusError


class ToolError(NexusError):
    """Base tool framework exception."""


class ToolNotFoundError(ToolError):
    """Requested tool is unavailable."""


class DuplicateToolError(ToolError):
    """Tool already registered."""


class ToolValidationError(ToolError):
    """Invalid tool input or output."""


class ToolExecutionError(ToolError):
    """Tool execution failed."""


class ToolPermissionError(ToolError):
    """Tool execution is forbidden."""


class ToolTimeoutError(ToolError):
    """Tool execution exceeded its timeout."""


class ToolApprovalRequiredError(ToolError):
    """Human approval is required."""
