"""NEXUS - Persistent invoice database model."""

from datetime import date
from decimal import Decimal

import sqlalchemy as ownership_sa
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.orm import mapped_column as ownership_column

from app.database.base import Base
from app.database.mixins import TimestampMixin, UUIDMixin


class Invoice(UUIDMixin, TimestampMixin, Base):
    """Store extracted invoices and financial audit results."""

    __tablename__ = "invoices"

    __table_args__ = (
        UniqueConstraint(
            "fingerprint",
            name="uq_invoices_fingerprint",
        ),
        CheckConstraint(
            "subtotal >= 0",
            name="valid_subtotal",
        ),
        CheckConstraint(
            "vat >= 0",
            name="valid_vat",
        ),
        CheckConstraint(
            "total_amount >= 0",
            name="valid_total_amount",
        ),
        CheckConstraint(
            "risk_score BETWEEN 0 AND 100",
            name="valid_risk_score",
        ),
        CheckConstraint(
            "risk_level IN ('low', 'medium', 'high', 'critical')",
            name="valid_risk_level",
        ),
        CheckConstraint(
            "status IN ('pending_review', 'approved', 'rejected')",
            name="valid_invoice_status",
        ),
        CheckConstraint(
            "length(trim(invoice_number)) > 0",
            name="non_empty_invoice_number",
        ),
        CheckConstraint(
            "length(trim(company)) > 0",
            name="non_empty_company",
        ),
        CheckConstraint(
            "currency ~ '^[A-Z]{3}$'",
            name="valid_currency",
        ),
        CheckConstraint(
            "status <> 'approved' OR "
            "(arithmetic_valid AND subtotal + vat = total_amount)",
            name="approved_arithmetic",
        ),
        Index(
            "ix_invoices_supplier_history",
            "normalized_company",
            "currency",
            "invoice_date",
        ),
        {"schema": "nexus"},
    )

    invoice_number: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
        index=True,
    )

    invoice_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        index=True,
    )

    company: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    normalized_company: Mapped[str] = mapped_column(
        String(512),
        nullable=False,
    )

    location: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
    )

    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )

    vat: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )

    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )

    payment_status: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    fingerprint: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    arithmetic_valid: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
    )

    amount_anomaly: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )

    risk_score: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    risk_level: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
    )

    requires_review: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="pending_review",
        server_default="pending_review",
        index=True,
    )

    audit_findings: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
    )

    owner_id = ownership_column(
        ownership_sa.Uuid(),
        ownership_sa.ForeignKey(
            "nexus.users.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    assigned_user_id = ownership_column(
        ownership_sa.Uuid(),
        ownership_sa.ForeignKey(
            "nexus.users.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    department = ownership_column(
        ownership_sa.String(100),
        nullable=True,
        index=True,
    )
