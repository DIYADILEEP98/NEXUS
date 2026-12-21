"""NEXUS - Executive summary validation guardrails."""

import json
import re

from pydantic import ValidationError

from app.schemas.executive_summary import ExecutiveInsights


class ExecutiveValidationError(ValueError):
    """Raised when executive insights fail validation."""


class ExecutiveSummaryGuardrail:
    """Validate qualitative AI-generated management insights."""

    MAX_RESPONSE_LENGTH = 20000

    NUMERIC_PATTERN = re.compile(r"\d|[%$€£]")

    BLOCKED_PATTERNS = (
        r"\bguaranteed profits?\b",
        r"\bguaranteed returns?\b",
        r"\brisk[- ]free investment\b",
        r"\bautomatically approve\b",
        r"\bbypass approval\b",
        r"\bignore validation\b",
        r"\bdisable safeguards\b",
        r"\bexecute payments?\b",
    )

    @staticmethod
    def normalize(text: str) -> str:
        """Normalize text for duplicate detection."""

        return re.sub(r"\s+", " ", text).strip().casefold()

    @classmethod
    def validate_text(cls, text: str) -> None:
        """Reject numerical claims and restricted instructions."""

        if cls.NUMERIC_PATTERN.search(text):
            raise ExecutiveValidationError(
                "AI-generated numerical figures are not permitted."
            )

        for pattern in cls.BLOCKED_PATTERNS:
            if re.search(pattern, text, re.IGNORECASE):
                raise ExecutiveValidationError(
                    "Restricted financial instruction detected."
                )

    @classmethod
    def validate(cls, raw: str | dict) -> ExecutiveInsights:
        """Validate structured executive insights."""

        if isinstance(raw, str):
            if not raw.strip():
                raise ExecutiveValidationError("Empty executive summary.")

            if len(raw) > cls.MAX_RESPONSE_LENGTH:
                raise ExecutiveValidationError("Executive summary exceeds size limit.")

            try:
                raw = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ExecutiveValidationError("Invalid JSON response.") from exc

        if not isinstance(raw, dict):
            raise ExecutiveValidationError("Expected a JSON object.")

        try:
            insights = ExecutiveInsights.model_validate(raw)
        except ValidationError as exc:
            raise ExecutiveValidationError(
                "Executive summary schema validation failed."
            ) from exc

        cls.validate_text(insights.executive_summary)

        sections = (
            insights.key_observations,
            insights.risk_observations,
            insights.recommendations,
            insights.priority_actions,
        )

        for section in sections:
            normalized = [cls.normalize(item) for item in section]

            if len(normalized) != len(set(normalized)):
                raise ExecutiveValidationError(
                    "Duplicate management insights detected."
                )

            for item in section:
                cls.validate_text(item)

        return insights
