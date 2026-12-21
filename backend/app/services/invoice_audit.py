"""NEXUS - Invoice anomaly and duplicate detection."""

import hashlib
import json
import re
from decimal import Decimal
from statistics import median
from typing import Literal

from pydantic import BaseModel, Field

from app.services.invoice_extractor import InvoiceOutput


class InvoiceAuditResult(BaseModel):
    """Structured invoice audit result."""

    fingerprint: str
    duplicate_detected: bool
    amount_anomaly: bool
    arithmetic_valid: bool
    risk_score: int = Field(ge=0, le=100)
    risk_level: Literal["low", "medium", "high", "critical"]
    requires_review: bool
    findings: list[str]


class InvoiceAuditEngine:
    """Rule-based invoice auditing."""

    MINIMUM_HISTORY = 5
    ANOMALY_MULTIPLIER = Decimal("3")

    @staticmethod
    def normalize(value: str | None) -> str:
        """Normalize text for comparison."""

        return re.sub(r"\s+", " ", value or "").strip().casefold()

    @classmethod
    def fingerprint(cls, invoice: InvoiceOutput) -> str:
        """Generate a deterministic invoice identity fingerprint."""

        identity = {
            "company": cls.normalize(invoice.company),
            "invoice_number": cls.normalize(invoice.invoice_number),
        }

        serialized = json.dumps(
            identity,
            sort_keys=True,
            ensure_ascii=False,
        )

        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()

    @classmethod
    def audit(
        cls,
        invoice: InvoiceOutput,
        history: list[InvoiceOutput] | None = None,
    ) -> InvoiceAuditResult:
        """Evaluate invoice risk against supplied historical invoices."""

        history = history or []

        findings = []
        score = 0
        duplicate = False
        anomaly = False

        fingerprint = cls.fingerprint(invoice)

        company = cls.normalize(invoice.company)
        invoice_number = cls.normalize(invoice.invoice_number)

        if company and invoice_number:
            duplicate = any(
                cls.fingerprint(previous) == fingerprint for previous in history
            )

            if duplicate:
                findings.append("Duplicate supplier invoice number.")
                score += 70
        else:
            findings.append("Invoice identity is incomplete.")
            score += 30

        if not invoice.arithmetic_valid:
            findings.append("Invoice arithmetic failed validation.")
            score += 40

        if invoice.missing_fields:
            findings.append("Missing or invalid invoice fields.")
            score += 20

        if invoice.requires_review:
            findings.append("Extraction requires human review.")
            score += 15

        if invoice.total_amount is not None and invoice.total_amount <= 0:
            findings.append("Non-positive invoice total.")
            score += 30

        historical_amounts = [
            previous.total_amount
            for previous in history
            if company
            and invoice.currency
            and cls.normalize(previous.company) == company
            and previous.currency == invoice.currency
            and previous.total_amount is not None
            and previous.total_amount > 0
            and previous.arithmetic_valid
            and not previous.requires_review
            and cls.fingerprint(previous) != fingerprint
        ]

        if (
            len(historical_amounts) >= cls.MINIMUM_HISTORY
            and invoice.total_amount is not None
        ):
            baseline = median(historical_amounts)

            if invoice.total_amount > baseline * cls.ANOMALY_MULTIPLIER:
                anomaly = True
                findings.append("Amount exceeds three times supplier median.")
                score += 40

        score = min(score, 100)

        if score >= 80:
            risk_level = "critical"
        elif score >= 60:
            risk_level = "high"
        elif score >= 30:
            risk_level = "medium"
        else:
            risk_level = "low"

        return InvoiceAuditResult(
            fingerprint=fingerprint,
            duplicate_detected=duplicate,
            amount_anomaly=anomaly,
            arithmetic_valid=invoice.arithmetic_valid,
            risk_score=score,
            risk_level=risk_level,
            requires_review=bool(findings),
            findings=findings,
        )
