"""NEXUS - Financial calculator tool."""

from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.guardrails.financial import FinancialGuardrail
from app.tools.base import BaseTool
from app.tools.schemas import (
    ToolCategory,
    ToolDefinition,
    ToolRiskLevel,
)


class FinancialCalculatorInput(BaseModel):
    """Validated financial calculator arguments."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
    )

    revenue: Decimal = Field(
        ge=0,
        max_digits=14,
        decimal_places=2,
        description="Total business revenue.",
    )

    expenses: Decimal = Field(
        ge=0,
        max_digits=14,
        decimal_places=2,
        description="Total business expenses.",
    )

    currency: str = Field(
        default="AED",
        pattern=r"^[A-Z]{3}$",
        description="Three-letter currency code.",
    )


class FinancialCalculatorOutput(BaseModel):
    """Validated financial calculator results."""

    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )

    revenue: Decimal
    expenses: Decimal
    profit: Decimal
    profit_margin_percentage: Decimal | None
    currency: str
    financial_status: str
    calculation_engine: str


class FinancialCalculatorTool(BaseTool):
    """Calculate financial metrics deterministically."""

    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="financial_calculator",
            description=(
                "Calculate business profit, expenses and profit "
                "margin using precise decimal arithmetic."
            ),
            category=ToolCategory.FINANCE,
            version="1.0.0",
            risk_level=ToolRiskLevel.LOW,
            requires_approval=False,
            read_only=True,
            timeout_seconds=5,
            enabled=True,
        )

    @property
    def input_schema(self) -> type[BaseModel]:
        return FinancialCalculatorInput

    @property
    def output_schema(self) -> type[BaseModel]:
        return FinancialCalculatorOutput

    async def execute(
        self,
        arguments: BaseModel,
    ) -> dict[str, Any]:
        """Calculate financial performance."""

        data = FinancialCalculatorInput.model_validate(arguments.model_dump())

        metrics = FinancialGuardrail.calculate(
            {
                "revenue": format(data.revenue, "f"),
                "expenses": format(data.expenses, "f"),
            }
        )

        profit = metrics["profit"]

        if profit is None:
            raise ValueError("Profit calculation failed.")

        if profit > 0:
            financial_status = "profitable"
        elif profit < 0:
            financial_status = "loss"
        else:
            financial_status = "break_even"

        return {
            **metrics,
            "currency": data.currency,
            "financial_status": financial_status,
            "calculation_engine": "python_decimal",
        }
