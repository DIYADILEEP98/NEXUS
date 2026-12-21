"""NEXUS - Financial business intelligence engine."""

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.invoice import Invoice


class CurrencyMetrics(BaseModel):
    """Currency-specific financial metrics."""

    currency: str
    total_invoices: int
    approved_expenditure: Decimal
    pending_amount: Decimal
    rejected_amount: Decimal
    approved_vat: Decimal
    average_approved_invoice: Decimal
    largest_approved_invoice: Decimal


class FinancialMetrics(BaseModel):
    """Verified financial intelligence metrics."""

    generated_at: datetime
    total_invoices: int
    unique_suppliers: int
    approved_invoices: int
    pending_invoices: int
    rejected_invoices: int
    high_risk_invoices: int
    critical_risk_invoices: int
    arithmetic_failures: int
    amount_anomalies: int
    approval_rate: Decimal
    rejection_rate: Decimal
    pending_rate: Decimal
    high_risk_rate: Decimal
    currencies: list[CurrencyMetrics]
    alerts: list[str]


class FinancialIntelligenceService:
    """Calculate deterministic business intelligence metrics."""

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def percentage(value: int, total: int) -> Decimal:
        """Calculate a percentage safely."""

        if total == 0:
            return Decimal("0.00")

        return (Decimal(value) / Decimal(total) * Decimal("100")).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )

    @staticmethod
    def money(value) -> Decimal:
        """Normalize monetary values."""

        return Decimal(str(value or 0)).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )

    def generate_metrics(self) -> FinancialMetrics:
        """Calculate invoice portfolio metrics."""

        approved = Invoice.status == "approved"
        pending = Invoice.status == "pending_review"
        rejected = Invoice.status == "rejected"

        statement = select(
            func.count(Invoice.id).label("total"),
            func.count(func.distinct(Invoice.normalized_company)).label("suppliers"),
            func.count().filter(approved).label("approved"),
            func.count().filter(pending).label("pending"),
            func.count().filter(rejected).label("rejected"),
            func.count().filter(Invoice.risk_level == "high").label("high"),
            func.count().filter(Invoice.risk_level == "critical").label("critical"),
            func.count()
            .filter(Invoice.arithmetic_valid.is_(False))
            .label("arithmetic_failures"),
            func.count().filter(Invoice.amount_anomaly.is_(True)).label("anomalies"),
        )

        summary = self.db.execute(statement).one()

        currency_statement = (
            select(
                Invoice.currency,
                func.count(Invoice.id).label("total"),
                func.sum(Invoice.total_amount)
                .filter(approved)
                .label("approved_amount"),
                func.sum(Invoice.total_amount).filter(pending).label("pending_amount"),
                func.sum(Invoice.total_amount)
                .filter(rejected)
                .label("rejected_amount"),
                func.sum(Invoice.vat).filter(approved).label("approved_vat"),
                func.avg(Invoice.total_amount).filter(approved).label("average_amount"),
                func.max(Invoice.total_amount).filter(approved).label("largest_amount"),
            )
            .group_by(Invoice.currency)
            .order_by(Invoice.currency)
        )

        currency_results = self.db.execute(currency_statement).all()

        currencies = [
            CurrencyMetrics(
                currency=row.currency,
                total_invoices=row.total,
                approved_expenditure=self.money(row.approved_amount),
                pending_amount=self.money(row.pending_amount),
                rejected_amount=self.money(row.rejected_amount),
                approved_vat=self.money(row.approved_vat),
                average_approved_invoice=self.money(row.average_amount),
                largest_approved_invoice=self.money(row.largest_amount),
            )
            for row in currency_results
        ]

        alerts = []

        if summary.total == 0:
            alerts.append("No invoice records are available.")

        if summary.critical:
            alerts.append("Critical-risk invoices require investigation.")

        if summary.high:
            alerts.append("High-risk invoices require review.")

        if summary.arithmetic_failures:
            alerts.append("Invoice arithmetic discrepancies detected.")

        if summary.anomalies:
            alerts.append("Unusual supplier invoice amounts detected.")

        if summary.pending:
            alerts.append("Invoices are awaiting human approval.")

        if len(currencies) > 1:
            alerts.append("Multiple currencies detected. Totals are separated.")

        return FinancialMetrics(
            generated_at=datetime.now(UTC),
            total_invoices=summary.total,
            unique_suppliers=summary.suppliers,
            approved_invoices=summary.approved,
            pending_invoices=summary.pending,
            rejected_invoices=summary.rejected,
            high_risk_invoices=summary.high,
            critical_risk_invoices=summary.critical,
            arithmetic_failures=summary.arithmetic_failures,
            amount_anomalies=summary.anomalies,
            approval_rate=self.percentage(
                summary.approved,
                summary.total,
            ),
            rejection_rate=self.percentage(
                summary.rejected,
                summary.total,
            ),
            pending_rate=self.percentage(
                summary.pending,
                summary.total,
            ),
            high_risk_rate=self.percentage(
                summary.high + summary.critical,
                summary.total,
            ),
            currencies=currencies,
            alerts=alerts,
        )
