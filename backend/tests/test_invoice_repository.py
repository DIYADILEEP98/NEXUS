"""NEXUS - Invoice repository integration tests."""

from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.repositories.invoice import (
    DuplicateInvoiceError,
    InvoiceRepository,
)
from app.services.invoice_audit import InvoiceAuditEngine
from app.services.invoice_extractor import InvoiceExtractor, InvoiceInput


@pytest.fixture
def repository(db_session: Session):
    return InvoiceRepository(db_session)


@pytest.fixture
def supplier():
    return f"NEXUS Supplier {uuid4().hex[:12]}"


def make_invoice(
    company,
    number=None,
    subtotal="10000",
    vat="500",
    total="10500",
    currency="AED",
):
    number = number or f"INV-{uuid4().hex[:12]}"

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

    return InvoiceExtractor.extract(InvoiceInput(text=text, ocr_confidence=98))


def save_invoice(repository, company, **kwargs):
    invoice = make_invoice(company, **kwargs)
    audit = InvoiceAuditEngine.audit(invoice)

    return repository.create(invoice, audit)


def approve_fixture(repository, invoice):
    """Simulate approval within the test transaction."""

    invoice.status = "approved"
    invoice.requires_review = False

    repository.db.flush()


def test_create_invoice(repository, supplier):
    saved = save_invoice(repository, supplier)

    assert saved.id is not None
    assert saved.company == supplier
    assert saved.total_amount == Decimal("10500.00")


def test_default_status(repository, supplier):
    saved = save_invoice(repository, supplier)

    assert saved.status == "pending_review"
    assert saved.requires_review is True


def test_default_risk(repository, supplier):
    saved = save_invoice(repository, supplier)

    assert saved.risk_score == 0
    assert saved.risk_level == "low"
    assert saved.amount_anomaly is False


def test_invoice_timestamps(repository, supplier):
    saved = save_invoice(repository, supplier)

    assert saved.created_at is not None
    assert saved.updated_at is not None


def test_invoice_fingerprint(repository, supplier):
    saved = save_invoice(repository, supplier)

    assert len(saved.fingerprint) == 64


def test_invoice_count(repository, supplier):
    before = repository.count()

    save_invoice(repository, supplier)

    assert repository.count() == before + 1


def test_get_by_id(repository, supplier):
    saved = save_invoice(repository, supplier)
    invoice_id = saved.id

    repository.db.expunge_all()

    result = repository.get_by_id(invoice_id)

    assert result is not None
    assert result.company == supplier


def test_missing_invoice(repository):
    assert repository.get_by_id(uuid4()) is None


def test_fingerprint_lookup(repository, supplier):
    saved = save_invoice(repository, supplier)

    found = repository.get_by_fingerprint(saved.fingerprint)

    assert found is not None
    assert found.id == saved.id


def test_missing_fingerprint(repository):
    fingerprint = uuid4().hex + uuid4().hex

    assert repository.get_by_fingerprint(fingerprint) is None


def test_invoice_exists(repository, supplier):
    saved = save_invoice(repository, supplier)

    assert repository.exists(saved.fingerprint) is True


def test_invoice_does_not_exist(repository):
    fingerprint = uuid4().hex + uuid4().hex

    assert repository.exists(fingerprint) is False


def test_duplicate_prevention(repository, supplier):
    invoice = make_invoice(supplier)
    audit = InvoiceAuditEngine.audit(invoice)

    repository.create(invoice, audit)

    with pytest.raises(DuplicateInvoiceError):
        repository.create(invoice, audit)


def test_duplicate_does_not_increase_count(repository, supplier):
    invoice = make_invoice(supplier)
    audit = InvoiceAuditEngine.audit(invoice)

    repository.create(invoice, audit)
    before = repository.count()

    with pytest.raises(DuplicateInvoiceError):
        repository.create(invoice, audit)

    assert repository.count() == before


def test_duplicate_with_changed_amount(repository, supplier):
    save_invoice(repository, supplier, number="INV-100")

    with pytest.raises(DuplicateInvoiceError):
        save_invoice(
            repository,
            supplier,
            number="INV-100",
            subtotal="20000",
            vat="1000",
            total="21000",
        )


def test_duplicate_case_insensitive(repository, supplier):
    save_invoice(repository, supplier, number="INV-101")

    with pytest.raises(DuplicateInvoiceError):
        save_invoice(
            repository,
            supplier.upper(),
            number="inv-101",
        )


def test_same_number_different_suppliers(repository, supplier):
    first = save_invoice(repository, supplier, number="INV-200")

    second = save_invoice(
        repository,
        supplier + " Other",
        number="INV-200",
    )

    assert first.id != second.id


def test_invoice_list(repository, supplier):
    save_invoice(repository, supplier)

    records = repository.list_invoices(limit=10)

    assert 1 <= len(records) <= 10


def test_pagination(repository, supplier):
    for _ in range(3):
        save_invoice(repository, supplier)

    first = repository.list_invoices(offset=0, limit=1)
    second = repository.list_invoices(offset=1, limit=1)

    assert first[0].id != second[0].id


