"""NEXUS - AI tool orchestration."""

import re
from decimal import Decimal

from app.tools.exceptions import ToolValidationError
from app.tools.executor import ToolExecutionEngine
from app.tools.registry import ToolRegistry
from app.tools.schemas import ToolCall, ToolResult
from app.tools.selector import AIToolSelector, ToolSelection


class ToolOrchestrator:
    """Coordinate AI selection and controlled tool execution."""

    def __init__(
        self,
        registry: ToolRegistry,
        *,
        allowed_tools: frozenset[str],
    ) -> None:
        self.registry = registry
        self.allowed_tools = frozenset(allowed_tools)

        self.engine = ToolExecutionEngine(
            registry=registry,
            allowed_tools=self.allowed_tools,
        )

    @staticmethod
    def verify_financial_arguments(
        instruction: str,
        selection: ToolSelection,
    ) -> dict[str, str]:
        """Verify extracted amounts against labelled source values."""

        if (
            selection.revenue is None
            or selection.expenses is None
            or selection.currency is None
        ):
            raise ToolValidationError("Missing required financial arguments.")

        currency = selection.currency.strip().upper()

        if not re.fullmatch(r"[A-Z]{3}", currency):
            raise ToolValidationError("Invalid currency code.")

        if not re.search(
            rf"\b{re.escape(currency)}\b",
            instruction,
            re.IGNORECASE,
        ):
            raise ToolValidationError("Currency does not match the instruction.")

        verified = {"currency": currency}

        for field, value in (
            ("revenue", selection.revenue),
            ("expenses", selection.expenses),
        ):
            pattern = (
                rf"\b{field}\b\s*"
                rf"(?:(?:is|are|of)\s+|[:=]\s*)?"
                rf"(?:{re.escape(currency)}\s+)?"
                r"([0-9]+(?:\.[0-9]{1,2})?)"
                r"(?![0-9.,]\d|\d)"
            )

            matches = re.findall(
                pattern,
                instruction,
                re.IGNORECASE,
            )

            if len(matches) != 1:
                raise ToolValidationError(
                    f"Missing or ambiguous labelled amount: {field}"
                )

            if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", value):
                raise ToolValidationError(f"Invalid extracted amount: {field}")

            source_amount = Decimal(matches[0])
            extracted_amount = Decimal(value)

            if source_amount != extracted_amount:
                raise ToolValidationError(f"AI extracted an incorrect {field} amount.")

            verified[field] = matches[0]

        return verified

    @staticmethod
    def extract_explicit_financial_arguments(
        instruction: str,
    ) -> dict[str, str] | None:
        """Extract explicitly labelled financial amounts."""

        pattern = (
            r"\b(revenue|expenses)\b\s*"
            r"(?:(?:is|are|of)\s+|[:=]\s*)?"
            r"([A-Z]{3})\s+"
            r"([0-9]+(?:\.[0-9]{1,2})?)"
            r"(?![\w]|[.,]\d)"
        )

        matches = re.findall(
            pattern,
            instruction,
            re.IGNORECASE,
        )

        if not matches:
            return None

        labels = re.findall(
            r"\b(?:revenue|expenses)\b",
            instruction,
            re.IGNORECASE,
        )

        if len(matches) != 2 or len(labels) != 2:
            raise ToolValidationError("Missing or ambiguous financial amounts.")

        amounts = {}
        currencies = set()

        for field, currency, amount in matches:
            field = field.lower()

            if field in amounts:
                raise ToolValidationError("Duplicate financial amount.")

            amounts[field] = amount
            currencies.add(currency.upper())

        if set(amounts) != {"revenue", "expenses"}:
            raise ToolValidationError("Revenue and expenses are required.")

        if len(currencies) != 1:
            raise ToolValidationError("Mixed currencies are not supported.")

        return {
            "revenue": amounts["revenue"],
            "expenses": amounts["expenses"],
            "currency": currencies.pop(),
        }

    async def execute(
        self,
        instruction: str,
    ) -> tuple[ToolSelection, ToolResult | None]:
        """Select, verify and execute a permitted tool."""

        async with AIToolSelector(
            registry=self.registry,
            allowed_tools=self.allowed_tools,
        ) as selector:
            selection = await selector.select(instruction)

        if selection.tool_name == "none":
            return selection, None

        if selection.tool_name != "financial_calculator":
            raise ToolValidationError("Unsupported tool selection.")

        arguments = self.extract_explicit_financial_arguments(instruction)

        if arguments is None:
            arguments = self.verify_financial_arguments(
                instruction,
                selection,
            )

        selection = selection.model_copy(update=arguments)

        call = ToolCall(
            tool_name=selection.tool_name,
            arguments=arguments,
        )

        result = await self.engine.execute(call)

        return selection, result
