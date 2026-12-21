"""NEXUS financial ingestion regression tests."""

import io

import pytest

from openpyxl import Workbook

from app.api.v1.finance_ingestion import (
    preview,
    FinanceValidationError,
    FIELDS,
)


HEADER = ",".join(FIELDS) + "\n"

VALID = (
    "T001,2026-01-10,revenue,Sales,"
    "Product sales,C001,1000.00,AED\n"
)


def check(data):
    return preview(
        "transactions.csv",
        (HEADER + data).encode()
    )


def test_valid_transaction():
    result = check(VALID)
    assert result["valid"] == 1
    assert result["quality_pct"] == 100


def test_duplicate_transaction():
    result = check(VALID + VALID)
    assert result["errors"]["duplicate_id"] == 1
    assert result["valid"] == 1


def test_negative_amount():
    result = check(
        VALID.replace("1000.00", "-500")
    )
    assert result["errors"]["invalid_amount"] == 1


def test_invalid_currency():
    result = check(
        VALID.replace("AED", "USD")
    )
    assert result["errors"]["invalid_currency"] == 1


def test_invalid_date():
    result = check(
        VALID.replace("2026-01-10", "2026-02-30")
    )
    assert result["errors"]["invalid_date"] == 1


def test_missing_department():
    result = check(
        VALID.replace(",Sales,", ",,")
    )
    assert result["errors"]["missing_department"] == 1


def test_invalid_transaction_type():
    result = check(
        VALID.replace("revenue", "unknown")
    )
    assert result["errors"]["invalid_type"] == 1


def test_empty_file():
    with pytest.raises(FinanceValidationError):
        preview("empty.csv", b"")


def test_invalid_headers():
    with pytest.raises(FinanceValidationError):
        preview(
            "wrong.csv",
            b"id,value\n1,500\n"
        )


def test_unsupported_file():
    with pytest.raises(FinanceValidationError):
        preview("file.txt", b"example")


def test_financial_totals():

    expense = (
        "T002,2026-01-11,expense,Operations,"
        "Materials,V001,250.25,AED\n"
    )

    result = check(VALID + expense)

    assert result["valid_totals_aed"]["revenue"] == "1000.00"
    assert result["valid_totals_aed"]["expense"] == "250.25"
    assert result["operating_surplus_aed"] == "749.75"


def test_excel_file():

    workbook = Workbook()
    sheet = workbook.active

    sheet.append(FIELDS)

    sheet.append([
        "T001",
        "2026-01-10",
        "revenue",
        "Sales",
        "Product sales",
        "C001",
        1000,
        "AED"
    ])

    buffer = io.BytesIO()

    workbook.save(buffer)

    result = preview(
        "financial.xlsx",
        buffer.getvalue()
    )

    assert result["valid"] == 1


def test_quality_score():

    invalid = VALID.replace(
        "T001", "T002"
    ).replace(
        "AED", "USD"
    )

    result = check(VALID + invalid)

    assert result["quality_pct"] == 50
    assert result["ready"] is False
