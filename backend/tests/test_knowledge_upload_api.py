"""NEXUS - Knowledge document upload API tests."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.main import app
from app.rag.embeddings.base import EmbeddingError
from app.rag.ingestion.service import IngestionResult

URL = "/api/v1/knowledge/upload"
FORMATS = "/api/v1/knowledge/formats"


@pytest.fixture
def client(
    _business_identity,
):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def mock_ingestion():
    result = IngestionResult(
        document_id=uuid4(),
        source="policy.txt",
        status="indexed",
        total_chunks=3,
        total_characters=2500,
        embedding_dimensions=768,
        embedding_model="nomic-embed-text",
        duplicate=False,
        latency_ms=125.5,
    )

    with patch(
        "app.api.v1.knowledge_upload.DocumentIngestionService.ingest",
        new_callable=AsyncMock,
        return_value=result,
    ) as mocked:
        yield mocked


def upload(
    client,
    content=b"Enterprise financial policy.",
    filename="policy.txt",
    department="Finance",
):
    return client.post(
        URL,
        files={
            "file": (
                filename,
                content,
                "application/octet-stream",
            )
        },
        data={"department": department},
    )


def test_formats_endpoint(client):
    response = client.get(FORMATS)

    assert response.status_code == 200


def test_supported_formats(client):
    data = client.get(FORMATS).json()

    assert set(data["supported_formats"]) == {"pdf", "txt"}


def test_embedding_dimensions(client):
    data = client.get(FORMATS).json()

    assert data["embedding_dimensions"] == 768


def test_embedding_model(client):
    data = client.get(FORMATS).json()

    assert data["embedding_model"] == "nomic-embed-text"


def test_duplicate_prevention_enabled(client):
    data = client.get(FORMATS).json()

    assert data["duplicate_prevention"] is True


def test_file_limits(client):
    data = client.get(FORMATS).json()

    assert data["maximum_pdf_size_mb"] == 10
    assert data["maximum_text_size_mb"] == 2
    assert data["maximum_characters"] == 500000


def test_successful_upload(client, mock_ingestion):
    response = upload(client)

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "indexed"
    assert data["duplicate"] is False
    assert data["total_chunks"] == 3
    assert data["document_id"]

    mock_ingestion.assert_awaited_once()


def test_department_assignment(client, mock_ingestion):
    upload(client, department="IT")

    arguments = mock_ingestion.await_args.kwargs

    assert arguments["department"] == "IT"


def test_default_department(client, mock_ingestion):
    response = client.post(
        URL,
        files={"file": ("test.txt", b"Example document", "text/plain")},
    )

    assert response.status_code == 200

    assert mock_ingestion.await_args.kwargs["department"] == "General"


def test_content_preservation(client, mock_ingestion):
    content = b"Financial document\nSecond paragraph."

    upload(client, content=content)

    arguments = mock_ingestion.await_args.kwargs

    assert arguments["content"] == content.decode()


def test_metadata(client, mock_ingestion):
    upload(client)

    metadata = mock_ingestion.await_args.kwargs["metadata"]

    assert metadata["department"] == "Finance"
    assert metadata["upload_source"] == "knowledge_api"
    assert metadata["filename"] == "policy.txt"


def test_uppercase_extension(client, mock_ingestion):
    response = upload(client, filename="POLICY.TXT")

    assert response.status_code == 200


def test_utf8_bom(client, mock_ingestion):
    response = upload(
        client,
        content=b"\xef\xbb\xbfFinancial policy",
    )

    assert response.status_code == 200
    assert mock_ingestion.await_args.kwargs["content"] == "Financial policy"


def test_filename_normalization(client, mock_ingestion):
    response = upload(client, filename="../policy.txt")

    assert response.status_code == 200
    assert mock_ingestion.await_args.kwargs["source"] == "policy.txt"


def test_duplicate_response(client, mock_ingestion):
    mock_ingestion.return_value = mock_ingestion.return_value.model_copy(
        update={
            "duplicate": True,
            "status": "already_indexed",
        }
    )

    response = upload(client)

    assert response.status_code == 200
    assert response.json()["duplicate"] is True
    assert response.json()["status"] == "already_indexed"


@pytest.mark.parametrize(
    "filename",
    [
        "document.exe",
        "document.zip",
        "document.png",
        "document.jpg",
        "document.xlsx",
        "document.csv",
        "document.docx",
        "document.html",
        "document.json",
        "document.pdf.exe",
        "document",
    ],
)
def test_unsupported_formats(client, mock_ingestion, filename):
    response = upload(client, filename=filename)

    assert response.status_code == 415

    mock_ingestion.assert_not_awaited()


@pytest.mark.parametrize(
    "content",
    [b"", b" ", b"\n", b"\t", b"   \n   "],
)
def test_empty_content(client, mock_ingestion, content):
    response = upload(client, content=content)

    assert response.status_code == 422

    mock_ingestion.assert_not_awaited()


def test_invalid_encoding(client, mock_ingestion):
    response = upload(client, content=b"\xff\xfe\xfa")

    assert response.status_code == 422

    mock_ingestion.assert_not_awaited()


def test_null_byte(client, mock_ingestion):
    response = upload(client, content=b"Document\x00content")

    assert response.status_code == 422

    mock_ingestion.assert_not_awaited()


def test_oversized_text(client, mock_ingestion):
    content = b"A" * (2 * 1024 * 1024 + 1)

    response = upload(client, content=content)

    assert response.status_code == 413

    mock_ingestion.assert_not_awaited()


def test_character_limit(client, mock_ingestion):
    response = upload(client, content=b"A" * 500001)

    assert response.status_code == 413

    mock_ingestion.assert_not_awaited()


def test_long_filename(client, mock_ingestion):
    response = upload(client, filename="A" * 256 + ".txt")

    assert response.status_code == 400


def test_missing_file(client):
    response = client.post(URL)

    assert response.status_code == 422


def test_invalid_department(client, mock_ingestion):
    response = upload(client, department="   ")

    assert response.status_code == 422


def test_long_department(client, mock_ingestion):
    response = upload(client, department="A" * 101)

    assert response.status_code == 422


def test_pdf_upload(client, mock_ingestion):
    pdf = SimpleNamespace(
        analysis=SimpleNamespace(
            pages=[
                SimpleNamespace(
                    text="Financial policy.",
                    has_text=True,
                ),
                SimpleNamespace(
                    text="Supplier approval.",
                    has_text=True,
                ),
            ],
            total_pages=2,
            pages_without_text=0,
            requires_ocr=False,
        )
    )

    with patch(
        "app.api.v1.knowledge_upload.extract_pdf",
        new_callable=AsyncMock,
        return_value=pdf,
    ):
        response = upload(
            client,
            content=b"%PDF-1.7",
            filename="policy.pdf",
        )

    assert response.status_code == 200

    arguments = mock_ingestion.await_args.kwargs

    assert arguments["document_type"] == "pdf"
    assert arguments["metadata"]["total_pages"] == 2
    assert "Supplier approval." in arguments["content"]


def test_scanned_pdf_rejection(client, mock_ingestion):
    pdf = SimpleNamespace(
        analysis=SimpleNamespace(
            pages=[],
            total_pages=1,
            pages_without_text=1,
            requires_ocr=True,
        )
    )

    with patch(
        "app.api.v1.knowledge_upload.extract_pdf",
        new_callable=AsyncMock,
        return_value=pdf,
    ):
        response = upload(
            client,
            content=b"%PDF-1.7",
            filename="scanned.pdf",
        )

    assert response.status_code == 422

    mock_ingestion.assert_not_awaited()


def test_embedding_failure(client, mock_ingestion):
    mock_ingestion.side_effect = EmbeddingError("Unavailable")

    response = upload(client)

    assert response.status_code == 503


def test_database_failure(client, mock_ingestion):
    mock_ingestion.side_effect = SQLAlchemyError("Unavailable")

    response = upload(client)

    assert response.status_code == 503


def test_validation_failure(client, mock_ingestion):
    mock_ingestion.side_effect = ValueError("Invalid document")

    response = upload(client)

    assert response.status_code == 422


def test_unsupported_method(client):
    response = client.get(URL)

    assert response.status_code == 405


def test_openapi_registration(client):
    paths = client.get("/openapi.json").json()["paths"]

    assert URL in paths
    assert FORMATS in paths
    assert "post" in paths[URL]
