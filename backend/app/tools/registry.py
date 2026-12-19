"""NEXUS - Enterprise AI tool registry."""

from typing import Any

from app.tools.base import BaseTool
from app.tools.exceptions import (
    DuplicateToolError,
    ToolNotFoundError,
)
from app.tools.schemas import ToolCategory, ToolDefinition


class ToolRegistry:
    """Register, discover and manage AI tools."""

    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        """Register a unique tool."""

        if not isinstance(tool, BaseTool):
            raise TypeError("Tool must inherit from BaseTool.")

        name = tool.definition.name

        if name in self._tools:
            raise DuplicateToolError(f"Tool already registered: {name}")

        self._tools[name] = tool

    def get(self, name: str) -> BaseTool:
        """Retrieve a registered tool."""

        if name not in self._tools:
            raise ToolNotFoundError(f"Tool not found: {name}")

        return self._tools[name]

    def unregister(self, name: str) -> None:
        """Remove a registered tool."""

        self.get(name)

        del self._tools[name]

    def is_registered(self, name: str) -> bool:
        """Check tool registration."""

        return name in self._tools

    def list_tools(
        self,
        category: ToolCategory | None = None,
        enabled_only: bool = True,
    ) -> list[ToolDefinition]:
        """Discover registered tools."""

        definitions = []

        for tool in self._tools.values():
            definition = tool.definition

            if enabled_only and not definition.enabled:
                continue

            if category is not None and definition.category != category:
                continue

            definitions.append(definition)

        return sorted(
            definitions,
            key=lambda item: item.name,
        )

    def function_schemas(self) -> list[dict[str, Any]]:
        """Export enabled tool definitions."""

        return [
            self.get(definition.name).to_function_schema()
            for definition in self.list_tools()
        ]

    def __len__(self) -> int:
        """Return registered tool count."""

        return len(self._tools)
