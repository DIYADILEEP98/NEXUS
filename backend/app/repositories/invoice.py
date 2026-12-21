"""NEXUS - Invoice database repository."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.invoice import Invoice
from app.services.invoice_audit import InvoiceAuditEngine, InvoiceAuditResult
from app.services.invoice_extractor import InvoiceOutput


class DuplicateInvoiceError(Exception):
    """Raised when an invoice already exists."""


class InvoiceRepository:
    """Manage persistent invoice records."""

    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, invoice_id: UUID) -> Invoice | None:
        """Retrieve invoice by UUID."""

        return self.db.get(Invoice, invoice_id)

    def get_by_fingerprint(
        self,
        fingerprint: str,
    ) -> Invoice | None:
        """Retrieve invoice by unique fingerprint."""

        statement = select(Invoice).where(Invoice.fingerprint == fingerprint)

        return self.db.execute(statement).scalar_one_or_none()

    def exists(self, fingerprint: str) -> bool:
        """Check whether an invoice exists."""

        statement = select(
            select(Invoice.id).where(Invoice.fingerprint == fingerprint).exists()
        )

        return self.db.execute(statement).scalar_one()

    def count(self) -> int:
        """Return total stored invoices."""

        statement = select(func.count()).select_from(Invoice)

        return self.db.execute(statement).scalar_one()

    def list_invoices(
        self,
        offset: int = 0,
        limit: int = 50,
    ) -> list[Invoice]:
        """Retrieve paginated invoices."""

        if offset < 0 or not 1 <= limit <= 100:
            raise ValueError("Invalid pagination parameters.")

        statement = (
            select(Invoice)
            .order_by(
                Invoice.created_at.desc(),
                Invoice.id.desc(),
            )
            .offset(offset)
            .limit(limit)
        )

        return list(self.db.scalars(statement))

    def get_supplier_history(
        self,
        company: str,
        currency: str,
        limit: int = 100,
    ) -> list[Invoice]:
        """Retrieve approved supplier invoices."""

        if not 1 <= limit <= 500:
            raise ValueError("History limit must be between 1 and 500.")

        normalized_company = InvoiceAuditEngine.normalize(company)

        statement = (
            select(Invoice)
            .where(
                Invoice.normalized_company == normalized_company,
                Invoice.currency == currency.strip().upper(),
                Invoice.status == "approved",
                Invoice.arithmetic_valid.is_(True),
                Invoice.total_amount > 0,
            )
            .order_by(
                Invoice.invoice_date.desc(),
                Invoice.id.desc(),
            )
            .limit(limit)
        )

        return list(self.db.scalars(statement))

    def get_pending_review(
        self,
        limit: int = 100,
    ) -> list[Invoice]:
        """Retrieve invoices awaiting human review."""

        if not 1 <= limit <= 500:
            raise ValueError("Invalid review limit.")

        statement = (
            select(Invoice)
            .where(Invoice.status == "pending_review")
            .order_by(
                Invoice.risk_score.desc(),
                Invoice.created_at.asc(),
                Invoice.id.asc(),
            )
            .limit(limit)
        )

        return list(self.db.scalars(statement))

    def get_high_risk_invoices(
        self,
        limit: int = 100,
    ) -> list[Invoice]:
        """Retrieve high-risk and critical invoices."""

        if not 1 <= limit <= 500:
            raise ValueError("Invalid risk limit.")

        statement = (
            select(Invoice)
            .where(Invoice.risk_level.in_(["high", "critical"]))
            .order_by(
                Invoice.risk_score.desc(),
                Invoice.created_at.desc(),
                Invoice.id.desc(),
            )
            .limit(limit)
        )

        return list(self.db.scalars(statement))

    def supplier_total(
        self,
        company: str,
        currency: str,
    ) -> Decimal:
        """Calculate approved supplier expenditure."""

        normalized_company = InvoiceAuditEngine.normalize(company)

        statement = select(func.sum(Invoice.total_amount)).where(
            Invoice.normalized_company == normalized_company,
            Invoice.currency == currency.strip().upper(),
            Invoice.status == "approved",
        )

        result = self.db.execute(statement).scalar_one()

        return result if result is not None else Decimal("0.00")

    def create(
        self,
        invoice: InvoiceOutput,
        audit: InvoiceAuditResult,
    ) -> Invoice:
        """Insert an invoice with atomic duplicate prevention."""

        if not all(
            [
                invoice.invoice_number,
                invoice.invoice_date,
                invoice.company,
                invoice.currency,
            ]
        ):
            raise ValueError("Required invoice identity fields are missing.")

        if (
            invoice.subtotal is None
            or invoice.vat is None
            or invoice.total_amount is None
        ):
            raise ValueError("Required monetary fields are missing.")

        fingerprint = InvoiceAuditEngine.fingerprint(invoice)

        if fingerprint != audit.fingerprint:
            raise ValueError("Invoice audit fingerprint mismatch.")

        if audit.duplicate_detected:
            raise DuplicateInvoiceError("Duplicate invoice detected.")

        arithmetic_valid = invoice.subtotal + invoice.vat == invoice.total_amount

        if (
            arithmetic_valid != invoice.arithmetic_valid
            or arithmetic_valid != audit.arithmetic_valid
        ):
            raise ValueError("Invoice arithmetic validation mismatch.")

        statement = (
            insert(Invoice)
            .values(
                invoice_number=invoice.invoice_number,
                invoice_date=date.fromisoformat(invoice.invoice_date),
                company=invoice.company,
                normalized_company=InvoiceAuditEngine.normalize(invoice.company),
                location=invoice.location,
                currency=invoice.currency,
                subtotal=invoice.subtotal,
                vat=invoice.vat,
                total_amount=invoice.total_amount,
                payment_status=invoice.payment_status,
                fingerprint=fingerprint,
                arithmetic_valid=arithmetic_valid,
                amount_anomaly=audit.amount_anomaly,
                risk_score=audit.risk_score,
                risk_level=audit.risk_level,
                requires_review=True,
                status="pending_review",
                audit_findings=audit.findings,
            )
            .on_conflict_do_nothing(index_elements=["fingerprint"])
            .returning(Invoice)
        )

        saved = self.db.execute(statement).scalar_one_or_none()

        if saved is None:
            raise DuplicateInvoiceError("Invoice already exists in the database.")

        return saved
