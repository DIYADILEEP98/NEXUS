"""NEXUS - Invoice service integration tests."""

from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.repositories.invoice import DuplicateInvoiceError
from app.services.invoice import (
    InvoiceApprovalError,
    InvoiceNotFoundError,
    InvoiceService,
    InvoiceTransitionError,
)
from app.services.invoice_extractor import InvoiceInput


@pytest.fixture
def service(db_session: Session):
    return InvoiceService(db_session)


@pytest.fixture
def supplier():
    return f"NEXUS-Test-{uuid4().hex[:12]}"


def make_invoice(
    company,
    number=None,
    subtotal="10000",
    vat="500",
    total="10500",
    currency="AED",
    confidence=98,
    review=False,
):
    number = number or f"INV-{uuid4().hex[:12]}"

    return InvoiceInput(
        text=f"""
        Invoice Number: {number}
        Date: 19 December 2026
        Company: {company}
        Location: Dubai, UAE
        Currency: {currency}
        Subtotal: {subtotal}
        VAT: {vat}
        Total Amount: {total}
        Payment Status: Pending
        """,
        ocr_confidence=confidence,
        ocr_requires_review=review,
    )


def create_history(service, supplier, count=5):
    for _ in range(count):
        invoice = service.process_invoice(make_invoice(supplier))
        service.approve_invoice(invoice.id)


def test_process_invoice(service, supplier):
    invoice = service.process_invoice(make_invoice(supplier))

    assert invoice.id is not None
    assert invoice.company == supplier
    assert invoice.status == "pending_review"
    assert invoice.requires_review is True


def test_invoice_amount(service, supplier):
    invoice = service.process_invoice(make_invoice(supplier))

    assert invoice.subtotal == Decimal("10000.00")
    assert invoice.vat == Decimal("500.00")
    assert invoice.total_amount == Decimal("10500.00")


def test_invoice_risk(service, supplier):
    invoice = service.process_invoice(make_invoice(supplier))

    assert invoice.risk_score == 0
    assert invoice.risk_level == "low"
    assert invoice.arithmetic_valid is True


def test_retrieve_invoice(service, supplier):
    invoice = service.process_invoice(make_invoice(supplier))
    invoice_id = invoice.id

    service.db.expunge_all()

    result = service.get_invoice(invoice_id)

    assert result.id == invoice_id
    assert result.company == supplier


def test_missing_invoice(service):
    with pytest.raises(InvoiceNotFoundError):
        service.get_invoice(uuid4())


def test_approve_missing_invoice(service):
    with pytest.raises(InvoiceNotFoundError):
        service.approve_invoice(uuid4())


def test_reject_missing_invoice(service):
    with pytest.raises(InvoiceNotFoundError):
        service.reject_invoice(uuid4())


def test_successful_approval(service, supplier):
    invoice = service.process_invoice(make_invoice(supplier))

    result = service.approve_invoice(invoice.id)

    assert result.status == "approved"
    assert result.requires_review is False


def test_successful_rejection(service, supplier):
    invoice = service.process_invoice(make_invoice(supplier))

    result = service.reject_invoice(invoice.id)

    assert result.status == "rejected"
    assert result.requires_review is False


def test_duplicate_approval(service, supplier):
    invoice = service.process_invoice(make_invoice(supplier))

    service.approve_invoice(invoice.id)

    with pytest.raises(InvoiceTransitionError):
        service.approve_invoice(invoice.id)


def test_duplicate_rejection(service, supplier):
    invoice = service.process_invoice(make_invoice(supplier))

    service.reject_invoice(invoice.id)

    with pytest.raises(InvoiceTransitionError):
        service.reject_invoice(invoice.id)


def test_approved_invoice_rejection(service, supplier):
    invoice = service.process_invoice(make_invoice(supplier))

    service.approve_invoice(invoice.id)

    with pytest.raises(InvoiceTransitionError):
        service.reject_invoice(invoice.id)


def test_rejected_invoice_approval(service, supplier):
    invoice = service.process_invoice(make_invoice(supplier))

    service.reject_invoice(invoice.id)

    with pytest.raises(InvoiceTransitionError):
        service.approve_invoice(invoice.id)


def test_duplicate_invoice(service, supplier):
    data = make_invoice(supplier, number="INV-100")

    service.process_invoice(data)

    with pytest.raises(DuplicateInvoiceError):
        service.process_invoice(data)


def test_duplicate_changed_amount(service, supplier):
    service.process_invoice(make_invoice(supplier, number="INV-101"))

    with pytest.raises(DuplicateInvoiceError):
        service.process_invoice(
            make_invoice(
                supplier,
                number="INV-101",
                subtotal="20000",
                vat="1000",
                total="21000",
            )
        )


def test_missing_identity(service):
    data = InvoiceInput(text="Subtotal: 1000")

    with pytest.raises(ValueError, match="identity"):
        service.process_invoice(data)


def test_missing_currency(service, supplier):
    data = InvoiceInput(
        text=f"""
        Invoice Number: INV-001
        Company: {supplier}
        Subtotal: 1000
        VAT: 50
        Total Amount: 1050
        """
    )

    with pytest.raises(ValueError, match="currency"):
        service.process_invoice(data)


