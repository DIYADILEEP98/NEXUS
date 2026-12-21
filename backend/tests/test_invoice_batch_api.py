"""NEXUS - Batch invoice API integration tests."""

from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.dependencies import get_db
from app.database.session import get_engine
from app.main import app

URL = "/api/v1/invoices/batch-upload"


@pytest.fixture
def client(
    _business_identity,
):
    connection = get_engine().connect()
    transaction = connection.begin()

    def override_db():
        with Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        ) as session:
            yield session

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_db

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        if previous is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous

        try:
            if transaction.is_active:
                transaction.rollback()
        finally:
            connection.close()


@pytest.fixture
def supplier():
    return f"NEXUS-BATCH-{uuid4().hex[:12]}"


@pytest.fixture
def mock_ocr():
    with patch(
        "app.api.v1.invoice_batch.extract_image_text",
        new_callable=AsyncMock,
    ) as mocked:
        yield mocked


def make_ocr(
    supplier,
    number=None,
    subtotal="10000",
    vat="500",
    total="10500",
    currency="AED",
    confidence=98,
):
    number = number or f"INV-{uuid4().hex[:12]}"

    return SimpleNamespace(
        analysis=SimpleNamespace(
            text=f"""
            Invoice Number: {number}
            Date: 19 December 2026
            Company: {supplier}
            Location: Dubai, UAE
            Currency: {currency}
            Subtotal: {subtotal}
            VAT: {vat}
            Total Amount: {total}
            Payment Status: Pending
            """,
            average_confidence=confidence,
            requires_review=confidence < 80,
        )
    )


def upload(client, count=1):
    files = [
        (
            "files",
            (
                f"invoice_{index}.png",
                b"mock-image-content",
                "image/png",
            ),
        )
        for index in range(count)
    ]

    return client.post(URL, files=files)


def test_single_invoice(client, supplier, mock_ocr):
    mock_ocr.return_value = make_ocr(supplier)

    response = upload(client)

    assert response.status_code == 200

    data = response.json()

    assert data["total_files"] == 1
    assert data["successful"] == 1
    assert data["failed"] == 0
    assert data["duplicates"] == 0


def test_five_invoices(client, supplier, mock_ocr):
    mock_ocr.side_effect = [make_ocr(supplier) for _ in range(5)]

    response = upload(client, 5)
    data = response.json()

    assert response.status_code == 200
    assert data["successful"] == 5
    assert data["pending_review"] == 5

    assert Decimal(data["valid_totals_by_currency"]["AED"]) == Decimal("52500")


def test_original_financial_batch(client, supplier, mock_ocr):
    mock_ocr.side_effect = [
        make_ocr(
            supplier,
            subtotal=str(index * 10000),
            vat=str(index * 500),
            total=str(index * 10500),
        )
        for index in range(1, 6)
    ]

    data = upload(client, 5).json()

    assert data["successful"] == 5
    assert data["failed"] == 0

    assert Decimal(data["valid_totals_by_currency"]["AED"]) == Decimal("157500")


def test_duplicate_within_batch(client, supplier, mock_ocr):
    invoice = make_ocr(supplier)

    mock_ocr.side_effect = [invoice, invoice]

    data = upload(client, 2).json()

    assert data["successful"] == 1
    assert data["duplicates"] == 1
    assert data["failed"] == 0


def test_repeated_batch(client, supplier, mock_ocr):
    invoices = [make_ocr(supplier) for _ in range(5)]

    mock_ocr.side_effect = invoices + invoices

    first = upload(client, 5).json()
    second = upload(client, 5).json()

    assert first["successful"] == 5
    assert second["successful"] == 0
    assert second["duplicates"] == 5
    assert second["failed"] == 0
    assert second["pending_review"] == 0
    assert second["valid_totals_by_currency"] == {}


def test_partial_failure(client, supplier, mock_ocr):
    mock_ocr.side_effect = [
        make_ocr(supplier),
        HTTPException(status_code=422, detail="Invalid image"),
        make_ocr(supplier),
    ]

    data = upload(client, 3).json()

    assert data["successful"] == 2
    assert data["failed"] == 1
    assert data["duplicates"] == 0


def test_mixed_batch(client, supplier, mock_ocr):
    invoice = make_ocr(supplier)

    mock_ocr.side_effect = [
        invoice,
        invoice,
        HTTPException(status_code=422, detail="Invalid image"),
        make_ocr(supplier),
    ]

    data = upload(client, 4).json()

    assert data["successful"] == 2
    assert data["duplicates"] == 1
    assert data["failed"] == 1

    assert Decimal(data["valid_totals_by_currency"]["AED"]) == Decimal("21000")


