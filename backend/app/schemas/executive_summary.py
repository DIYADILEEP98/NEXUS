"""NEXUS - AI executive summary schemas."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.services.financial_intelligence import FinancialMetrics

InsightText = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=10,
        max_length=1000,
    ),
]


class ExecutiveInsights(BaseModel):
    """Structured management insights."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    executive_summary: str = Field(
        min_length=30,
        max_length=2000,
    )

    key_observations: list[InsightText] = Field(
        min_length=1,
        max_length=5,
    )

    risk_observations: list[InsightText] = Field(
        min_length=1,
        max_length=5,
    )

    recommendations: list[InsightText] = Field(
        min_length=1,
        max_length=5,
    )

    priority_actions: list[InsightText] = Field(
        min_length=1,
        max_length=5,
    )


class ExecutiveReport(BaseModel):
    """Complete management intelligence report."""

    generated_at: datetime
    metrics: FinancialMetrics
    insights: ExecutiveInsights
    provider: str
    model: str
    latency_ms: float = Field(ge=0)
    numeric_source: str = "postgresql_decimal"
    human_review_required: bool = True
