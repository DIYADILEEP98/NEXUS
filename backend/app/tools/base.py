"""NEXUS - Abstract AI tool interface."""

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, ValidationError

from app.tools.exceptions import ToolValidationError
from app.tools.schemas import ToolDefinition


class BaseTool(ABC):
    """Common interface for enterprise AI tools."""

    @property
    @abstractmethod
    def definition(self) -> ToolDefinition:
        """Return tool metadata."""
        raise NotImplementedError

    @property
    @abstractmethod
    def input_schema(self) -> type[BaseModel]:
        """Return input validation schema."""
        raise NotImplementedError

    @property
    @abstractmethod
    def output_schema(self) -> type[BaseModel]:
        """Return output validation schema."""
        raise NotImplementedError

    def validate_input(
        self,
        arguments: dict[str, Any],
    ) -> BaseModel:
        """Validate tool arguments."""

        try:
            return self.input_schema.model_validate(arguments)

        except ValidationError as exc:
            raise ToolValidationError(
                f"Invalid input for tool: {self.definition.name}"
            ) from exc

    def validate_output(
        self,
        output: dict[str, Any],
    ) -> BaseModel:
        """Validate execution results."""

        try:
            return self.output_schema.model_validate(output)

        except ValidationError as exc:
            raise ToolValidationError(
                f"Invalid output for tool: {self.definition.name}"
            ) from exc

    def to_function_schema(self) -> dict[str, Any]:
        """Generate an LLM-compatible function schema."""

        return {
            "type": "function",
            "function": {
                "name": self.definition.name,
                "description": self.definition.description,
                "parameters": self.input_schema.model_json_schema(),
            },
        }

    @abstractmethod
    async def execute(
        self,
        arguments: BaseModel,
    ) -> dict[str, Any]:
        """Execute validated tool arguments."""
        raise NotImplementedError
