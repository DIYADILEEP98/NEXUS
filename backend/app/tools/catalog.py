"""NEXUS - Built-in enterprise tool catalogue."""

from app.tools.finance.calculator import FinancialCalculatorTool
from app.tools.registry import ToolRegistry


def build_tool_registry() -> ToolRegistry:
    """Register available enterprise tools."""

    registry = ToolRegistry()

    registry.register(FinancialCalculatorTool())

    return registry


tool_registry = build_tool_registry()
