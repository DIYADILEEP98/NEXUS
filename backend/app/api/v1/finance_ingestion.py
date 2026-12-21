"""NEXUS Financial Data Ingestion and Validation API."""

import csv
import io
import re
import zipfile

from collections import Counter
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    UploadFile,
    Response,
)

from openpyxl import load_workbook

from app.api.permissions import require_permissions
from app.core.permissions import Permission


router = APIRouter(
    prefix="/api/v1/finance",
    tags=["Finance Intelligence"],
)


LIMIT = 12 * 1024 * 1024


FIELDS = [
    "transaction_id",
    "date",
    "type",
    "department",
    "category",
    "party_id",
    "amount",
    "currency",
]


ALIASES = {
    "txn_id": "transaction_id",
    "transaction_date": "date",
    "transaction_type": "type",
    "amount_aed": "amount",
    "currency_code": "currency",
}


class FinanceValidationError(ValueError):
    """Expected financial file validation failure."""


def records(name, raw):
    """Read CSV or Excel financial records."""

    ext = Path(name).suffix.lower()

    if ext == ".csv":

        yield from csv.reader(
            io.StringIO(
                raw.decode("utf-8-sig"),
                newline=""
            ),
            strict=True,
        )

        return

    if ext != ".xlsx":
        raise FinanceValidationError(
            "Only CSV and XLSX files are supported."
        )

    with zipfile.ZipFile(io.BytesIO(raw)) as archive:

        if (
            len(archive.filelist) > 300
            or sum(
                item.file_size
                for item in archive.filelist
            ) > 80 * 1024**2
        ):
            raise FinanceValidationError(
                "Workbook exceeds expansion limits."
            )

    book = load_workbook(
        io.BytesIO(raw),
        read_only=True,
        data_only=False,
        keep_links=False,
    )

    try:

        if len(book.worksheets) != 1:
            raise FinanceValidationError(
                "Upload a workbook containing one worksheet."
            )

        sheet = book.worksheets[0]

        sheet.reset_dimensions()

        for row in sheet.iter_rows():

            if any(
                cell.data_type in ("f", "e")
                for cell in row
            ):
                raise FinanceValidationError(
                    "Replace Excel formulas and errors with clean values."
                )

            yield [cell.value for cell in row]

    finally:
        book.close()


def preview(name, raw):
    """Validate a financial ledger and calculate its quality metrics."""

    if not raw or len(raw) > LIMIT:
        raise FinanceValidationError(
            "Upload a nonempty file up to 12 MiB."
        )

    rows = records(name, raw)

    header = []

    for column in next(rows, []):

        key = re.sub(
            r"[\s-]+",
            "_",
            str(column).strip().lower()
        )

        header.append(
            ALIASES.get(key, key)
        )

    if sorted(header) != sorted(FIELDS):
        raise FinanceValidationError(
            "Expected each column once: " + ", ".join(FIELDS)
        )

    seen = set()
    errors = Counter()
    examples = []

    totals = {
        "revenue": Decimal(0),
        "expense": Decimal(0),
    }

    count = 0
    valid = 0

    for line, row in enumerate(rows, 2):

        if line > 150001:
            raise FinanceValidationError(
                "Maximum 150000 data rows."
            )

        count += 1
        issues = []

        if len(row) != len(header):

            issues.append("column_count")

        else:

            data = dict(
                zip(
                    header,
                    (
                        "" if value is None
                        else str(value).strip()
                        for value in row
                    ),
                )
            )

            for key, value in data.items():

                if not value:
                    issues.append("missing_" + key)

            transaction_id = data["transaction_id"].upper()

            if transaction_id and transaction_id in seen:
                issues.append("duplicate_id")

            if transaction_id:
                seen.add(transaction_id)

            kind = data["type"].lower()

            if kind not in totals:
                issues.append("invalid_type")

            if data["currency"].upper() != "AED":
                issues.append("invalid_currency")

            try:

                dt = row[header.index("date")]

                if not isinstance(dt, (date, datetime)):

                    if not re.fullmatch(
                        r"[0-9]{4}-[0-9]{2}-[0-9]{2}",
                        data["date"]
                    ):
                        raise ValueError

                    date.fromisoformat(data["date"])

            except ValueError:
                issues.append("invalid_date")

            amount = data["amount"]

            if (
                not re.fullmatch(
                    r"[0-9]{1,12}(?:\.[0-9]{1,2})?",
                    amount
                )
                or Decimal(amount) <= 0
            ):
                issues.append("invalid_amount")

        if issues:

            errors.update(issues)

            if len(examples) < 20:

                examples.append({
                    "row": line,
                    "issues": issues,
                })

        else:

            valid += 1

            totals[kind] += Decimal(amount)

    if not count:
        raise FinanceValidationError(
            "No financial transactions found."
        )

    return {
        "rows": count,
        "valid": valid,
        "rejected": count - valid,
        "quality_pct": round(
            100 * valid / count,
            2
        ),
        "ready": valid == count,
        "errors": dict(errors),
        "examples": examples,
        "valid_totals_aed": {
            key: f"{value:.2f}"
            for key, value in totals.items()
        },
        "operating_surplus_aed": (
            f"{totals['revenue'] - totals['expense']:.2f}"
        ),
    }


@router.post(
    "/preview",
    summary="Validate and preview financial transaction files",
    dependencies=[
        Depends(
            require_permissions(
                Permission.FINANCE_ANALYZE
            )
        )
    ],
)
def finance_preview(
    file: UploadFile,
    response: Response,
):
    """Validate an uploaded CSV or XLSX without database writes."""

    response.headers["Cache-Control"] = "no-store"

    raw = file.file.read(LIMIT + 1)

    if len(raw) > LIMIT:
        raise HTTPException(
            status_code=413,
            detail="Maximum file size is 12 MiB.",
        )

    try:

        return preview(file.filename or "", raw)

    except FinanceValidationError as exc:

        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except (
        UnicodeError,
        csv.Error,
        zipfile.BadZipFile,
        ValueError,
        KeyError,
    ) as exc:

        raise HTTPException(
            status_code=422,
            detail="Invalid financial file format.",
        ) from exc
