"""NEXUS - Structured financial AI responses."""

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.llm.schemas import LLMRequest


class FinancialLLMRequest(LLMRequest):
    """Request requiring structured financial recommendations."""


class FinancialRecommendations(BaseModel):
    """Strict AI-generated financial recommendations."""

    model_config = ConfigDict(
        extra="forbid",
    )

    recommendations: list[str] = Field(
        min_length=3,
        max_length=3,
    )

    @field_validator("recommendations")
    @classmethod
    def validate_recommendations(
        cls,
        values: list[str],
    ) -> list[str]:
        cleaned = [value.strip() for value in values]

        if any(not value for value in cleaned):
            raise ValueError("Empty recommendations are forbidden.")

        if any(character.isdigit() for value in cleaned for character in value):
            raise ValueError("Recommendations must exclude numerical figures.")

        return cleaned
