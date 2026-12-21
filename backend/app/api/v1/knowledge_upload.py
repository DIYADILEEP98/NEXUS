"""NEXUS - Enterprise knowledge document ingestion API."""

import asyncio
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi import Depends as RBACDepends
from sqlalchemy.exc import SQLAlchemyError

from app.api.permissions import require_permissions
from app.api.v1.documents import extract_pdf
from app.core.permissions import Permission
from app.rag.embeddings.base import EmbeddingError
from app.rag.ingestion.service import (
    DocumentIngestionService,
    IngestionResult,
)

router = APIRouter(
    prefix="/api/v1/knowledge",
    tags=["Knowledge Ingestion"],
)

MAX_TEXT_BYTES = 2 * 1024 * 1024
MAX_CHARACTERS = 500000

ingestion_slots = asyncio.Semaphore(2)


@router.get(
    "/formats",
    summary="Supported knowledge document formats",
    dependencies=[RBACDepends(require_permissions(Permission.KNOWLEDGE_READ))],
)
def knowledge_formats():
    return {
        "supported_formats": ["pdf", "txt"],
        "maximum_pdf_size_mb": 10,
        "maximum_text_size_mb": 2,
        "maximum_characters": MAX_CHARACTERS,
        "embedding_dimensions": 768,
        "embedding_model": "nomic-embed-text",
        "duplicate_prevention": True,
        "scanned_pdf_ocr": False,
    }


@router.post(
    "/upload",
    response_model=IngestionResult,
    summary="Upload documents into the AI knowledge base",
    dependencies=[RBACDepends(require_permissions(Permission.KNOWLEDGE_UPLOAD))],
)
async def upload_knowledge(
    file: Annotated[UploadFile, File()],
    department: Annotated[
        str,
        Form(min_length=1, max_length=100),
    ] = "General",
):
    """Extract and permanently index a knowledge document."""

    try:
        filename = Path((file.filename or "").replace("\\", "/")).name

        department = department.strip()

        if not filename or len(filename) > 255:
            raise HTTPException(
                status_code=400,
                detail="Invalid filename.",
            )

        if not department:
            raise HTTPException(
                status_code=422,
                detail="Department cannot be blank.",
            )

        extension = Path(filename).suffix.lower()

        if extension not in {".pdf", ".txt"}:
            raise HTTPException(
                status_code=415,
                detail="Only PDF and TXT documents are supported.",
            )

        metadata = {
            "department": department,
            "upload_source": "knowledge_api",
            "filename": filename,
        }

        if extension == ".txt":
            raw = await file.read(MAX_TEXT_BYTES + 1)

            if len(raw) > MAX_TEXT_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail="Text file exceeds the size limit.",
                )

            try:
                content = raw.decode("utf-8-sig")

            except UnicodeDecodeError as exc:
                raise HTTPException(
                    status_code=422,
                    detail="Only UTF-8 text files are supported.",
                ) from exc

        else:
            pdf = await extract_pdf(
                file=file,
                include_metadata=True,
            )

            pages = [page.text.strip() for page in pdf.analysis.pages]

            if not pages or any(not page for page in pages):
                raise HTTPException(
                    status_code=422,
                    detail="PDF requires OCR processing.",
                )

            content = "\n\n".join(pages)

            metadata["pdf_page_lengths"] = ",".join(str(len(page)) for page in pages)

            metadata["total_pages"] = pdf.analysis.total_pages
            metadata["pages_without_text"] = pdf.analysis.pages_without_text

            if pdf.analysis.requires_ocr:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        "PDF contains pages without extractable text. "
                        "OCR processing is required."
                    ),
                )

        if not content.strip():
            raise HTTPException(
                status_code=422,
                detail="Document contains no readable text.",
            )

        if "\x00" in content:
            raise HTTPException(
                status_code=422,
                detail="Document contains invalid characters.",
            )

        if len(content) > MAX_CHARACTERS:
            raise HTTPException(
                status_code=413,
                detail="Document exceeds character limit.",
            )

        service = DocumentIngestionService()

        async with ingestion_slots:
            return await service.ingest(
                source=filename,
                content=content,
                department=department,
                document_type=extension.lstrip("."),
                metadata=metadata,
            )

    except EmbeddingError as exc:
        raise HTTPException(
            status_code=503,
            detail="Embedding service unavailable.",
        ) from exc

    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail="Knowledge database unavailable.",
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail="Document ingestion failed validation.",
        ) from exc

    finally:
        await file.close()
