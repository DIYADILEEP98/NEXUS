"""NEXUS - Invoice management REST API."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi import Depends as RBACDepends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api.permissions import require_permissions
from app.core.permissions import Permission
from app.database.dependencies import get_db
from app.repositories.invoice import DuplicateInvoiceError
from app.services.invoice import (
    InvoiceApprovalError,
    InvoiceNotFoundError,
    InvoiceService,
    InvoiceTransitionError,
)
from app.services.invoice_extractor import InvoiceInput

router = APIRouter(
    prefix="/api/v1/invoices",
    tags=["Invoice Management"],
)

DatabaseSession = Annotated[Session, Depends(get_db)]


class InvoiceResponse(BaseModel):
    """Structured invoice API response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    invoice_number: str
    invoice_date: date
    company: str
    location: str | None
    currency: str
    subtotal: Decimal
    vat: Decimal
    total_amount: Decimal
    payment_status: str | None
    arithmetic_valid: bool
    amount_anomaly: bool
    risk_score: int
    risk_level: str
    requires_review: bool
    status: str
    audit_findings: list[str]
    created_at: datetime
    updated_at: datetime


class InvoiceListResponse(BaseModel):
    """Paginated invoice response."""

    total: int
    offset: int
    limit: int
    invoices: list[InvoiceResponse]


class SupplierSummary(BaseModel):
    """Approved supplier expenditure."""

    company: str
    currency: str
    total_expenditure: Decimal


@router.post(
    "/process",
    response_model=InvoiceResponse,
    status_code=201,
    summary="Extract, audit and store invoice text",
    dependencies=[RBACDepends(require_permissions(Permission.INVOICE_UPLOAD))],
)
def process_invoice(
    data: InvoiceInput,
    db: DatabaseSession,
):
    service = InvoiceService(db)

    try:
        invoice = service.process_invoice(data)

        db.refresh(invoice)
        response = InvoiceResponse.model_validate(invoice)
        db.commit()

        return response

    except DuplicateInvoiceError as exc:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Duplicate invoice detected.",
        ) from exc

    except ValueError as exc:
        db.rollback()

        raise HTTPException(
            status_code=422,
            detail="Invalid or incomplete invoice data.",
        ) from exc


@router.get(
    "",
    response_model=InvoiceListResponse,
    summary="List stored invoices",
    dependencies=[RBACDepends(require_permissions(Permission.INVOICE_READ))],
)
def list_invoices(
    db: DatabaseSession,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    service = InvoiceService(db)

    records = service.list_invoices(
        offset=offset,
        limit=limit,
    )

    return InvoiceListResponse(
        total=service.repository.count(),
        offset=offset,
        limit=limit,
        invoices=[InvoiceResponse.model_validate(item) for item in records],
    )


@router.get(
    "/pending-review",
    response_model=list[InvoiceResponse],
    summary="Retrieve invoices awaiting review",
    dependencies=[RBACDepends(require_permissions(Permission.INVOICE_READ))],
)
def pending_review(
    db: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
):
    return InvoiceService(db).pending_review(limit)


@router.get(
    "/high-risk",
    response_model=list[InvoiceResponse],
    summary="Retrieve high-risk invoices",
    dependencies=[RBACDepends(require_permissions(Permission.INVOICE_READ))],
)
def high_risk(
    db: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
):
    return InvoiceService(db).high_risk(limit)


@router.get(
    "/supplier-summary",
    response_model=SupplierSummary,
    summary="Calculate approved supplier expenditure",
    dependencies=[RBACDepends(require_permissions(Permission.INVOICE_READ))],
)
def supplier_summary(
    db: DatabaseSession,
    company: Annotated[str, Query(min_length=1, max_length=255)],
    currency: Annotated[str, Query(pattern=r"^[A-Za-z]{3}$")] = "AED",
):
    service = InvoiceService(db)

    company = company.strip()

    if not company:
        raise HTTPException(
            status_code=422,
            detail="Company name is required.",
        )

    total = service.repository.supplier_total(
        company,
        currency,
    )

    return SupplierSummary(
        company=company,
        currency=currency.upper(),
        total_expenditure=total,
    )


@router.get(
    "/batch-upload",
    include_in_schema=False,
    dependencies=[RBACDepends(require_permissions(Permission.INVOICE_READ))],
)
@router.get(
    "/upload",
    include_in_schema=False,
    dependencies=[RBACDepends(require_permissions(Permission.INVOICE_READ))],
)
@router.get(
    "/process",
    include_in_schema=False,
    dependencies=[RBACDepends(require_permissions(Permission.INVOICE_READ))],
)
def reject_upload_get():
    """Reject GET requests to POST-only invoice endpoints."""

    raise HTTPException(
        status_code=405,
        detail="Method Not Allowed",
        headers={"Allow": "POST"},
    )


@router.get(
    "/{invoice_id}",
    response_model=InvoiceResponse,
    summary="Retrieve invoice details",
    dependencies=[RBACDepends(require_permissions(Permission.INVOICE_READ))],
)
def get_invoice(
    invoice_id: UUID,
    db: DatabaseSession,
):
    try:
        return InvoiceService(db).get_invoice(invoice_id)

    except InvoiceNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail="Invoice not found.",
        ) from exc


@router.post(
    "/{invoice_id}/approve",
    response_model=InvoiceResponse,
    summary="Approve an eligible invoice",
    dependencies=[RBACDepends(require_permissions(Permission.INVOICE_APPROVE))],
)
def approve_invoice(
    invoice_id: UUID,
    db: DatabaseSession,
):
    service = InvoiceService(db)

    try:
        invoice = service.approve_invoice(invoice_id)

        db.refresh(invoice)
        response = InvoiceResponse.model_validate(invoice)
        db.commit()

        return response

    except InvoiceNotFoundError as exc:
        db.rollback()

        raise HTTPException(
            status_code=404,
            detail="Invoice not found.",
        ) from exc

    except (InvoiceApprovalError, InvoiceTransitionError) as exc:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail=str(exc),
        ) from exc


@router.post(
    "/{invoice_id}/reject",
    response_model=InvoiceResponse,
    summary="Reject a pending invoice",
    dependencies=[RBACDepends(require_permissions(Permission.INVOICE_APPROVE))],
)
def reject_invoice(
    invoice_id: UUID,
    db: DatabaseSession,
):
    service = InvoiceService(db)

    try:
        invoice = service.reject_invoice(invoice_id)

        db.refresh(invoice)
        response = InvoiceResponse.model_validate(invoice)
        db.commit()

        return response

    except InvoiceNotFoundError as exc:
        db.rollback()

        raise HTTPException(
            status_code=404,
            detail="Invoice not found.",
        ) from exc

    except InvoiceTransitionError as exc:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail=str(exc),
        ) from exc
