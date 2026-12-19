"""NEXUS - Permission-controlled AI tool execution."""

import asyncio
from datetime import UTC, datetime
from time import perf_counter

from app.tools.exceptions import (
    ToolNotFoundError,
    ToolValidationError,
)
from app.tools.registry import ToolRegistry
from app.tools.schemas import (
    ToolCall,
    ToolExecutionStatus,
    ToolResult,
    ToolRiskLevel,
)


class ToolExecutionEngine:
    """Execute explicitly permitted tools."""

    def __init__(
        self,
        registry: ToolRegistry,
        *,
        allowed_tools: frozenset[str] = frozenset(),
    ) -> None:
        self.registry = registry
        self.allowed_tools = frozenset(allowed_tools)

    async def execute(self, call: ToolCall) -> ToolResult:
        """Validate permissions, arguments and execution results."""

        started = perf_counter()

        def result(
            status: ToolExecutionStatus,
            *,
            output: dict | None = None,
            error: str | None = None,
        ) -> ToolResult:
            return ToolResult(
                call_id=call.call_id,
                tool_name=call.tool_name,
                status=status,
                output=output,
                error_message=error,
                latency_ms=round(
                    (perf_counter() - started) * 1000,
                    2,
                ),
                completed_at=(
                    None
                    if status == ToolExecutionStatus.AWAITING_APPROVAL
                    else datetime.now(UTC)
                ),
            )

        try:
            tool = self.registry.get(call.tool_name)

            definition = tool.definition

            if not definition.enabled:
                return result(
                    ToolExecutionStatus.REJECTED,
                    error="Tool is disabled.",
                )

            if call.tool_name not in self.allowed_tools:
                return result(
                    ToolExecutionStatus.REJECTED,
                    error="Tool permission denied.",
                )

            arguments = tool.validate_input(call.arguments)

            if (
                definition.requires_approval
                or not definition.read_only
                or definition.risk_level
                in {
                    ToolRiskLevel.HIGH,
                    ToolRiskLevel.CRITICAL,
                }
            ):
                return result(
                    ToolExecutionStatus.AWAITING_APPROVAL,
                    error="Human approval is required.",
                )

            async with asyncio.timeout(definition.timeout_seconds):
                raw_output = await tool.execute(arguments)

            validated = tool.validate_output(raw_output)

            return result(
                ToolExecutionStatus.COMPLETED,
                output=validated.model_dump(mode="json"),
            )

        except ToolNotFoundError:
            return result(
                ToolExecutionStatus.REJECTED,
                error="Tool is not registered.",
            )

        except ToolValidationError:
            return result(
                ToolExecutionStatus.FAILED,
                error="Tool input or output validation failed.",
            )

        except TimeoutError:
            return result(
                ToolExecutionStatus.TIMEOUT,
                error="Tool execution timed out.",
            )

        except Exception:
            return result(
                ToolExecutionStatus.FAILED,
                error="Tool execution failed.",
            )