@pytest.mark.parametrize(
    "total",
    ["100", "10501", "99999", "500000"],
)
def test_incorrect_total_blocked(service, supplier, total):
    invoice = service.process_invoice(make_invoice(supplier, total=total))

    assert invoice.arithmetic_valid is False

    with pytest.raises(InvoiceApprovalError):
        service.approve_invoice(invoice.id)


def test_zero_amount_blocked(service, supplier):
    invoice = service.process_invoice(
        make_invoice(
            supplier,
            subtotal="0",
            vat="0",
            total="0",
        )
    )

    with pytest.raises(InvoiceApprovalError):
        service.approve_invoice(invoice.id)


@pytest.mark.parametrize("confidence", [0, 25, 50, 79.9])
def test_low_ocr_confidence(service, supplier, confidence):
    invoice = service.process_invoice(make_invoice(supplier, confidence=confidence))

    assert invoice.audit_findings

    with pytest.raises(InvoiceApprovalError):
        service.approve_invoice(invoice.id)


def test_ocr_review_blocked(service, supplier):
    invoice = service.process_invoice(make_invoice(supplier, review=True))

    with pytest.raises(InvoiceApprovalError):
        service.approve_invoice(invoice.id)


@pytest.mark.parametrize("risk", ["high", "critical"])
def test_high_risk_blocked(service, supplier, risk):
    invoice = service.process_invoice(make_invoice(supplier))

    invoice.risk_level = risk
    invoice.risk_score = 90

    service.db.flush()

    with pytest.raises(InvoiceApprovalError):
        service.approve_invoice(invoice.id)


def test_amount_anomaly_detection(service, supplier):
    create_history(service, supplier)

    invoice = service.process_invoice(
        make_invoice(
            supplier,
            subtotal="100000",
            vat="5000",
            total="105000",
        )
    )

    assert invoice.amount_anomaly is True
    assert invoice.risk_score >= 40
    assert invoice.requires_review is True


def test_anomaly_approval_blocked(service, supplier):
    create_history(service, supplier)

    invoice = service.process_invoice(
        make_invoice(
            supplier,
            subtotal="100000",
            vat="5000",
            total="105000",
        )
    )

    with pytest.raises(InvoiceApprovalError):
        service.approve_invoice(invoice.id)


def test_normal_supplier_amount(service, supplier):
    create_history(service, supplier)

    invoice = service.process_invoice(make_invoice(supplier))

    assert invoice.amount_anomaly is False
    assert invoice.risk_score == 0


def test_exact_anomaly_threshold(service, supplier):
    create_history(service, supplier)

    invoice = service.process_invoice(
        make_invoice(
            supplier,
            subtotal="30000",
            vat="1500",
            total="31500",
        )
    )

    assert invoice.amount_anomaly is False


def test_insufficient_history(service, supplier):
    create_history(service, supplier, count=4)

    invoice = service.process_invoice(
        make_invoice(
            supplier,
            subtotal="100000",
            vat="5000",
            total="105000",
        )
    )

    assert invoice.amount_anomaly is False


def test_currency_isolation(service, supplier):
    create_history(service, supplier)

    invoice = service.process_invoice(
        make_invoice(
            supplier,
            currency="USD",
            subtotal="100000",
            vat="5000",
            total="105000",
        )
    )

    assert invoice.amount_anomaly is False


def test_supplier_isolation(service, supplier):
    create_history(service, supplier)

    invoice = service.process_invoice(
        make_invoice(
            supplier + " Other",
            subtotal="100000",
            vat="5000",
            total="105000",
        )
    )

    assert invoice.amount_anomaly is False


def test_approved_expenditure(service, supplier):
    create_history(service, supplier)

    total = service.repository.supplier_total(supplier, "AED")

    assert total == Decimal("52500.00")


def test_rejected_invoice_excluded(service, supplier):
    invoice = service.process_invoice(make_invoice(supplier))

    service.reject_invoice(invoice.id)

    total = service.repository.supplier_total(supplier, "AED")

    assert total == Decimal("0.00")


def test_pending_invoice_excluded(service, supplier):
    service.process_invoice(make_invoice(supplier))

    total = service.repository.supplier_total(supplier, "AED")

    assert total == Decimal("0.00")


def test_invoice_listing(service, supplier):
    service.process_invoice(make_invoice(supplier))

    records = service.list_invoices(limit=10)

    assert 1 <= len(records) <= 10


def test_pending_review_listing(service, supplier):
    service.process_invoice(make_invoice(supplier))

    records = service.pending_review()

    assert records
    assert all(item.status == "pending_review" for item in records)


def test_high_risk_listing(service, supplier):
    invoice = service.process_invoice(make_invoice(supplier))

    invoice.risk_level = "critical"
    invoice.risk_score = 95

    service.db.flush()

    records = service.high_risk()

    assert records
    assert all(item.risk_level in {"high", "critical"} for item in records)