def test_multiple_currencies(client, supplier, mock_ocr):
    mock_ocr.side_effect = [
        make_ocr(supplier, currency="AED"),
        make_ocr(supplier, currency="USD"),
        make_ocr(supplier, currency="EUR"),
    ]

    data = upload(client, 3).json()

    totals = data["valid_totals_by_currency"]

    assert Decimal(totals["AED"]) == Decimal("10500")
    assert Decimal(totals["USD"]) == Decimal("10500")
    assert Decimal(totals["EUR"]) == Decimal("10500")


def test_invalid_arithmetic_excluded(client, supplier, mock_ocr):
    mock_ocr.side_effect = [
        make_ocr(supplier),
        make_ocr(supplier, total="99999"),
    ]

    data = upload(client, 2).json()

    assert data["successful"] == 2
    assert data["results"][1]["arithmetic_valid"] is False

    assert Decimal(data["valid_totals_by_currency"]["AED"]) == Decimal("10500")


def test_empty_ocr_text(client, mock_ocr):
    mock_ocr.return_value = SimpleNamespace(analysis=SimpleNamespace(text="   "))

    data = upload(client).json()

    assert data["failed"] == 1
    assert data["successful"] == 0


def test_incomplete_invoice(client, mock_ocr):
    mock_ocr.return_value = SimpleNamespace(
        analysis=SimpleNamespace(
            text="Subtotal: 10000",
            average_confidence=98,
            requires_review=False,
        )
    )

    data = upload(client).json()

    assert data["failed"] == 1


def test_low_ocr_confidence(client, supplier, mock_ocr):
    mock_ocr.return_value = make_ocr(
        supplier,
        confidence=50,
    )

    data = upload(client).json()

    assert data["pending_review"] == 1
    assert data["results"][0]["requires_review"] is True


@pytest.mark.parametrize("count", [1, 2, 5, 10])
def test_supported_batch_sizes(client, supplier, mock_ocr, count):
    mock_ocr.side_effect = [make_ocr(supplier) for _ in range(count)]

    data = upload(client, count).json()

    assert data["total_files"] == count
    assert data["successful"] == count


@pytest.mark.parametrize("count", [11, 12, 15, 20])
def test_excessive_batch_size(client, mock_ocr, count):
    response = upload(client, count)

    assert response.status_code == 400
    mock_ocr.assert_not_awaited()


def test_missing_files(client):
    response = client.post(URL)

    assert response.status_code == 422


def test_unsupported_method(client):
    response = client.get(URL)

    assert response.status_code == 405


def test_batch_size_limit(client, mock_ocr):
    with patch(
        "app.api.v1.invoice_batch.MAX_BATCH_SIZE",
        5,
    ):
        response = upload(client, 2)

    assert response.status_code == 413
    mock_ocr.assert_not_awaited()


@pytest.mark.parametrize("status", [400, 413, 415, 422, 504])
def test_ocr_failure_isolation(client, supplier, mock_ocr, status):
    mock_ocr.side_effect = [
        HTTPException(status_code=status, detail="OCR failure"),
        make_ocr(supplier),
    ]

    response = upload(client, 2)

    assert response.status_code == 200

    data = response.json()

    assert data["failed"] == 1
    assert data["successful"] == 1


def test_all_files_failed(client, mock_ocr):
    mock_ocr.side_effect = [
        HTTPException(status_code=422, detail="Invalid image") for _ in range(3)
    ]

    data = upload(client, 3).json()

    assert data["failed"] == 3
    assert data["successful"] == 0
    assert data["valid_totals_by_currency"] == {}


def test_result_order(client, supplier, mock_ocr):
    mock_ocr.side_effect = [make_ocr(supplier) for _ in range(3)]

    data = upload(client, 3).json()

    filenames = [item["filename"] for item in data["results"]]

    assert filenames == [
        "invoice_0.png",
        "invoice_1.png",
        "invoice_2.png",
    ]


def test_database_persistence(client, supplier, mock_ocr):
    mock_ocr.return_value = make_ocr(supplier)

    data = upload(client).json()

    invoice_id = data["results"][0]["invoice_id"]

    response = client.get(f"/api/v1/invoices/{invoice_id}")

    assert response.status_code == 200
    assert response.json()["company"] == supplier


def test_summary_consistency(client, supplier, mock_ocr):
    invoice = make_ocr(supplier)

    mock_ocr.side_effect = [
        invoice,
        invoice,
        make_ocr(supplier),
        HTTPException(status_code=422, detail="Invalid image"),
    ]

    data = upload(client, 4).json()

    assert data["total_files"] == (
        data["successful"] + data["duplicates"] + data["failed"]
    )


def test_openapi_registration(client):
    paths = client.get("/openapi.json").json()["paths"]

    assert URL in paths
    assert "post" in paths[URL]
