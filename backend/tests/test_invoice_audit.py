"""NEXUS - Invoice audit automated tests."""

from decimal import Decimal

import pytest

from app.services.invoice_audit import InvoiceAuditEngine
from app.services.invoice_extractor import InvoiceExtractor, InvoiceInput


def make_invoice(
    number="INV-001",
    company="Alpha Technologies LLC",
    subtotal="10000",
    vat="500",
    total="10500",
    currency="AED",
    confidence=98.0,
):
    text = f"""
    Invoice Number: {number}
    Date: 19 December 2026
    Company: {company}
    Location: Dubai, UAE
    Currency: {currency}
    Subtotal: {subtotal}
    VAT: {vat}
    Total Amount: {total}
    Payment Status: Pending
    """

    return InvoiceExtractor.extract(
        InvoiceInput(
            text=text,
            ocr_confidence=confidence,
        )
    )


@pytest.fixture
def history():
    return [make_invoice(number=f"OLD-{index}") for index in range(10)]


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        ("invoice_number", "INV-001"),
        ("invoice_date", "2026-12-19"),
        ("company", "Alpha Technologies LLC"),
        ("location", "Dubai, UAE"),
        ("currency", "AED"),
        ("subtotal", Decimal("10000.00")),
        ("vat", Decimal("500.00")),
        ("total_amount", Decimal("10500.00")),
        ("calculated_total", Decimal("10500.00")),
        ("effective_vat_percentage", Decimal("5.00")),
        ("payment_status", "Pending"),
        ("arithmetic_valid", True),
        ("extraction_completeness", 100),
        ("requires_review", False),
    ],
)
def test_invoice_fields(field, expected):
    assert getattr(make_invoice(), field) == expected


def test_valid_invoice():
    result = InvoiceAuditEngine.audit(make_invoice())

    assert result.risk_score == 0
    assert result.risk_level == "low"
    assert result.requires_review is False


def test_fingerprint_length():
    fingerprint = InvoiceAuditEngine.fingerprint(make_invoice())

    assert len(fingerprint) == 64


def test_fingerprint_consistency():
    first = InvoiceAuditEngine.fingerprint(make_invoice())
    second = InvoiceAuditEngine.fingerprint(make_invoice())

    assert first == second


def test_duplicate_invoice():
    invoice = make_invoice()

    result = InvoiceAuditEngine.audit(invoice, [invoice])

    assert result.duplicate_detected is True
    assert result.requires_review is True
    assert result.risk_level == "high"


def test_duplicate_changed_amount():
    original = make_invoice()

    changed = make_invoice(
        subtotal="20000",
        vat="1000",
        total="21000",
    )

    result = InvoiceAuditEngine.audit(changed, [original])

    assert result.duplicate_detected is True


def test_duplicate_case_insensitive():
    original = make_invoice()
    changed = make_invoice(company="ALPHA TECHNOLOGIES LLC")

    result = InvoiceAuditEngine.audit(changed, [original])

    assert result.duplicate_detected is True


def test_different_supplier():
    invoice = make_invoice(company="Beta Industries")

    result = InvoiceAuditEngine.audit(invoice, [make_invoice()])

    assert result.duplicate_detected is False


def test_different_number():
    invoice = make_invoice(number="INV-999")

    result = InvoiceAuditEngine.audit(invoice, [make_invoice()])

    assert result.duplicate_detected is False


def test_invalid_arithmetic():
    result = InvoiceAuditEngine.audit(make_invoice(total="20000"))

    assert result.arithmetic_valid is False
    assert result.requires_review is True
    assert result.risk_score >= 40


def test_low_confidence():
    result = InvoiceAuditEngine.audit(make_invoice(confidence=55))

    assert result.requires_review is True


def test_amount_anomaly(history):
    invoice = make_invoice(
        subtotal="100000",
        vat="5000",
        total="105000",
    )

    result = InvoiceAuditEngine.audit(invoice, history)

    assert result.amount_anomaly is True
    assert result.requires_review is True


def test_normal_amount(history):
    result = InvoiceAuditEngine.audit(make_invoice(), history)

    assert result.amount_anomaly is False


def test_insufficient_history(history):
    invoice = make_invoice(
        subtotal="100000",
        vat="5000",
        total="105000",
    )

    result = InvoiceAuditEngine.audit(invoice, history[:3])

    assert result.amount_anomaly is False


def test_currency_isolation(history):
    invoice = make_invoice(
        currency="USD",
        subtotal="100000",
        vat="5000",
        total="105000",
    )

    result = InvoiceAuditEngine.audit(invoice, history)

    assert result.amount_anomaly is False


def test_supplier_isolation(history):
    invoice = make_invoice(
        company="Beta Industries",
        subtotal="100000",
        vat="5000",
        total="105000",
    )

    result = InvoiceAuditEngine.audit(invoice, history)

    assert result.amount_anomaly is False


def test_critical_risk():
    invoice = make_invoice(total="90000")

    result = InvoiceAuditEngine.audit(invoice, [make_invoice()])

    assert result.risk_level == "critical"
    assert result.risk_score == 100


def test_zero_invoice():
    invoice = make_invoice(subtotal="0", vat="0", total="0")

    result = InvoiceAuditEngine.audit(invoice)

    assert result.requires_review is True


def test_missing_identity():
    invoice = InvoiceExtractor.extract(InvoiceInput(text="Subtotal: 100"))

    result = InvoiceAuditEngine.audit(invoice)

    assert result.requires_review is True
    assert result.duplicate_detected is False


@pytest.mark.parametrize(
    "amount",
    ["invalid", "12.345", "-50", "NaN", "Infinity"],
)
def test_invalid_amounts(amount):
    invoice = make_invoice(total=amount)

    assert invoice.total_amount is None
    assert invoice.requires_review is True


def test_formatted_currency():
    invoice = make_invoice(total="AED 10,500.00")

    assert invoice.total_amount == Decimal("10500.00")


def test_duplicate_fields():
    invoice = InvoiceExtractor.extract(
        InvoiceInput(text="Subtotal: 100\nSubtotal: 200\nVAT: 5\nTotal: 105")
    )

    assert invoice.subtotal is None
    assert invoice.requires_review is True


def test_risk_score_bounds(history):
    invoice = make_invoice(total="999999", confidence=20)

    result = InvoiceAuditEngine.audit(invoice, history)

    assert 0 <= result.risk_score <= 100
