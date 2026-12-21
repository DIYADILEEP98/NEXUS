"""NEXUS - Structured invoice extraction engine."""

import re
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from pydantic import BaseModel, ConfigDict, Field


class InvoiceInput(BaseModel):
    """Invoice extraction input."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=200000)
    ocr_confidence: float | None = Field(default=None, ge=0, le=100)
    ocr_requires_review: bool = False


class InvoiceOutput(BaseModel):
    """Structured invoice information."""

    invoice_number: str | None
    invoice_date: str | None
    company: str | None
    location: str | None
    currency: str | None
    subtotal: Decimal | None
    vat: Decimal | None
    total_amount: Decimal | None
    calculated_total: Decimal | None
    effective_vat_percentage: Decimal | None
    payment_status: str | None
    arithmetic_valid: bool
    extraction_completeness: float
    requires_review: bool
    missing_fields: list[str]
    warnings: list[str]


class InvoiceExtractor:
    """Extract and validate invoice fields."""

    MONEY = Decimal("0.01")

    PATTERNS = {
        "invoice_number": r"invoice\s*(?:number|no\.?|#)",
        "invoice_date": r"(?:invoice\s+)?date",
        "company": r"(?:company|supplier|vendor)(?:\s+name)?",
        "location": r"(?:location|address)",
        "currency": r"currency",
        "subtotal": r"sub[\s-]*total",
        "vat": r"(?:vat|vat\s+amount|tax\s+amount)",
        "total_amount": r"(?:total\s+amount|grand\s+total|total)",
        "payment_status": r"payment\s+status",
    }

    @staticmethod
    def _find_values(text: str, pattern: str) -> list[str]:
        """Find matching labelled invoice values."""

        expression = (
            rf"^[ \t]*(?:{pattern})[ \t]*"
            rf"(?:[:=][ \t]*|[ \t]+)"
            rf"([^\r\n]+)$"
        )

        return [
            value.strip()
            for value in re.findall(
                expression,
                text,
                flags=re.IGNORECASE | re.MULTILINE,
            )
            if value.strip()
        ]

    @staticmethod
    def _parse_amount(
        value: str | None,
        currency: str | None,
    ) -> Decimal | None:
        """Convert monetary values into exact decimals."""

        if not value:
            return None

        value = value.strip().upper()

        if currency:
            value = re.sub(
                rf"^{re.escape(currency)}\s*",
                "",
                value,
            )

            value = re.sub(
                rf"\s*{re.escape(currency)}$",
                "",
                value,
            )

        if not re.fullmatch(
            r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?",
            value,
        ):
            return None

        try:
            amount = Decimal(value.replace(",", ""))

            if not amount.is_finite() or amount > Decimal("999999999999.99"):
                return None

            return amount.quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP,
            )

        except InvalidOperation:
            return None

    @staticmethod
    def _parse_date(value: str | None) -> str | None:
        """Normalize invoice dates into ISO format."""

        if not value:
            return None

        formats = (
            "%d %B %Y",
            "%d %b %Y",
            "%Y-%m-%d",
            "%d/%m/%Y",
            "%d-%m-%Y",
        )

        for date_format in formats:
            try:
                return (
                    datetime.strptime(
                        value.strip(),
                        date_format,
                    )
                    .date()
                    .isoformat()
                )

            except ValueError:
                continue

        return None

    @classmethod
    def extract(cls, data: InvoiceInput) -> InvoiceOutput:
        """Extract invoice information and validate arithmetic."""

        text = data.text.replace("\r\n", "\n").replace("\r", "\n")

        fields: dict[str, str | None] = {}
        warnings: list[str] = []

        for field, pattern in cls.PATTERNS.items():
            values = cls._find_values(text, pattern)

            if len(values) > 1:
                warnings.append(f"Multiple values detected for {field}.")
                fields[field] = None
            else:
                fields[field] = values[0] if values else None

        currency = fields["currency"]

        if currency:
            currency = currency.upper()

            if not re.fullmatch(r"[A-Z]{3}", currency):
                warnings.append("Invalid currency format.")
                currency = None

        invoice_date = cls._parse_date(fields["invoice_date"])

        if fields["invoice_date"] and not invoice_date:
            warnings.append("Invalid invoice date.")

        subtotal = cls._parse_amount(fields["subtotal"], currency)
        vat = cls._parse_amount(fields["vat"], currency)
        total = cls._parse_amount(fields["total_amount"], currency)

        calculated_total = None
        vat_percentage = None
        arithmetic_valid = False

        if subtotal is not None and vat is not None:
            calculated_total = (subtotal + vat).quantize(cls.MONEY)

            if subtotal > 0:
                vat_percentage = (vat / subtotal * Decimal("100")).quantize(
                    cls.MONEY,
                    rounding=ROUND_HALF_UP,
                )

            if total is not None:
                arithmetic_valid = calculated_total == total

                if not arithmetic_valid:
                    warnings.append("Invoice total does not match subtotal plus VAT.")

        validated_fields = {
            "invoice_number": fields["invoice_number"],
            "invoice_date": invoice_date,
            "company": fields["company"],
            "location": fields["location"],
            "currency": currency,
            "subtotal": subtotal,
            "vat": vat,
            "total_amount": total,
            "payment_status": fields["payment_status"],
        }

        missing_fields = [
            key for key, value in validated_fields.items() if value is None
        ]

        completeness = round(
            ((len(validated_fields) - len(missing_fields)) / len(validated_fields))
            * 100,
            2,
        )

        if missing_fields:
            warnings.append("Missing or invalid invoice fields.")

        if data.ocr_confidence is not None and data.ocr_confidence < 80:
            warnings.append("Low OCR confidence.")

        if data.ocr_requires_review:
            warnings.append("OCR detected uncertain words.")

        if not text.strip():
            warnings.append("Empty invoice text.")

        return InvoiceOutput(
            invoice_number=fields["invoice_number"],
            invoice_date=invoice_date,
            company=fields["company"],
            location=fields["location"],
            currency=currency,
            subtotal=subtotal,
            vat=vat,
            total_amount=total,
            calculated_total=calculated_total,
            effective_vat_percentage=vat_percentage,
            payment_status=fields["payment_status"],
            arithmetic_valid=arithmetic_valid,
            extraction_completeness=completeness,
            requires_review=bool(warnings) or not arithmetic_valid,
            missing_fields=missing_fields,
            warnings=warnings,
        )
