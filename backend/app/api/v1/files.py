"""NEXUS - Business file analysis API."""

import base64
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi import Depends as RBACDepends
from pydantic import BaseModel, JsonValue

from app.api.permissions import require_permissions
from app.core.permissions import Permission
from app.tools.catalog import tool_registry
from app.tools.executor import ToolExecutionEngine
from app.tools.schemas import ToolCall, ToolExecutionStatus

router = APIRouter(
    prefix="/api/v1/files",
    tags=["File Analytics"],
)


CSV_LIMIT = 2_000_000
EXCEL_LIMIT = 5_000_000

SUPPORTED_FORMATS = {
    ".csv": "csv_analyzer",
    ".xlsx": "excel_analyzer",
}


class FileAnalysisResponse(BaseModel):
    """Structured file analysis response."""

    filename: str
    file_type: str
    file_size_bytes: int
    tool_name: str
    status: str
    latency_ms: float
    analysis: dict[str, JsonValue]


@router.get(
    "/formats",
    summary="List supported file formats",
    dependencies=[RBACDepends(require_permissions(Permission.FILE_ANALYZE))],
)
def supported_formats():
    """Return supported upload formats and limits."""

    return {
        "formats": [
            {
                "extension": ".csv",
                "max_size_bytes": CSV_LIMIT,
                "tool": "csv_analyzer",
            },
            {
                "extension": ".xlsx",
                "max_size_bytes": EXCEL_LIMIT,
                "tool": "excel_analyzer",
            },
        ]
    }


@router.post(
    "/analyze",
    response_model=FileAnalysisResponse,
    summary="Upload and analyse a business dataset",
    dependencies=[RBACDepends(require_permissions(Permission.FILE_ANALYZE))],
)
async def analyze_file(
    file: Annotated[UploadFile, File()],
    sheet_name: Annotated[str | None, Form(max_length=31)] = None,
    delimiter: Annotated[str, Form(pattern=r"^[,;\t|]$")] = ",",
) -> FileAnalysisResponse:
    """Analyse CSV or XLSX business data."""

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
                detail="Only CSV and XLSX files are supported.",
            )

        limit = CSV_LIMIT if extension == ".csv" else EXCEL_LIMIT

        content = await file.read(limit + 1)

        if not content:
            raise HTTPException(
                status_code=400,
                detail="Empty file.",
            )

        if len(content) > limit:
            raise HTTPException(
                status_code=413,
                detail="File exceeds the permitted size.",
            )

        tool_name = SUPPORTED_FORMATS[extension]

        if extension == ".csv":
            try:
                decoded = content.decode("utf-8-sig")
            except UnicodeDecodeError as exc:
                raise HTTPException(
                    status_code=400,
                    detail="CSV must use UTF-8 encoding.",
                ) from exc

            if "\x00" in decoded:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid CSV content.",
                )

            arguments = {
                "csv_content": decoded,
                "delimiter": delimiter,
            }

        else:
            if not content.startswith(b"PK\x03\x04"):
                raise HTTPException(
                    status_code=400,
                    detail="Invalid XLSX file.",
                )

            arguments = {
                "file_content": base64.b64encode(content).decode("ascii"),
                "sheet_name": sheet_name,
            }

        engine = ToolExecutionEngine(
            registry=tool_registry,
            allowed_tools=frozenset({tool_name}),
        )

        result = await engine.execute(
            ToolCall(
                tool_name=tool_name,
                arguments=arguments,
            )
        )

        if result.status == ToolExecutionStatus.TIMEOUT:
            raise HTTPException(
                status_code=504,
                detail="File processing timed out.",
            )

        if result.status == ToolExecutionStatus.REJECTED:
            raise HTTPException(
                status_code=403,
                detail="File analysis tool unavailable.",
            )

        if result.status != ToolExecutionStatus.COMPLETED or result.output is None:
            raise HTTPException(
                status_code=422,
                detail="Unable to analyse the supplied dataset.",
            )

        return FileAnalysisResponse(
            filename=filename,
            file_type=extension.lstrip("."),
            file_size_bytes=len(content),
            tool_name=tool_name,
            status=result.status.value,
            latency_ms=result.latency_ms,
            analysis=result.output,
        )

    finally:
        await file.close()
