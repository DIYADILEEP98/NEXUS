"""NEXUS - PDF document API integration tests."""

import subprocess
from unittest.mock import AsyncMock, patch

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.main import app

URL = "/api/v1/documents/extract"
FORMATS_URL = "/api/v1/documents/formats"


@pytest.fixture
def client(
    _business_identity,
):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def pdf_bytes():
    with pymupdf.open() as document:
        document.set_metadata(
            {
                "title": "NEXUS Financial Report",
                "author": "NEXUS AI",
            }
        )

        page = document.new_page()

        page.insert_text(
            (72, 72),
            "Revenue AED 850000\nExpenses AED 595000\nProfit AED 255000",
        )

        page = document.new_page()

        page.insert_text(
            (72, 72),
            "Business recommendations",
        )

        return document.tobytes()


def upload(client, content, filename="report.pdf", metadata=True):
    return client.post(
        URL,
        files={
            "file": (
                filename,
                content,
                "application/pdf",
            )
        },
        data={"include_metadata": str(metadata).lower()},
    )


def test_formats_endpoint(client):
    response = client.get(FORMATS_URL)

    assert response.status_code == 200
    assert "pdf" in response.json()["supported_formats"]


def test_file_size_configuration(client):
    data = client.get(FORMATS_URL).json()

    assert data["maximum_file_size_mb"] == 10


def test_page_limit_configuration(client):
    data = client.get(FORMATS_URL).json()

    assert data["maximum_pages"] == 100


def test_metadata_configuration(client):
    data = client.get(FORMATS_URL).json()

    assert data["metadata_extraction"] is True


def test_ocr_configuration(client):
    data = client.get(FORMATS_URL).json()

    assert data["ocr_available"] is False


def test_pdf_upload(client, pdf_bytes):
    response = upload(client, pdf_bytes)

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["status"] == "completed"
    assert data["tool_name"] == "pdf_extractor"
    assert data["filename"] == "report.pdf"
    assert data["file_type"] == "pdf"
    assert data["file_size_bytes"] == len(pdf_bytes)
    assert data["latency_ms"] >= 0


def test_pdf_content(client, pdf_bytes):
    response = upload(client, pdf_bytes)

    assert response.status_code == 200, response.text

    analysis = response.json()["analysis"]

    assert analysis["total_pages"] == 2
    assert analysis["total_words"] > 0
    assert analysis["total_characters"] > 0
    assert analysis["pages_with_text"] == 2
    assert analysis["requires_ocr"] is False

    text = analysis["pages"][0]["text"]

    assert "850000" in text
    assert "595000" in text
    assert "255000" in text


def test_pdf_metadata(client, pdf_bytes):
    response = upload(client, pdf_bytes)

    assert response.status_code == 200

    metadata = response.json()["analysis"]["metadata"]

    assert metadata["author"] == "NEXUS AI"
    assert metadata["title"] == "NEXUS Financial Report"


def test_disabled_metadata(client, pdf_bytes):
    response = upload(client, pdf_bytes, metadata=False)

    assert response.status_code == 200
    assert response.json()["analysis"]["metadata"] == {}


def test_uppercase_extension(client, pdf_bytes):
    response = upload(client, pdf_bytes, "REPORT.PDF")

    assert response.status_code == 200


def test_blank_pdf(client):
    with pymupdf.open() as document:
        document.new_page()
        content = document.tobytes()

    response = upload(client, content)

    assert response.status_code == 200

    analysis = response.json()["analysis"]

    assert analysis["requires_ocr"] is True
    assert analysis["total_words"] == 0


def test_encrypted_pdf(client):
    with pymupdf.open() as document:
        document.new_page()

        content = document.tobytes(
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            owner_pw="test-owner",
            user_pw="test-user",
        )

    response = upload(client, content)

    assert response.status_code == 422


@pytest.mark.parametrize(
    "filename",
    [
        "report.csv",
        "report.xlsx",
        "report.docx",
        "report.txt",
        "report.html",
        "report.exe",
        "report.zip",
        "report.png",
        "report.pdf.exe",
        "report",
    ],
)
def test_unsupported_formats(client, filename):
    response = upload(client, b"example", filename)

    assert response.status_code == 415


def test_missing_file(client):
    response = client.post(URL)

    assert response.status_code == 422


def test_empty_file(client):
    response = upload(client, b"")

    assert response.status_code == 400


def test_invalid_signature(client):
    response = upload(client, b"This is not a PDF")

    assert response.status_code == 422


def test_corrupted_pdf(client):
    response = upload(client, b"%PDF-1.7\ncorrupted")

    assert response.status_code == 422


def test_oversized_pdf(client):
    content = b"%PDF-" + b"A" * (10 * 1024 * 1024)

    response = upload(client, content)

    assert response.status_code == 413


def test_long_filename(client, pdf_bytes):
    filename = "a" * 256 + ".pdf"

    response = upload(client, pdf_bytes, filename)

    assert response.status_code == 400


def test_filename_normalization(client, pdf_bytes):
    response = upload(client, pdf_bytes, "../report.pdf")

    assert response.status_code == 200
    assert response.json()["filename"] == "report.pdf"


def test_invalid_metadata_parameter(client, pdf_bytes):
    response = client.post(
        URL,
        files={"file": ("report.pdf", pdf_bytes, "application/pdf")},
        data={"include_metadata": "invalid"},
    )

    assert response.status_code == 422


def test_invalid_http_method(client):
    response = client.get(URL)

    assert response.status_code == 405


def test_openapi_registration(client):
    paths = client.get("/openapi.json").json()["paths"]

    assert URL in paths
    assert FORMATS_URL in paths
    assert "post" in paths[URL]


def test_worker_timeout(client, pdf_bytes):
    with patch(
        "app.api.v1.documents.asyncio.to_thread",
        new_callable=AsyncMock,
        side_effect=subprocess.TimeoutExpired("pdf_worker", 30),
    ):
        response = upload(client, pdf_bytes)

    assert response.status_code == 504


def test_worker_unavailable(client, pdf_bytes):
    with patch(
        "app.api.v1.documents.asyncio.to_thread",
        new_callable=AsyncMock,
        side_effect=OSError("Worker unavailable"),
    ):
        response = upload(client, pdf_bytes)

    assert response.status_code == 500


def test_worker_process_failure(client, pdf_bytes):
    process = subprocess.CompletedProcess(
        args=[],
        returncode=1,
        stdout=b"",
        stderr=b"processing failure",
    )

    with patch(
        "app.api.v1.documents.asyncio.to_thread",
        new_callable=AsyncMock,
        return_value=process,
    ):
        response = upload(client, pdf_bytes)

    assert response.status_code == 422


@pytest.mark.parametrize(
    "content",
    [
        b"invalid JSON",
        b"[]",
        b"null",
        b"",
    ],
)
def test_invalid_worker_response(client, pdf_bytes, content):
    process = subprocess.CompletedProcess(
        args=[],
        returncode=0,
        stdout=content,
        stderr=b"",
    )

    with patch(
        "app.api.v1.documents.asyncio.to_thread",
        new_callable=AsyncMock,
        return_value=process,
    ):
        response = upload(client, pdf_bytes)

    assert response.status_code == 500


@pytest.mark.parametrize(
    "status",
    ["failed", "rejected", "timeout"],
)
def test_unsuccessful_extraction(client, pdf_bytes, status):
    with patch(
        "app.api.v1.documents.run_pdf_worker",
        new_callable=AsyncMock,
        return_value={
            "status": status,
            "output": None,
            "latency_ms": 1.0,
        },
    ):
        response = upload(client, pdf_bytes)

    assert response.status_code == 422
