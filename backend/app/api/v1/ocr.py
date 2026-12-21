"""NEXUS - OCR document processing API."""

import asyncio
import base64
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi import Depends as RBACDepends
from pydantic import BaseModel

from app.api.permissions import require_permissions
from app.core.permissions import Permission
from app.tools.catalog import tool_registry
from app.tools.documents.ocr_extractor import OCRExtractorOutput
from app.tools.executor import ToolExecutionEngine
from app.tools.schemas import ToolCall

router = APIRouter(
    prefix="/api/v1/ocr",
    tags=["Optical Character Recognition"],
)

MAX_FILE_SIZE = 10 * 1024 * 1024
SUPPORTED_FORMATS = {".png", ".jpg", ".jpeg", ".tif", ".tiff"}

ocr_slots = asyncio.Semaphore(2)


class OCRResponse(BaseModel):
    """Structured OCR API response."""

    filename: str
    file_size_bytes: int
    tool_name: str
    status: str
    latency_ms: float
    analysis: OCRExtractorOutput


@router.get(
    "/formats", dependencies=[RBACDepends(require_permissions(Permission.FILE_ANALYZE))]
)
def supported_ocr_formats():
    """Return supported OCR formats."""

    return {
        "supported_formats": sorted(SUPPORTED_FORMATS),
        "maximum_file_size_mb": 10,
        "maximum_pixels": 12000000,
        "languages": ["eng"],
        "preprocessing_available": True,
        "confidence_scoring": True,
    }


@router.post(
    "/extract",
    response_model=OCRResponse,
    summary="Extract text from invoices and business images",
    dependencies=[RBACDepends(require_permissions(Permission.FILE_ANALYZE))],
)
async def extract_image_text(
    file: Annotated[UploadFile, File()],
    preprocess: Annotated[bool, Form()] = True,
) -> OCRResponse:
    """Extract image text using Tesseract OCR."""

    try:
        filename = Path((file.filename or "").replace("\\", "/")).name

        if not filename or len(filename) > 255:
            raise HTTPException(
                status_code=400,
                detail="Invalid filename.",
            )

        extension = Path(filename).suffix.lower()

        if extension not in SUPPORTED_FORMATS:
            raise HTTPException(
                status_code=415,
                detail="Unsupported image format.",
            )

        content = await file.read(MAX_FILE_SIZE + 1)

        if not content:
            raise HTTPException(
                status_code=400,
                detail="Uploaded image is empty.",
            )

        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail="Image exceeds the 10 MB limit.",
            )

        signatures = {
            ".png": (b"\x89PNG\r\n\x1a\n",),
            ".jpg": (b"\xff\xd8\xff",),
            ".jpeg": (b"\xff\xd8\xff",),
            ".tif": (b"II*\x00", b"MM\x00*"),
            ".tiff": (b"II*\x00", b"MM\x00*"),
        }

        if not content.startswith(signatures[extension]):
            raise HTTPException(
                status_code=422,
                detail="Image signature does not match its extension.",
            )

        engine = ToolExecutionEngine(
            registry=tool_registry,
            allowed_tools=frozenset({"ocr_extractor"}),
        )

        request = ToolCall(
            tool_name="ocr_extractor",
            arguments={
                "file_content": base64.b64encode(content).decode("ascii"),
                "preprocess": preprocess,
            },
        )

        async with ocr_slots:
            result = await engine.execute(request)

        if result.status.value == "timeout":
            raise HTTPException(
                status_code=504,
                detail="OCR processing timed out.",
            )

        if result.status.value == "rejected":
            raise HTTPException(
                status_code=403,
                detail="OCR execution rejected.",
            )

        if result.status.value != "completed" or result.output is None:
            raise HTTPException(
                status_code=422,
                detail="Unable to extract image text.",
            )

        return OCRResponse(
            filename=filename,
            file_size_bytes=len(content),
            tool_name="ocr_extractor",
            status=result.status.value,
            latency_ms=result.latency_ms,
            analysis=OCRExtractorOutput.model_validate(result.output),
        )

    finally:
        await file.close()
