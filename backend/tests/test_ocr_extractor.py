"""NEXUS - OCR extraction automated tests."""

import asyncio
import base64
import io
from unittest.mock import patch

import pytest
from PIL import Image
from pydantic import ValidationError

from app.tools.catalog import tool_registry
from app.tools.documents import ocr_extractor
from app.tools.documents.ocr_extractor import (
    OCRExtractorInput,
    OCRExtractorOutput,
    OCRExtractorTool,
)
from app.tools.exceptions import ToolValidationError
from app.tools.executor import ToolExecutionEngine
from app.tools.schemas import ToolCall, ToolCategory


def encode(raw):
    return base64.b64encode(raw).decode("ascii")


def make_image(image_format="PNG", size=(500, 300)):
    with Image.new("RGB", size, "white") as image:
        buffer = io.BytesIO()
        image.save(buffer, format=image_format)
        return encode(buffer.getvalue())


def mock_result():
    return {
        "text": ["NEXUS", "Invoice", "Total", "10500"],
        "conf": [98, 96, 94, 92],
        "block_num": [1, 1, 1, 1],
        "par_num": [1, 1, 1, 1],
        "line_num": [1, 1, 2, 2],
    }


@pytest.fixture
def tool():
    return OCRExtractorTool()


@pytest.fixture
def image_data():
    return make_image()


@pytest.fixture
def mock_ocr(monkeypatch):
    monkeypatch.setattr(
        ocr_extractor.shutil,
        "which",
        lambda _: "tesseract",
    )

    with patch(
        "app.tools.documents.ocr_extractor.pytesseract.image_to_data",
        return_value=mock_result(),
    ) as mocked:
        yield mocked


@pytest.fixture
def output(tool, image_data, mock_ocr):
    return tool._extract(OCRExtractorInput(file_content=image_data))


def test_tool_name(tool):
    assert tool.definition.name == "ocr_extractor"


def test_tool_category(tool):
    assert tool.definition.category == ToolCategory.DOCUMENT


def test_read_only(tool):
    assert tool.definition.read_only is True


def test_approval(tool):
    assert tool.definition.requires_approval is False


def test_enabled(tool):
    assert tool.definition.enabled is True


def test_timeout(tool):
    assert tool.definition.timeout_seconds == 60


def test_input_schema(tool):
    assert tool.input_schema is OCRExtractorInput


def test_output_schema(tool):
    assert tool.output_schema is OCRExtractorOutput


def test_registration():
    names = [item.name for item in tool_registry.list_tools()]
    assert "ocr_extractor" in names


def test_function_schema(tool):
    schema = tool.to_function_schema()
    assert schema["function"]["name"] == "ocr_extractor"


def test_default_preprocessing(image_data):
    data = OCRExtractorInput(file_content=image_data)
    assert data.preprocess is True


def test_text_extraction(output):
    assert "NEXUS" in output["text"]
    assert "10500" in output["text"]


def test_line_preservation(output):
    assert output["text"] == "NEXUS Invoice\nTotal 10500"


def test_word_count(output):
    assert output["total_words"] == 4


def test_character_count(output):
    assert output["total_characters"] == len(output["text"])


def test_average_confidence(output):
    assert output["average_confidence"] == 95.0


def test_low_confidence_count(output):
    assert output["low_confidence_words"] == 0


def test_review_not_required(output):
    assert output["requires_review"] is False


def test_image_dimensions(output):
    assert output["image_width"] == 500
    assert output["image_height"] == 300


def test_image_format(output):
    assert output["image_format"] == "PNG"


def test_language(output):
    assert output["language"] == "eng"


def test_preprocessing_applied(output):
    assert output["preprocessing_applied"] is True


def test_preprocessing_disabled(tool, image_data, mock_ocr):
    data = OCRExtractorInput(
        file_content=image_data,
        preprocess=False,
    )

    result = tool._extract(data)

    assert result["preprocessing_applied"] is False


@pytest.mark.parametrize("image_format", ["PNG", "JPEG", "TIFF"])
def test_supported_formats(tool, mock_ocr, image_format):
    data = OCRExtractorInput(file_content=make_image(image_format))

    result = tool._extract(data)

    assert result["image_format"] == image_format


@pytest.mark.parametrize("image_format", ["BMP", "GIF"])
def test_unsupported_formats(tool, mock_ocr, image_format):
    data = OCRExtractorInput(file_content=make_image(image_format))

    with pytest.raises(ToolValidationError):
        tool._extract(data)


@pytest.mark.parametrize(
    "content",
    ["!!!", "%%%%", "invalid-base64", "@@@@", "###"],
)
def test_invalid_base64(tool, content):
    with pytest.raises(ToolValidationError):
        tool._decode(content)


def test_empty_base64(tool):
    with pytest.raises(ToolValidationError):
        tool._decode("")


def test_empty_input():
    with pytest.raises(ValidationError):
        OCRExtractorInput(file_content="")


