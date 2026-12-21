"""NEXUS - Batch invoice processing API."""

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi import Depends as RBACDepends
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from app.api.permissions import require_permissions
from app.api.v1.invoices import DatabaseSession
from app.api.v1.ocr import extract_image_text
from app.core.permissions import Permission
from app.repositories.invoice import DuplicateInvoiceError
from app.services.invoice import InvoiceService
from app.services.invoice_extractor import InvoiceInput

router = APIRouter(
    prefix="/api/v1/invoices",
    tags=["Batch Invoice Automation"],
)

MAX_FILES = 10
MAX_BATCH_SIZE = 40 * 1024 * 1024


class BatchItem(BaseModel):
    """Individual invoice processing result."""

    filename: str
    status: str
    invoice_id: str | None = None
    invoice_number: str | None = None
    company: str | None = None
    currency: str | None = None
    total_amount: Decimal | None = None
    risk_level: str | None = None
    requires_review: bool | None = None
    arithmetic_valid: bool | None = None
    error: str | None = None


class BatchResponse(BaseModel):
    """Aggregated invoice processing report."""

    total_files: int
    successful: int
    failed: int
    duplicates: int
    pending_review: int
    valid_totals_by_currency: dict[str, Decimal]
    results: list[BatchItem]


def store_invoice(
    db,
    data: InvoiceInput,
    filename: str,
) -> BatchItem:
    """Store one invoice in an independent transaction."""

    try:
        invoice = InvoiceService(db).process_invoice(data)

        result = BatchItem(
            filename=filename,
            status="processed",
            invoice_id=str(invoice.id),
            invoice_number=invoice.invoice_number,
            company=invoice.company,
            currency=invoice.currency,
            total_amount=invoice.total_amount,
            risk_level=invoice.risk_level,
            requires_review=invoice.requires_review,
            arithmetic_valid=invoice.arithmetic_valid,
        )

        db.commit()

        return result

    except DuplicateInvoiceError:
        db.rollback()

        return BatchItem(
            filename=filename,
            status="duplicate",
            error="Duplicate invoice detected.",
        )

    except ValueError:
        db.rollback()

        return BatchItem(
            filename=filename,
            status="failed",
            error="Incomplete or invalid invoice data.",
        )

    except SQLAlchemyError:
        db.rollback()

        return BatchItem(
            filename=filename,
            status="failed",
            error="Database processing failed.",
        )


@router.post(
    "/batch-upload",
    response_model=BatchResponse,
    summary="Process multiple invoice images",
    dependencies=[RBACDepends(require_permissions(Permission.INVOICE_UPLOAD))],
)
async def batch_upload(
    files: Annotated[list[UploadFile], File()],
    db: DatabaseSession,
) -> BatchResponse:
    """Extract, audit and aggregate multiple invoices."""

    results: list[BatchItem] = []
    totals: dict[str, Decimal] = {}

    try:
        if not files or len(files) > MAX_FILES:
            raise HTTPException(
                status_code=400,
                detail="Upload between 1 and 10 files.",
            )

        if any(file.size is None for file in files):
            raise HTTPException(
                status_code=400,
                detail="File size unavailable.",
            )

        total_size = sum(file.size or 0 for file in files)

        if total_size > MAX_BATCH_SIZE:
            raise HTTPException(
                status_code=413,
                detail="Batch exceeds the 40 MB limit.",
            )

        for file in files:
            filename = (
                (file.filename or "unknown").replace("\\", "/").split("/")[-1][:255]
            )

            try:
                ocr = await extract_image_text(
                    file=file,
                    preprocess=True,
                )

                analysis = ocr.analysis

                if not analysis.text.strip():
                    raise HTTPException(
                        status_code=422,
                        detail="No readable text detected.",
                    )

                data = InvoiceInput(
                    text=analysis.text,
                    ocr_confidence=analysis.average_confidence,
                    ocr_requires_review=analysis.requires_review,
                )

                item = await run_in_threadpool(
                    store_invoice,
                    db,
                    data,
                    filename,
                )

            except HTTPException as exc:
                item = BatchItem(
                    filename=filename,
                    status="failed",
                    error=str(exc.detail),
                )

            except ValueError:
                item = BatchItem(
                    filename=filename,
                    status="failed",
                    error="Invalid OCR extraction.",
                )

            results.append(item)

            if (
                item.status == "processed"
                and item.arithmetic_valid
                and item.currency
                and item.total_amount is not None
            ):
                totals[item.currency] = (
                    totals.get(item.currency, Decimal("0.00")) + item.total_amount
                )

        return BatchResponse(
            total_files=len(files),
            successful=sum(item.status == "processed" for item in results),
            failed=sum(item.status == "failed" for item in results),
            duplicates=sum(item.status == "duplicate" for item in results),
            pending_review=sum(item.requires_review is True for item in results),
            valid_totals_by_currency=totals,
            results=results,
        )

    finally:
        for file in files:
            await file.close()
