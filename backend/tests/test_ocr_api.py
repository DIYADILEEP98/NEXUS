"""NEXUS - OCR API automated tests."""

import io
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app

URL = "/api/v1/ocr/extract"
FORMATS_URL = "/api/v1/ocr/formats"


@pytest.fixture
def client(
    _business_identity,
):
    with TestClient(app) as test_client:
        yield test_client


def make_image(image_format="PNG"):
    with Image.new("RGB", (500, 300), "white") as image:
        buffer = io.BytesIO()
        image.save(buffer, format=image_format)
        return buffer.getvalue()


@pytest.fixture
def image_bytes():
    return make_image()


def make_result(status="completed"):
    return SimpleNamespace(
        status=SimpleNamespace(value=status),
        latency_ms=125.5,
        output={
            "text": "NEXUS Invoice Total 10500",
            "total_words": 4,
            "total_characters": 25,
            "average_confidence": 96.5,
            "low_confidence_words": 0,
            "requires_review": False,
            "image_width": 500,
            "image_height": 300,
            "image_format": "PNG",
            "preprocessing_applied": True,
            "language": "eng",
        }
        if status == "completed"
        else None,
    )


@pytest.fixture
def mock_engine():
    with patch(
        "app.api.v1.ocr.ToolExecutionEngine.execute",
        new_callable=AsyncMock,
        return_value=make_result(),
    ) as mocked:
        yield mocked


def upload(client, content, filename="invoice.png", preprocess=True):
    return client.post(
        URL,
        files={"file": (filename, content, "application/octet-stream")},
        data={"preprocess": str(preprocess).lower()},
    )


def test_formats_endpoint(client):
    response = client.get(FORMATS_URL)
    assert response.status_code == 200


def test_supported_formats(client):
    data = client.get(FORMATS_URL).json()

    assert set(data["supported_formats"]) == {".png", ".jpg", ".jpeg", ".tif", ".tiff"}


def test_file_size_limit(client):
    data = client.get(FORMATS_URL).json()

    assert data["maximum_file_size_mb"] == 10


def test_pixel_limit(client):
    data = client.get(FORMATS_URL).json()

    assert data["maximum_pixels"] == 12000000


def test_supported_languages(client):
    data = client.get(FORMATS_URL).json()

    assert "eng" in data["languages"]


def test_preprocessing_available(client):
    data = client.get(FORMATS_URL).json()

    assert data["preprocessing_available"] is True


def test_confidence_scoring(client):
    data = client.get(FORMATS_URL).json()

    assert data["confidence_scoring"] is True


def test_successful_upload(client, image_bytes, mock_engine):
    response = upload(client, image_bytes)

    assert response.status_code == 200

    data = response.json()

    assert data["filename"] == "invoice.png"
    assert data["status"] == "completed"
    assert data["tool_name"] == "ocr_extractor"
    assert data["file_size_bytes"] == len(image_bytes)

    mock_engine.assert_awaited_once()


def test_extracted_text(client, image_bytes, mock_engine):
    data = upload(client, image_bytes).json()

    assert "NEXUS" in data["analysis"]["text"]
    assert "10500" in data["analysis"]["text"]


def test_confidence_score(client, image_bytes, mock_engine):
    data = upload(client, image_bytes).json()

    assert data["analysis"]["average_confidence"] == 96.5


def test_word_count(client, image_bytes, mock_engine):
    data = upload(client, image_bytes).json()

    assert data["analysis"]["total_words"] == 4


def test_review_status(client, image_bytes, mock_engine):
    data = upload(client, image_bytes).json()

    assert data["analysis"]["requires_review"] is False


def test_latency(client, image_bytes, mock_engine):
    data = upload(client, image_bytes).json()

    assert data["latency_ms"] == 125.5


def test_low_confidence_review(client, image_bytes, mock_engine):
    result = make_result()

    result.output["average_confidence"] = 55.0
    result.output["requires_review"] = True
    result.output["low_confidence_words"] = 3

    mock_engine.return_value = result

    response = upload(client, image_bytes)

    assert response.status_code == 200
    assert response.json()["analysis"]["requires_review"] is True


