"""NEXUS - Automated invoice image processing."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi import Depends as RBACDepends
from pydantic import BaseModel

from app.api.permissions import require_permissions
from app.api.v1.invoices import (
    DatabaseSession,
    InvoiceResponse,
    process_invoice,
)
from app.api.v1.ocr import OCRResponse, extract_image_text
from app.core.permissions import Permission
from app.services.invoice_extractor import InvoiceInput

router = APIRouter(
    prefix="/api/v1/invoices",
    tags=["Invoice Automation"],
)


class OCRSummary(BaseModel):
    """OCR processing statistics."""

    average_confidence: float
    total_words: int
    low_confidence_words: int
    requires_review: bool
    preprocessing_applied: bool
    latency_ms: float


class AutomatedInvoiceResponse(BaseModel):
    """Complete invoice automation result."""

    filename: str
    file_size_bytes: int
    processing_status: str
    ocr: OCRSummary
    invoice: InvoiceResponse


@router.post(
    "/upload",
    response_model=AutomatedInvoiceResponse,
    status_code=201,
    summary="Extract, audit and store an invoice image",
    responses={
        400: {"description": "Invalid or empty file"},
        409: {"description": "Duplicate invoice"},
        413: {"description": "File too large"},
        415: {"description": "Unsupported format"},
        422: {"description": "Invoice extraction failed"},
        504: {"description": "OCR processing timeout"},
    },
    dependencies=[RBACDepends(require_permissions(Permission.INVOICE_UPLOAD))],
)
def upload_invoice(
    ocr_result: Annotated[OCRResponse, Depends(extract_image_text)],
    db: DatabaseSession,
) -> AutomatedInvoiceResponse:
    """Process invoice images through the complete workflow."""

    analysis = ocr_result.analysis

    if not analysis.text.strip():
        raise HTTPException(
            status_code=422,
            detail="No readable invoice text detected.",
        )

    invoice_input = InvoiceInput(
        text=analysis.text,
        ocr_confidence=analysis.average_confidence,
        ocr_requires_review=analysis.requires_review,
    )

    invoice = process_invoice(
        data=invoice_input,
        db=db,
    )

    return AutomatedInvoiceResponse(
        filename=ocr_result.filename,
        file_size_bytes=ocr_result.file_size_bytes,
        processing_status="pending_review",
        ocr=OCRSummary(
            average_confidence=analysis.average_confidence,
            total_words=analysis.total_words,
            low_confidence_words=analysis.low_confidence_words,
            requires_review=analysis.requires_review,
            preprocessing_applied=analysis.preprocessing_applied,
            latency_ms=ocr_result.latency_ms,
        ),
        invoice=invoice,
    )