def test_missing_input():
    with pytest.raises(ValidationError):
        OCRExtractorInput.model_validate({})


def test_extra_fields(image_data):
    with pytest.raises(ValidationError):
        OCRExtractorInput.model_validate(
            {
                "file_content": image_data,
                "unexpected": True,
            }
        )


@pytest.mark.parametrize(
    "raw",
    [
        b"Invalid image",
        b"%PDF-1.7",
        b"Company,Revenue",
        b"<html>Example</html>",
    ],
)
def test_corrupted_images(tool, mock_ocr, raw):
    data = OCRExtractorInput(file_content=encode(raw))

    with pytest.raises(ToolValidationError):
        tool._extract(data)


def test_file_size_limit(tool, monkeypatch, image_data):
    monkeypatch.setattr(OCRExtractorTool, "MAX_FILE_SIZE", 10)

    with pytest.raises(ToolValidationError):
        tool._decode(image_data)


def test_pixel_limit(tool, monkeypatch, image_data, mock_ocr):
    monkeypatch.setattr(OCRExtractorTool, "MAX_PIXELS", 100)

    data = OCRExtractorInput(file_content=image_data)

    with pytest.raises(ToolValidationError):
        tool._extract(data)


def test_character_limit(tool, monkeypatch, image_data, mock_ocr):
    monkeypatch.setattr(OCRExtractorTool, "MAX_CHARACTERS", 5)

    data = OCRExtractorInput(file_content=image_data)

    with pytest.raises(ToolValidationError):
        tool._extract(data)


def test_low_confidence(tool, image_data, mock_ocr):
    result = mock_result()
    result["conf"] = [98, 96, 94, 45]

    mock_ocr.return_value = result

    output = tool._extract(OCRExtractorInput(file_content=image_data))

    assert output["requires_review"] is True
    assert output["low_confidence_words"] == 1


def test_empty_recognition(tool, image_data, mock_ocr):
    mock_ocr.return_value = {
        "text": [],
        "conf": [],
        "block_num": [],
        "par_num": [],
        "line_num": [],
    }

    output = tool._extract(OCRExtractorInput(file_content=image_data))

    assert output["text"] == ""
    assert output["total_words"] == 0
    assert output["average_confidence"] == 0.0
    assert output["requires_review"] is True


def test_ignore_blank_words(tool, image_data, mock_ocr):
    result = mock_result()
    result["text"] = ["NEXUS", " ", "Total", "10500"]

    mock_ocr.return_value = result

    output = tool._extract(OCRExtractorInput(file_content=image_data))

    assert output["total_words"] == 3


def test_invalid_confidence(tool, image_data, mock_ocr):
    result = mock_result()
    result["conf"] = [-1, 96, 101, 92]

    mock_ocr.return_value = result

    output = tool._extract(OCRExtractorInput(file_content=image_data))

    assert output["total_words"] == 2


@pytest.mark.parametrize(
    "error",
    [
        RuntimeError("OCR timeout"),
        OSError("OCR unavailable"),
        ValueError("Invalid image"),
    ],
)
def test_ocr_failure(tool, image_data, mock_ocr, error):
    mock_ocr.side_effect = error

    with pytest.raises(ToolValidationError):
        tool._extract(OCRExtractorInput(file_content=image_data))


def test_tesseract_unavailable(tool, image_data, monkeypatch, tmp_path):
    monkeypatch.setattr(
        ocr_extractor,
        "TESSERACT_PATH",
        tmp_path / "missing.exe",
    )

    monkeypatch.setattr(
        ocr_extractor.shutil,
        "which",
        lambda _: None,
    )

    with pytest.raises(ToolValidationError, match="unavailable"):
        tool._extract(OCRExtractorInput(file_content=image_data))


def test_output_validation(output):
    validated = OCRExtractorOutput.model_validate(output)

    assert validated.total_words == 4


def test_async_execution(tool, image_data, mock_ocr):
    data = OCRExtractorInput(file_content=image_data)

    result = asyncio.run(tool.execute(data))

    assert result["total_words"] == 4


def test_engine_execution(image_data, mock_ocr):
    engine = ToolExecutionEngine(
        registry=tool_registry,
        allowed_tools=frozenset({"ocr_extractor"}),
    )

    request = ToolCall(
        tool_name="ocr_extractor",
        arguments={"file_content": image_data},
    )

    result = asyncio.run(engine.execute(request))

    assert result.status.value == "completed"
    assert result.output is not None
    assert result.output["total_words"] == 4
    assert result.error_message is None


def test_unauthorized_execution(image_data):
    engine = ToolExecutionEngine(
        registry=tool_registry,
        allowed_tools=frozenset({"financial_calculator"}),
    )

    request = ToolCall(
        tool_name="ocr_extractor",
        arguments={"file_content": image_data},
    )

    result = asyncio.run(engine.execute(request))

    assert result.status.value == "rejected"
    assert result.output is None
