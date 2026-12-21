"""NEXUS - Enterprise Excel spreadsheet analyzer."""

import asyncio
import base64
import binascii
import csv
import io
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any
from zipfile import BadZipFile, ZipFile

from openpyxl import load_workbook
from pydantic import BaseModel, ConfigDict, Field

from app.tools.analytics.csv_analyzer import (
    CSVAnalyzerInput,
    CSVAnalyzerOutput,
    CSVAnalyzerTool,
)
from app.tools.base import BaseTool
from app.tools.exceptions import ToolValidationError
from app.tools.schemas import (
    ToolCategory,
    ToolDefinition,
    ToolRiskLevel,
)


class ExcelAnalyzerInput(BaseModel):
    """Validated Excel input."""

    model_config = ConfigDict(extra="forbid")

    file_content: str = Field(
        min_length=1,
        max_length=7_000_000,
        description="Base64-encoded XLSX workbook.",
    )

    sheet_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=31,
    )


class ExcelAnalyzerOutput(BaseModel):
    """Structured Excel analysis report."""

    model_config = ConfigDict(extra="forbid")

    workbook_type: str
    sheet_name: str
    available_sheets: list[str]
    total_sheets: int
    file_size_bytes: int
    analysis: CSVAnalyzerOutput


class ExcelAnalyzerTool(BaseTool):
    """Analyse enterprise Excel datasets."""

    MAX_FILE_BYTES = 5_000_000
    MAX_UNCOMPRESSED_BYTES = 25_000_000
    MAX_ARCHIVE_ENTRIES = 500
    MAX_SHEETS = 25
    MAX_ROWS = 10000
    MAX_COLUMNS = 100
    MAX_CELLS = 200000
    MAX_CELL_LENGTH = 10000

    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="excel_analyzer",
            description=(
                "Analyse Excel spreadsheets, missing values, "
                "duplicates and numerical statistics."
            ),
            category=ToolCategory.ANALYTICS,
            version="1.0.0",
            risk_level=ToolRiskLevel.LOW,
            requires_approval=False,
            read_only=True,
            enabled=True,
            timeout_seconds=30,
        )

    @property
    def input_schema(self) -> type[BaseModel]:
        return ExcelAnalyzerInput

    @property
    def output_schema(self) -> type[BaseModel]:
        return ExcelAnalyzerOutput

    @classmethod
    def _decode_workbook(cls, content: str) -> bytes:
        """Decode and validate workbook content."""

        try:
            raw = base64.b64decode(
                content,
                validate=True,
            )
        except (ValueError, binascii.Error) as exc:
            raise ToolValidationError("Invalid Base64 workbook.") from exc

        if not raw or len(raw) > cls.MAX_FILE_BYTES:
            raise ToolValidationError("Invalid workbook size.")

        try:
            with ZipFile(io.BytesIO(raw)) as archive:
                entries = archive.infolist()

                if len(entries) > cls.MAX_ARCHIVE_ENTRIES:
                    raise ToolValidationError("Too many archive entries.")

                total_size = sum(entry.file_size for entry in entries)

                if total_size > cls.MAX_UNCOMPRESSED_BYTES:
                    raise ToolValidationError("Uncompressed workbook too large.")

                names = archive.namelist()

                if len(names) != len(set(names)):
                    raise ToolValidationError("Duplicate archive entries.")

                if "xl/workbook.xml" not in names or "[Content_Types].xml" not in names:
                    raise ToolValidationError("Invalid Excel workbook.")

                for entry in entries:
                    name = entry.filename.lower()

                    if entry.flag_bits & 1:
                        raise ToolValidationError("Encrypted workbook unsupported.")

                    if (
                        name.endswith("vbaproject.bin")
                        or name.startswith("xl/externallinks/")
                        or name.startswith("xl/embeddings/")
                    ):
                        raise ToolValidationError("Unsupported embedded content.")

        except BadZipFile as exc:
            raise ToolValidationError("Invalid Excel archive.") from exc

        return raw

    @staticmethod
    def _normalise_value(value: Any) -> str:
        """Normalise Excel values."""

        if value is None:
            return ""

        if isinstance(value, (datetime, date, time)):
            return value.isoformat()

        if isinstance(value, bool):
            return str(value)

        if isinstance(value, (int, float, Decimal)):
            return format(Decimal(str(value)), "f")

        return str(value).strip()

    @classmethod
    def _analyse(
        cls,
        data: ExcelAnalyzerInput,
    ) -> dict[str, Any]:
        """Analyse the selected Excel worksheet."""

        raw = cls._decode_workbook(data.file_content)

        try:
            workbook = load_workbook(
                io.BytesIO(raw),
                read_only=True,
                data_only=False,
                keep_links=False,
            )
        except Exception as exc:
            raise ToolValidationError("Unable to read workbook.") from exc

        try:
            sheets = [sheet.title for sheet in workbook.worksheets]

            if not sheets:
                raise ToolValidationError("Workbook contains no worksheets.")

            if len(sheets) > cls.MAX_SHEETS:
                raise ToolValidationError("Worksheet limit exceeded.")

            selected = data.sheet_name or sheets[0]

            if selected not in sheets:
                raise ToolValidationError("Requested worksheet does not exist.")

            worksheet = workbook[selected]

            if worksheet.max_row is not None and worksheet.max_row > cls.MAX_ROWS + 1:
                raise ToolValidationError("Worksheet row limit exceeded.")

            if (
                worksheet.max_column is not None
                and worksheet.max_column > cls.MAX_COLUMNS
            ):
                raise ToolValidationError("Worksheet column limit exceeded.")

            worksheet.reset_dimensions()

            buffer = io.StringIO(newline="")
            writer = csv.writer(buffer)

            width = None
            row_count = 0

            for index, row in enumerate(
                worksheet.iter_rows(),
                start=1,
            ):
                if index > cls.MAX_ROWS + 1:
                    raise ToolValidationError("Row limit exceeded.")

                if len(row) > cls.MAX_COLUMNS:
                    raise ToolValidationError("Column limit exceeded.")

                values = []

                for cell in row:
                    if cell.data_type == "f":
                        raise ToolValidationError("Use a values-only workbook.")

                    if cell.data_type == "e":
                        raise ToolValidationError("Excel error cell detected.")

                    value = cls._normalise_value(cell.value)

                    if len(value) > cls.MAX_CELL_LENGTH:
                        raise ToolValidationError("Cell length limit exceeded.")

                    values.append(value)

                if not any(values):
                    continue

                if width is None:
                    width = len(values)

                if len(values) > width:
                    raise ToolValidationError("Inconsistent worksheet columns.")

                values.extend([""] * (width - len(values)))

                row_count += 1

                if (row_count - 1) * width > cls.MAX_CELLS:
                    raise ToolValidationError("Cell limit exceeded.")

                writer.writerow(values)

                if buffer.tell() > 2_000_000:
                    raise ToolValidationError("Worksheet content too large.")

            if row_count < 2:
                raise ToolValidationError("Worksheet contains no data.")

            csv_input = CSVAnalyzerInput(
                csv_content=buffer.getvalue(),
            )

            analysis = CSVAnalyzerTool._analyse(csv_input)

            return {
                "workbook_type": "xlsx",
                "sheet_name": selected,
                "available_sheets": sheets,
                "total_sheets": len(sheets),
                "file_size_bytes": len(raw),
                "analysis": analysis,
            }

        finally:
            workbook.close()

    async def execute(
        self,
        arguments: BaseModel,
    ) -> dict[str, Any]:
        """Execute spreadsheet analysis."""

        data = ExcelAnalyzerInput.model_validate(arguments.model_dump())

        return await asyncio.to_thread(
            self._analyse,
            data,
        )