def test_preprocessing_disabled(client, image_bytes, mock_engine):
    result = make_result()
    result.output["preprocessing_applied"] = False

    mock_engine.return_value = result

    response = upload(client, image_bytes, preprocess=False)

    assert response.status_code == 200

    request = mock_engine.await_args.args[0]

    assert request.arguments["preprocess"] is False


@pytest.mark.parametrize(
    ("filename", "image_format"),
    [
        ("invoice.png", "PNG"),
        ("invoice.PNG", "PNG"),
        ("invoice.jpg", "JPEG"),
        ("invoice.jpeg", "JPEG"),
        ("invoice.JPG", "JPEG"),
        ("invoice.tif", "TIFF"),
        ("invoice.tiff", "TIFF"),
    ],
)
def test_valid_formats(client, mock_engine, filename, image_format):
    content = make_image(image_format)

    result = make_result()
    result.output["image_format"] = image_format
    mock_engine.return_value = result

    response = upload(client, content, filename)

    assert response.status_code == 200


@pytest.mark.parametrize(
    "filename",
    [
        "invoice.pdf",
        "invoice.csv",
        "invoice.xlsx",
        "invoice.docx",
        "invoice.exe",
        "invoice.zip",
        "invoice.html",
        "invoice.txt",
        "invoice.gif",
        "invoice.bmp",
        "invoice.png.exe",
        "invoice",
    ],
)
def test_unsupported_formats(client, filename, mock_engine):
    response = upload(client, b"invalid", filename)

    assert response.status_code == 415
    mock_engine.assert_not_awaited()


def test_missing_file(client):
    response = client.post(URL)

    assert response.status_code == 422


def test_empty_file(client, mock_engine):
    response = upload(client, b"")

    assert response.status_code == 400
    mock_engine.assert_not_awaited()


def test_oversized_image(client, mock_engine):
    content = b"A" * (10 * 1024 * 1024 + 1)

    response = upload(client, content)

    assert response.status_code == 413
    mock_engine.assert_not_awaited()


def test_invalid_signature(client, mock_engine):
    response = upload(client, b"invalid image")

    assert response.status_code == 422
    mock_engine.assert_not_awaited()


def test_extension_mismatch(client, image_bytes, mock_engine):
    response = upload(client, image_bytes, "invoice.jpg")

    assert response.status_code == 422
    mock_engine.assert_not_awaited()


def test_long_filename(client, image_bytes):
    filename = "a" * 256 + ".png"

    response = upload(client, image_bytes, filename)

    assert response.status_code == 400


def test_filename_normalization(client, image_bytes, mock_engine):
    response = upload(client, image_bytes, "../invoice.png")

    assert response.status_code == 200
    assert response.json()["filename"] == "invoice.png"


def test_invalid_preprocessing(client, image_bytes):
    response = client.post(
        URL,
        files={"file": ("invoice.png", image_bytes, "image/png")},
        data={"preprocess": "invalid"},
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("timeout", 504),
        ("rejected", 403),
        ("failed", 422),
        ("awaiting_approval", 422),
    ],
)
def test_execution_errors(
    client,
    image_bytes,
    mock_engine,
    status,
    expected,
):
    mock_engine.return_value = make_result(status)

    response = upload(client, image_bytes)

    assert response.status_code == expected


def test_missing_output(client, image_bytes, mock_engine):
    result = make_result()
    result.output = None

    mock_engine.return_value = result

    response = upload(client, image_bytes)

    assert response.status_code == 422


def test_http_method(client):
    response = client.get(URL)

    assert response.status_code == 405


def test_response_content_type(client, image_bytes, mock_engine):
    response = upload(client, image_bytes)

    assert "application/json" in response.headers["content-type"]


def test_openapi_registration(client):
    paths = client.get("/openapi.json").json()["paths"]

    assert URL in paths
    assert FORMATS_URL in paths
    assert "post" in paths[URL]
    assert "get" in paths[FORMATS_URL]
