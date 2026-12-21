"""NEXUS - Invoice processing and approval service."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.invoice import Invoice
from app.repositories.invoice import (
    DuplicateInvoiceError,
    InvoiceRepository,
)
from app.services.invoice_audit import InvoiceAuditEngine
from app.services.invoice_extractor import (
    InvoiceExtractor,
    InvoiceInput,
    InvoiceOutput,
)


class InvoiceNotFoundError(Exception):
    """Requested invoice does not exist."""


class InvoiceApprovalError(Exception):
    """Invoice approval is blocked."""


class InvoiceTransitionError(Exception):
    """Invalid invoice status transition."""


class InvoiceService:
    """Manage invoice processing and approval workflows."""

    def __init__(self, db: Session):
        self.db = db
        self.repository = InvoiceRepository(db)

    def get_invoice(self, invoice_id: UUID) -> Invoice:
        """Retrieve an existing invoice."""

        invoice = self.repository.get_by_id(invoice_id)

        if invoice is None:
            raise InvoiceNotFoundError("Invoice not found.")

        return invoice

    def _get_locked_invoice(self, invoice_id: UUID) -> Invoice:
        """Lock invoice during approval or rejection."""

        statement = (
            select(Invoice)
            .where(Invoice.id == invoice_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        invoice = self.db.execute(statement).scalar_one_or_none()

        if invoice is None:
            raise InvoiceNotFoundError("Invoice not found.")

        return invoice

    @staticmethod
    def _to_history(invoice: Invoice) -> InvoiceOutput:
        """Convert an approved database record into audit history."""

        return InvoiceOutput(
            invoice_number=invoice.invoice_number,
            invoice_date=invoice.invoice_date.isoformat(),
            company=invoice.company,
            location=invoice.location,
            currency=invoice.currency,
            subtotal=invoice.subtotal,
            vat=invoice.vat,
            total_amount=invoice.total_amount,
            calculated_total=invoice.subtotal + invoice.vat,
            effective_vat_percentage=None,
            payment_status=invoice.payment_status,
            arithmetic_valid=invoice.arithmetic_valid,
            extraction_completeness=100,
            requires_review=invoice.requires_review,
            missing_fields=[],
            warnings=invoice.audit_findings,
        )

    def process_invoice(self, data: InvoiceInput) -> Invoice:
        """Extract, audit and store an invoice."""

        invoice = InvoiceExtractor.extract(data)

        if not invoice.company or not invoice.invoice_number:
            raise ValueError("Invoice identity is incomplete.")

        if not invoice.currency:
            raise ValueError("Invoice currency is missing.")

        fingerprint = InvoiceAuditEngine.fingerprint(invoice)

        if self.repository.exists(fingerprint):
            raise DuplicateInvoiceError("This supplier invoice already exists.")

        records = self.repository.get_supplier_history(
            company=invoice.company,
            currency=invoice.currency,
            limit=100,
        )

        history = [self._to_history(record) for record in records]

        audit = InvoiceAuditEngine.audit(invoice, history)

        saved = self.repository.create(invoice, audit)

        self.db.flush()

        return saved

    def approve_invoice(self, invoice_id: UUID) -> Invoice:
        """Approve an eligible invoice after human review."""

        invoice = self._get_locked_invoice(invoice_id)

        if invoice.status != "pending_review":
            raise InvoiceTransitionError("Only pending invoices can be approved.")

        if not invoice.arithmetic_valid:
            raise InvoiceApprovalError("Invoice arithmetic validation failed.")

        if invoice.subtotal + invoice.vat != invoice.total_amount:
            raise InvoiceApprovalError("Invoice total is inconsistent.")

        if invoice.total_amount <= 0:
            raise InvoiceApprovalError("Invoice total must be positive.")

        if invoice.risk_level in {"high", "critical"}:
            raise InvoiceApprovalError("High-risk invoice requires escalation.")

        if invoice.amount_anomaly:
            raise InvoiceApprovalError("Unusual invoice amount requires investigation.")

        if invoice.audit_findings:
            raise InvoiceApprovalError("Resolve audit findings before approval.")

        invoice.status = "approved"
        invoice.requires_review = False

        self.db.flush()

        return invoice

    def reject_invoice(self, invoice_id: UUID) -> Invoice:
        """Reject an invoice awaiting review."""

        invoice = self._get_locked_invoice(invoice_id)

        if invoice.status != "pending_review":
            raise InvoiceTransitionError("Only pending invoices can be rejected.")

        invoice.status = "rejected"
        invoice.requires_review = False

        self.db.flush()

        return invoice

    def list_invoices(
        self,
        offset: int = 0,
        limit: int = 50,
    ) -> list[Invoice]:
        """Retrieve paginated invoices."""

        return self.repository.list_invoices(
            offset=offset,
            limit=limit,
        )

    def pending_review(self, limit: int = 100) -> list[Invoice]:
        """Retrieve invoices awaiting review."""

        return self.repository.get_pending_review(limit)

    def high_risk(self, limit: int = 100) -> list[Invoice]:
        """Retrieve high-risk invoices."""

        return self.repository.get_high_risk_invoices(limit)
