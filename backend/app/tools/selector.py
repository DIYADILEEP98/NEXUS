"""NEXUS - AI-powered tool selection."""

import json
import re
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.tools.exceptions import (
    ToolExecutionError,
    ToolPermissionError,
    ToolTimeoutError,
    ToolValidationError,
)
from app.tools.registry import ToolRegistry


class ToolSelection(BaseModel):
    """Structured AI tool selection."""

    model_config = ConfigDict(extra="forbid")

    tool_name: Literal["financial_calculator", "none"]

    revenue: str | None = None

    expenses: str | None = None

    currency: str | None = None

    reasoning: str = Field(
        min_length=1,
        max_length=500,
    )


class AIToolSelector:
    """Select permitted tools using local AI."""

    def __init__(
        self,
        registry: ToolRegistry,
        *,
        allowed_tools: frozenset[str],
        model: str = "qwen3:4b",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.registry = registry
        self.allowed_tools = frozenset(allowed_tools)
        self.model = model

        self.client = httpx.AsyncClient(
            base_url="http://127.0.0.1:11434",
            timeout=120.0,
            trust_env=False,
            transport=transport,
        )

    def available_tools(self) -> list[dict]:
        """Return permitted and enabled tool schemas."""

        return [
            self.registry.get(tool.name).to_function_schema()
            for tool in self.registry.list_tools()
            if tool.name in self.allowed_tools and tool.name == "financial_calculator"
        ]

    @staticmethod
    def _has_financial_inputs(instruction: str) -> bool:
        """Check whether required financial inputs exist."""

        revenue = re.search(
            r"\brevenue\b\s*(?:(?:is|of)\s+|[:=]\s*)?"
            r"(?:[A-Za-z]{3}\s+)?[0-9]+",
            instruction,
            re.IGNORECASE,
        )

        expenses = re.search(
            r"\bexpenses\b\s*(?:(?:are|of)\s+|[:=]\s*)?"
            r"(?:[A-Za-z]{3}\s+)?[0-9]+",
            instruction,
            re.IGNORECASE,
        )

        return revenue is not None and expenses is not None

    async def select(self, instruction: str) -> ToolSelection:
        """Select a tool from a natural-language instruction."""

        if not instruction.strip() or len(instruction) > 5000:
            raise ToolValidationError("Invalid instruction length.")

        tools = self.available_tools()

        if not tools:
            raise ToolPermissionError("No permitted tools available.")

        if not self._has_financial_inputs(instruction):
            return ToolSelection(
                tool_name="none",
                revenue=None,
                expenses=None,
                currency=None,
                reasoning=("No eligible tool matches the supplied request."),
            )

        system_prompt = (
            "You are the NEXUS tool selection assistant. "
            "Select financial_calculator for requests involving "
            "profit, expenses, revenue or profit margin. "
            "Extract revenue and expenses exactly as provided. "
            "Return monetary arguments as decimal strings without commas. "
            "Use the explicitly provided three-letter currency code. "
            "Never invent missing financial values. "
            "Select none if information is missing or ambiguous, "
            "or if the request is unrelated to available tools. "
            "Provide a short selection justification. "
            "Do not calculate financial results. "
            "Return JSON matching the required schema."
        )

        payload = {
            "model": self.model,
            "stream": False,
            "think": False,
            "format": ToolSelection.model_json_schema(),
            "messages": [
                {
                    "role": "system",
                    "content": (
                        system_prompt + "\nAvailable tools:\n" + json.dumps(tools)
                    ),
                },
                {
                    "role": "user",
                    "content": instruction,
                },
            ],
            "options": {
                "temperature": 0.0,
                "num_predict": 512,
                "num_ctx": 4096,
            },
        }

        try:
            response = await self.client.post(
                "/api/chat",
                json=payload,
            )

            response.raise_for_status()

            data = response.json()

            if data.get("done") is not True:
                raise ToolExecutionError("Incomplete AI tool selection.")

            if data.get("done_reason") == "length":
                raise ToolExecutionError("AI tool selection was truncated.")

            selection = ToolSelection.model_validate_json(data["message"]["content"])

        except httpx.TimeoutException as exc:
            raise ToolTimeoutError("Ollama tool selection timed out.") from exc

        except httpx.HTTPError as exc:
            raise ToolExecutionError("Unable to contact Ollama.") from exc

        except (
            KeyError,
            TypeError,
            ValueError,
            AttributeError,
            ValidationError,
        ) as exc:
            raise ToolValidationError("Invalid AI tool selection response.") from exc

        if selection.tool_name == "none":
            return selection

        permitted = {tool["function"]["name"] for tool in self.available_tools()}

        if selection.tool_name not in permitted:
            raise ToolPermissionError("Selected tool is not permitted.")

        return selection

    async def close(self) -> None:
        """Release HTTP resources."""

        await self.client.aclose()

    async def __aenter__(self) -> AIToolSelector:
        return self

    async def __aexit__(
        self,
        exc_type,
        exc_value,
        traceback,
    ) -> None:
        await self.close()
