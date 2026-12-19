"""NEXUS - AI execution engine."""

import json
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.guardrails.financial import (
    FinancialGuardrail,
    FinancialValidationError,
)
from app.llm.base import BaseLLMProvider
from app.llm.exceptions import LLMResponseError
from app.llm.financial_schema import (
    FinancialLLMRequest,
    FinancialRecommendations,
)
from app.llm.prompts.library import prompt_registry
from app.llm.providers.ollama import OllamaProvider
from app.llm.schemas import LLMMessage, LLMRequest, MessageRole


class ExecutionInput(BaseModel):
    """Validated AI execution configuration."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
    )

    prompt_name: str = Field(
        min_length=1,
        max_length=100,
    )

    prompt_version: int | None = Field(
        default=None,
        ge=1,
    )

    variables: dict[str, str]

    model: str = Field(
        default="qwen3:4b",
        min_length=1,
        max_length=150,
    )

    temperature: float = Field(
        default=0.3,
        ge=0,
        le=2,
    )

    max_tokens: int = Field(
        default=1024,
        ge=1,
        le=2048,
    )

    timeout_seconds: int = Field(
        default=180,
        ge=1,
        le=600,
    )


class ExecutionResult(BaseModel):
    """Structured AI execution result."""

    model_config = ConfigDict(extra="forbid")

    request_id: str
    provider: str
    model: str

    prompt_name: str
    prompt_version: int

    result: dict[str, Any]

    input_tokens: int
    output_tokens: int
    total_tokens: int

    latency_ms: float
    finish_reason: str | None


class AIExecutionEngine:
    """Coordinate prompt rendering and AI inference."""

    def __init__(
        self,
        provider: BaseLLMProvider | None = None,
    ) -> None:
        self._owns_provider = provider is None

        self.provider = provider if provider is not None else OllamaProvider()

    @staticmethod
    def validate_output(content: str) -> dict[str, Any]:
        """Validate structured AI output."""

        def reject_constant(value: str) -> None:
            raise ValueError(f"Invalid JSON constant: {value}")

        try:
            result = json.loads(
                content,
                parse_constant=reject_constant,
            )

        except (ValueError, RecursionError) as exc:
            raise LLMResponseError("AI returned invalid JSON.") from exc

        if not isinstance(result, dict):
            raise LLMResponseError("AI output must be a JSON object.")

        if not result:
            raise LLMResponseError("AI returned an empty JSON object.")

        try:
            json.dumps(result, allow_nan=False)
        except (ValueError, RecursionError) as exc:
            raise LLMResponseError("AI output contains invalid values.") from exc

        return result

    async def execute(
        self,
        execution: ExecutionInput,
    ) -> ExecutionResult:
        """Execute a registered enterprise prompt."""

        template = prompt_registry.get(
            execution.prompt_name,
            execution.prompt_version,
        )

        messages = template.render(
            execution.variables,
        )

        request = LLMRequest(
            model=execution.model,
            messages=messages,
            temperature=execution.temperature,
            max_tokens=execution.max_tokens,
            timeout_seconds=execution.timeout_seconds,
            json_mode=True,
        )

        financial = execution.prompt_name == "financial_analysis"

        max_attempts = 2 if financial else 1

        total_input_tokens = 0
        total_output_tokens = 0
        total_latency = 0.0

        if financial:
            authoritative_metrics = FinancialGuardrail.calculate(execution.variables)

            profit = authoritative_metrics["profit"]
            margin = authoritative_metrics["profit_margin_percentage"]

            performance = (
                "profitable"
                if profit > 0
                else "loss-making"
                if profit < 0
                else "break-even"
            )

            margin_context = (
                "Revenue is zero and margin is undefined."
                if margin is None
                else f"Calculated profit margin is {margin}%."
            )

            financial_prompt = (
                f"The business is {performance}. "
                f"{margin_context} "
                "Provide exactly three practical recommendations "
                "for improving profitability, managing expenses "
                "and supporting sustainable growth. "
                "Use qualitative language without numerical figures. "
                "Return only a JSON object with a recommendations array."
            )

            request = FinancialLLMRequest(
                model=execution.model,
                temperature=0.0,
                max_tokens=execution.max_tokens,
                timeout_seconds=execution.timeout_seconds,
                json_mode=True,
                messages=[
                    LLMMessage(
                        role=MessageRole.SYSTEM,
                        content=(
                            "You are an enterprise business analyst. "
                            "Generate qualitative recommendations only."
                        ),
                    ),
                    LLMMessage(
                        role=MessageRole.USER,
                        content=financial_prompt,
                    ),
                ],
            )

        for attempt in range(1, max_attempts + 1):
            response = await self.provider.generate(request)

            total_latency += response.latency_ms

            if response.usage is not None:
                total_input_tokens += response.usage.input_tokens
                total_output_tokens += response.usage.output_tokens

            try:
                if response.finish_reason == "length":
                    raise LLMResponseError("AI output was truncated.")

                result = self.validate_output(response.content)

                if financial:
                    if set(result) == {"recommendations"}:
                        try:
                            validated = FinancialRecommendations.model_validate(result)
                        except ValueError as exc:
                            raise FinancialValidationError(
                                "Invalid structured recommendations."
                            ) from exc

                        result = {
                            **authoritative_metrics,
                            "recommendations": validated.recommendations,
                        }

                    result = FinancialGuardrail.validate(
                        execution.variables,
                        result,
                    )

                    result["validation"]["attempts"] = attempt
                    result["validation"]["regenerated"] = attempt > 1

                break

            except (FinancialValidationError, LLMResponseError) as exc:
                if attempt >= max_attempts:
                    raise LLMResponseError("AI output failed validation.") from exc

                correction = (
                    "Return valid JSON containing only a recommendations "
                    "array of three non-empty qualitative business "
                    "recommendations. Do not include financial figures "
                    "or additional fields."
                )

                request = request.model_copy(
                    update={
                        "temperature": 0.0,
                        "messages": [
                            *request.messages,
                            LLMMessage(
                                role=MessageRole.USER,
                                content=correction,
                            ),
                        ],
                    }
                )

        return ExecutionResult(
            request_id=str(response.request_id),
            provider=response.provider.value,
            model=response.model,
            prompt_name=template.name,
            prompt_version=template.version,
            result=result,
            input_tokens=total_input_tokens,
            output_tokens=total_output_tokens,
            total_tokens=total_input_tokens + total_output_tokens,
            latency_ms=round(total_latency, 2),
            finish_reason=response.finish_reason,
        )

    async def close(self) -> None:
        """Release owned provider resources."""

        if self._owns_provider:
            await self.provider.close()

    async def __aenter__(self) -> AIExecutionEngine:
        """Enter execution context."""

        return self

    async def __aexit__(
        self,
        exc_type,
        exc_value,
        traceback,
    ) -> None:
        """Release resources after execution."""

        await self.close()
