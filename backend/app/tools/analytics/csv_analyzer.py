"""NEXUS - Enterprise CSV data analysis tool."""

import asyncio
import csv
import io
import re
from collections import Counter
from decimal import Decimal, localcontext
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.tools.base import BaseTool
from app.tools.exceptions import ToolValidationError
from app.tools.schemas import (
    ToolCategory,
    ToolDefinition,
    ToolRiskLevel,
)


class CSVAnalyzerInput(BaseModel):
    """Validated CSV analysis arguments."""

    model_config = ConfigDict(extra="forbid")

    csv_content: str = Field(
        min_length=1,
        max_length=2_000_000,
        description="Raw CSV text containing a header row.",
    )

    delimiter: str = Field(
        default=",",
        pattern=r"^[,;\t|]$",
    )


class ColumnAnalysis(BaseModel):
    """Individual column statistics."""

    model_config = ConfigDict(extra="forbid")

    column_name: str
    data_type: str
    missing_values: int
    unique_values: int

    minimum: str | None = None
    maximum: str | None = None
    total: str | None = None
    average: str | None = None

    most_common_value: str | None = None


class CSVAnalyzerOutput(BaseModel):
    """Structured CSV analysis report."""

    model_config = ConfigDict(extra="forbid")

    total_rows: int
    total_columns: int
    total_cells: int
    missing_cells: int
    missing_percentage: float
    duplicate_rows: int
    unique_rows: int
    numerical_columns: int
    categorical_columns: int
    empty_columns: int
    completeness_percentage: float
    columns: list[ColumnAnalysis]


class CSVAnalyzerTool(BaseTool):
    """Analyse structured business datasets."""

    MAX_ROWS = 10000
    MAX_COLUMNS = 100
    MAX_CELLS = 200000
    MAX_CELL_LENGTH = 10000

    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="csv_analyzer",
            description=(
                "Analyse CSV datasets, identify missing values, "
                "duplicates, column types and numerical statistics."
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
        return CSVAnalyzerInput

    @property
    def output_schema(self) -> type[BaseModel]:
        return CSVAnalyzerOutput

    @staticmethod
    def _is_number(value: str) -> bool:
        """Recognise ordinary decimal numbers."""

        return bool(
            re.fullmatch(
                r"[+-]?[0-9]{1,24}(?:\.[0-9]{1,12})?",
                value,
            )
        )

    @classmethod
    def _analyse_column(
        cls,
        name: str,
        values: list[str],
    ) -> ColumnAnalysis:
        """Calculate column-level statistics."""

        populated = [value for value in values if value != ""]

        missing = len(values) - len(populated)

        if not populated:
            return ColumnAnalysis(
                column_name=name,
                data_type="empty",
                missing_values=missing,
                unique_values=0,
            )

        counts = Counter(populated)

        common = counts.most_common(1)[0][0]

        if all(cls._is_number(value) for value in populated):
            numbers = [Decimal(value) for value in populated]

            with localcontext() as context:
                context.prec = 50

                total = sum(numbers, Decimal("0"))

                average = (total / Decimal(len(numbers))).quantize(Decimal("0.0001"))

            return ColumnAnalysis(
                column_name=name,
                data_type="numerical",
                missing_values=missing,
                unique_values=len(counts),
                minimum=format(min(numbers), "f"),
                maximum=format(max(numbers), "f"),
                total=format(total, "f"),
                average=format(average, "f"),
                most_common_value=common,
            )

        return ColumnAnalysis(
            column_name=name,
            data_type="categorical",
            missing_values=missing,
            unique_values=len(counts),
            most_common_value=common,
        )

    @classmethod
    def _analyse(
        cls,
        data: CSVAnalyzerInput,
    ) -> dict[str, Any]:
        """Parse and analyse bounded CSV content."""

        content = data.csv_content.lstrip("\ufeff")

        if not content.strip():
            raise ToolValidationError("CSV content is empty.")

        if "\x00" in content:
            raise ToolValidationError("Invalid CSV content.")

        reader = csv.reader(
            io.StringIO(content, newline=""),
            delimiter=data.delimiter,
            strict=True,
        )

        try:
            raw_header = next(reader, None)

            if not raw_header:
                raise ToolValidationError("CSV header is missing.")

            headers = [value.strip() for value in raw_header]

            if len(headers) > cls.MAX_COLUMNS:
                raise ToolValidationError("Maximum column limit exceeded.")

            if any(not name or len(name) > 200 for name in headers):
                raise ToolValidationError("Invalid CSV column name.")

            if len(set(headers)) != len(headers):
                raise ToolValidationError("Duplicate column names detected.")

            rows: list[tuple[str, ...]] = []

            for row in reader:
                if not row:
                    continue

                if len(row) != len(headers):
                    raise ToolValidationError("Inconsistent CSV column count.")

                if len(rows) >= cls.MAX_ROWS:
                    raise ToolValidationError("Maximum row limit exceeded.")

                if (len(rows) + 1) * len(headers) > cls.MAX_CELLS:
                    raise ToolValidationError("Maximum cell limit exceeded.")

                if any(len(value) > cls.MAX_CELL_LENGTH for value in row):
                    raise ToolValidationError("Maximum cell length exceeded.")

                rows.append(tuple(value.strip() for value in row))

        except csv.Error as exc:
            raise ToolValidationError("Malformed CSV data.") from exc

        if not rows:
            raise ToolValidationError("CSV contains no data records.")

        total_rows = len(rows)
        total_columns = len(headers)
        total_cells = total_rows * total_columns

        unique_rows = len(set(rows))
        duplicate_rows = total_rows - unique_rows

        columns = [
            cls._analyse_column(
                name,
                [row[index] for row in rows],
            )
            for index, name in enumerate(headers)
        ]

        missing_cells = sum(column.missing_values for column in columns)

        missing_percentage = round(
            missing_cells / total_cells * 100,
            2,
        )

        return {
            "total_rows": total_rows,
            "total_columns": total_columns,
            "total_cells": total_cells,
            "missing_cells": missing_cells,
            "missing_percentage": missing_percentage,
            "duplicate_rows": duplicate_rows,
            "unique_rows": unique_rows,
            "numerical_columns": sum(
                column.data_type == "numerical" for column in columns
            ),
            "categorical_columns": sum(
                column.data_type == "categorical" for column in columns
            ),
            "empty_columns": sum(column.data_type == "empty" for column in columns),
            "completeness_percentage": round(
                100 - missing_percentage,
                2,
            ),
            "columns": [column.model_dump() for column in columns],
        }

    async def execute(
        self,
        arguments: BaseModel,
    ) -> dict[str, Any]:
        """Execute CSV analysis outside the event loop."""

        data = CSVAnalyzerInput.model_validate(arguments.model_dump())

        return await asyncio.to_thread(
            self._analyse,
            data,
        )
