"""NEXUS - Document processing API."""

import asyncio
import base64
import json
import subprocess
import sys
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi import Depends as RBACDepends
from pydantic import BaseModel

from app.api.permissions import require_permissions
from app.core.permissions import Permission
from app.tools.documents.pdf_extractor import PDFExtractorOutput

router = APIRouter(
    prefix="/api/v1/documents",
    tags=["Document Processing"],
)

MAX_FILE_SIZE = 10 * 1024 * 1024
TIMEOUT_SECONDS = 30

pdf_slots = asyncio.Semaphore(2)


class PDFResponse(BaseModel):
    """PDF extraction API response."""

    filename: str
    file_type: str
    file_size_bytes: int
    tool_name: str
    status: str
    latency_ms: float
    analysis: PDFExtractorOutput


@router.get(
    "/formats", dependencies=[RBACDepends(require_permissions(Permission.FILE_ANALYZE))]
)
def supported_document_formats():
    """Return supported document formats."""

    return {
        "supported_formats": ["pdf"],
        "maximum_file_size_mb": 10,
        "maximum_pages": 100,
        "maximum_characters": 500000,
        "metadata_extraction": True,
        "ocr_available": False,
    }


async def run_pdf_worker(payload: bytes) -> dict:
    """Execute PDF processing with Windows compatibility."""

    async with pdf_slots:
        try:
            process = await asyncio.to_thread(
                subprocess.run,
                [
                    sys.executable,
                    "-m",
                    "app.tools.documents.pdf_worker",
                ],
                input=payload,
                capture_output=True,
                timeout=TIMEOUT_SECONDS,
                check=False,
                cwd=Path(__file__).resolve().parents[3],
            )

        except subprocess.TimeoutExpired as exc:
            raise HTTPException(
                status_code=504,
                detail="PDF processing timed out.",
            ) from exc

        except OSError as exc:
            raise HTTPException(
                status_code=500,
                detail="PDF worker unavailable.",
            ) from exc

        if process.returncode != 0:
            raise HTTPException(
                status_code=422,
                detail="Unable to process PDF document.",
            )

        try:
            result = json.loads(process.stdout)

            if not isinstance(result, dict):
                raise ValueError("Invalid worker response.")

            return result

        except (ValueError, UnicodeDecodeError) as exc:
            raise HTTPException(
                status_code=500,
                detail="Invalid document processing response.",
            ) from exc


@router.post(
    "/extract",
    response_model=PDFResponse,
    summary="Extract PDF text and metadata",
    dependencies=[RBACDepends(require_permissions(Permission.FILE_ANALYZE))],
)
async def extract_pdf(
    file: Annotated[UploadFile, File()],
    include_metadata: Annotated[bool, Form()] = True,
) -> PDFResponse:
    """Extract structured information from a PDF."""

    try:
        filename = Path((file.filename or "").replace("\\", "/")).name

        if not filename or len(filename) > 255:
            raise HTTPException(
                status_code=400,
                detail="Invalid filename.",
            )

        if Path(filename).suffix.lower() != ".pdf":
            raise HTTPException(
                status_code=415,
                detail="Only PDF documents are supported.",
            )

        content = await file.read(MAX_FILE_SIZE + 1)

        if not content:
            raise HTTPException(
                status_code=400,
                detail="Uploaded document is empty.",
            )

        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail="PDF exceeds the 10 MB limit.",
            )

        if not content.startswith(b"%PDF-"):
            raise HTTPException(
                status_code=422,
                detail="Invalid PDF signature.",
            )

        payload = json.dumps(
            {
                "file_content": base64.b64encode(content).decode("ascii"),
                "include_metadata": include_metadata,
            }
        ).encode("utf-8")

        result = await run_pdf_worker(payload)

        if result["status"] != "completed":
            raise HTTPException(
                status_code=422,
                detail="PDF extraction failed.",
            )

        return PDFResponse(
            filename=filename,
            file_type="pdf",
            file_size_bytes=len(content),
            tool_name="pdf_extractor",
            status=result["status"],
            latency_ms=result["latency_ms"],
            analysis=PDFExtractorOutput.model_validate(result["output"]),
        )

    finally:
        await file.close()