@pytest.mark.parametrize(
    ("offset", "limit"),
    [
        (-1, 10),
        (0, 0),
        (0, -1),
        (0, 101),
        (0, 1000),
    ],
)
def test_invalid_pagination(repository, offset, limit):
    with pytest.raises(ValueError):
        repository.list_invoices(offset=offset, limit=limit)


def test_pending_review(repository, supplier):
    save_invoice(repository, supplier)

    records = repository.get_pending_review()

    assert records
    assert all(item.status == "pending_review" for item in records)


def test_pending_excluded_from_history(repository, supplier):
    save_invoice(repository, supplier)

    history = repository.get_supplier_history(supplier, "AED")

    assert history == []


def test_approved_supplier_history(repository, supplier):
    saved = save_invoice(repository, supplier)

    approve_fixture(repository, saved)

    history = repository.get_supplier_history(supplier, "AED")

    assert len(history) == 1
    assert history[0].id == saved.id


def test_supplier_history_case_insensitive(repository, supplier):
    saved = save_invoice(repository, supplier)

    approve_fixture(repository, saved)

    history = repository.get_supplier_history(
        supplier.upper(),
        "aed",
    )

    assert len(history) == 1


def test_supplier_history_currency_isolation(repository, supplier):
    saved = save_invoice(repository, supplier)

    approve_fixture(repository, saved)

    history = repository.get_supplier_history(supplier, "USD")

    assert history == []


def test_empty_supplier_expenditure(repository, supplier):
    total = repository.supplier_total(supplier, "AED")

    assert total == Decimal("0.00")


def test_pending_expenditure_excluded(repository, supplier):
    save_invoice(repository, supplier)

    total = repository.supplier_total(supplier, "AED")

    assert total == Decimal("0.00")


def test_approved_supplier_expenditure(repository, supplier):
    saved = save_invoice(repository, supplier)

    approve_fixture(repository, saved)

    total = repository.supplier_total(supplier, "AED")

    assert total == Decimal("10500.00")


def test_multiple_invoice_expenditure(repository, supplier):
    for _ in range(3):
        saved = save_invoice(repository, supplier)
        approve_fixture(repository, saved)

    total = repository.supplier_total(supplier, "AED")

    assert total == Decimal("31500.00")


def test_expenditure_currency_isolation(repository, supplier):
    first = save_invoice(repository, supplier, currency="AED")
    second = save_invoice(repository, supplier, currency="USD")

    approve_fixture(repository, first)
    approve_fixture(repository, second)

    assert repository.supplier_total(supplier, "AED") == Decimal("10500.00")


def test_high_risk_filter(repository):
    records = repository.get_high_risk_invoices()

    assert all(item.risk_level in {"high", "critical"} for item in records)


@pytest.mark.parametrize("limit", [0, -1, 501])
def test_invalid_history_limit(repository, supplier, limit):
    with pytest.raises(ValueError):
        repository.get_supplier_history(
            supplier,
            "AED",
            limit=limit,
        )


@pytest.mark.parametrize("limit", [0, -1, 501])
def test_invalid_review_limit(repository, limit):
    with pytest.raises(ValueError):
        repository.get_pending_review(limit=limit)


@pytest.mark.parametrize("limit", [0, -1, 501])
def test_invalid_risk_limit(repository, limit):
    with pytest.raises(ValueError):
        repository.get_high_risk_invoices(limit=limit)


def test_missing_identity(repository):
    invoice = InvoiceExtractor.extract(InvoiceInput(text="Subtotal: 100"))

    audit = InvoiceAuditEngine.audit(invoice)

    with pytest.raises(ValueError, match="identity"):
        repository.create(invoice, audit)


def test_missing_monetary_fields(repository, supplier):
    invoice = make_invoice(supplier, total="invalid")
    audit = InvoiceAuditEngine.audit(invoice)

    with pytest.raises(ValueError, match="monetary"):
        repository.create(invoice, audit)


def test_fingerprint_mismatch(repository, supplier):
    first = make_invoice(supplier)
    second = make_invoice(supplier)

    audit = InvoiceAuditEngine.audit(second)

    with pytest.raises(ValueError, match="fingerprint"):
        repository.create(first, audit)


def test_audit_duplicate_rejection(repository, supplier):
    invoice = make_invoice(supplier)

    audit = InvoiceAuditEngine.audit(invoice, [invoice])

    with pytest.raises(DuplicateInvoiceError):
        repository.create(invoice, audit)


def test_arithmetic_mismatch(repository, supplier):
    invoice = make_invoice(supplier)
    audit = InvoiceAuditEngine.audit(invoice)

    audit.arithmetic_valid = False

    with pytest.raises(ValueError, match="arithmetic"):
        repository.create(invoice, audit)


def test_invalid_total_requires_review(repository, supplier):
    saved = save_invoice(
        repository,
        supplier,
        total="99999",
    )

    assert saved.arithmetic_valid is False
    assert saved.requires_review is True
    assert saved.status == "pending_review"
    assert saved.risk_score >= 40


def test_audit_findings_persisted(repository, supplier):
    saved = save_invoice(
        repository,
        supplier,
        total="99999",
    )

    invoice_id = saved.id

    repository.db.expunge_all()

    result = repository.get_by_id(invoice_id)

    assert result is not None
    assert len(result.audit_findings) > 0
