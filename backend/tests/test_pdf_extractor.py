"""NEXUS - PDF extraction automated tests."""

import asyncio
import base64

import pymupdf
import pytest
from pydantic import ValidationError

from app.tools.catalog import tool_registry
from app.tools.documents.pdf_extractor import (
    PDFExtractorInput,
    PDFExtractorOutput,
    PDFExtractorTool,
)
from app.tools.exceptions import ToolValidationError
from app.tools.executor import ToolExecutionEngine
from app.tools.schemas import ToolCall, ToolCategory


def encode(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def create_pdf(
    pages: int = 2,
    blank: bool = False,
    encrypted: bool = False,
) -> str:
    with pymupdf.open() as document:
        document.set_metadata(
            {
                "title": "NEXUS Test Report",
                "author": "NEXUS AI",
                "subject": "Financial Analysis",
            }
        )

        for index in range(pages):
            page = document.new_page()

            if not blank:
                page.insert_text(
                    (72, 72),
                    f"Page {index + 1}\n"
                    "Revenue AED 850000\n"
                    "Expenses AED 595000\n"
                    "Profit AED 255000",
                )

        if encrypted:
            raw = document.tobytes(
                encryption=pymupdf.PDF_ENCRYPT_AES_256,
                owner_pw="test-owner",
                user_pw="test-user",
            )
        else:
            raw = document.tobytes()

    return encode(raw)


@pytest.fixture
def tool():
    return PDFExtractorTool()


@pytest.fixture
def pdf_data():
    return create_pdf()


@pytest.fixture
def output(tool, pdf_data):
    return tool._extract(PDFExtractorInput(file_content=pdf_data))


def test_tool_name(tool):
    assert tool.definition.name == "pdf_extractor"


def test_tool_category(tool):
    assert tool.definition.category == ToolCategory.DOCUMENT


def test_read_only(tool):
    assert tool.definition.read_only is True


def test_approval_requirement(tool):
    assert tool.definition.requires_approval is False


def test_tool_enabled(tool):
    assert tool.definition.enabled is True


def test_input_schema(tool):
    assert tool.input_schema is PDFExtractorInput


def test_output_schema(tool):
    assert tool.output_schema is PDFExtractorOutput


def test_tool_registration():
    names = [item.name for item in tool_registry.list_tools()]
    assert "pdf_extractor" in names


def test_function_schema(tool):
    schema = tool.to_function_schema()
    assert schema["function"]["name"] == "pdf_extractor"


def test_default_metadata(pdf_data):
    data = PDFExtractorInput(file_content=pdf_data)
    assert data.include_metadata is True


def test_page_count(output):
    assert output["total_pages"] == 2


def test_word_count(output):
    assert output["total_words"] > 0


def test_character_count(output):
    assert output["total_characters"] > 0


def test_word_count_consistency(output):
    assert output["total_words"] == sum(page["word_count"] for page in output["pages"])


def test_character_count_consistency(output):
    assert output["total_characters"] == sum(
        len(page["text"]) for page in output["pages"]
    )


def test_metadata_title(output):
    assert output["metadata"]["title"] == "NEXUS Test Report"


def test_metadata_author(output):
    assert output["metadata"]["author"] == "NEXUS AI"


def test_metadata_subject(output):
    assert output["metadata"]["subject"] == "Financial Analysis"


def test_metadata_disabled(tool, pdf_data):
    result = tool._extract(
        PDFExtractorInput(
            file_content=pdf_data,
            include_metadata=False,
        )
    )

    assert result["metadata"] == {}


def test_revenue_extraction(output):
    assert "850000" in output["pages"][0]["text"]


def test_expenses_extraction(output):
    assert "595000" in output["pages"][0]["text"]


def test_profit_extraction(output):
    assert "255000" in output["pages"][0]["text"]


def test_page_numbering(output):
    assert [p["page_number"] for p in output["pages"]] == [1, 2]


def test_pages_with_text(output):
    assert output["pages_with_text"] == 2


def test_pages_without_text(output):
    assert output["pages_without_text"] == 0


def test_ocr_not_required(output):
    assert output["requires_ocr"] is False


def test_blank_pdf(tool):
    data = PDFExtractorInput(file_content=create_pdf(blank=True))

    result = tool._extract(data)

    assert result["requires_ocr"] is True
    assert result["total_words"] == 0
    assert result["pages_without_text"] == 2


@pytest.mark.parametrize("pages", [1, 3, 5, 10])
def test_multiple_pages(tool, pages):
    data = PDFExtractorInput(file_content=create_pdf(pages=pages))

    result = tool._extract(data)

    assert result["total_pages"] == pages
    assert len(result["pages"]) == pages


@pytest.mark.parametrize(
    "content",
    [
        "!!!invalid!!!",
        "%%%%",
        "not-base64",
        "@@@@",
    ],
)
def test_invalid_base64(tool, content):
    with pytest.raises(ToolValidationError):
        tool._decode(content)


@pytest.mark.parametrize(
    "raw",
    [
        b"Plain text document",
        b"<html>Invalid document</html>",
        b"PK\x03\x04",
        b"\x89PNG\r\n",
        b"Company,Revenue\nAlpha,100",
    ],
)
def test_invalid_signature(tool, raw):
    with pytest.raises(ToolValidationError):
        tool._decode(encode(raw))


def test_empty_input():
    with pytest.raises(ValidationError):
        PDFExtractorInput(file_content="")


def test_missing_input():
    with pytest.raises(ValidationError):
        PDFExtractorInput()


def test_extra_fields(pdf_data):
    with pytest.raises(ValidationError):
        PDFExtractorInput.model_validate(
            {
                "file_content": pdf_data,
                "unexpected": True,
            }
        )


def test_empty_decoded_content(tool):
    with pytest.raises(ToolValidationError):
        tool._decode("")


def test_corrupted_pdf(tool):
    data = PDFExtractorInput(file_content=encode(b"%PDF-1.7\ncorrupted"))

    with pytest.raises(ToolValidationError):
        tool._extract(data)


def test_encrypted_pdf(tool):
    data = PDFExtractorInput(file_content=create_pdf(encrypted=True))

    with pytest.raises(
        ToolValidationError,
        match="Password-protected",
    ):
        tool._extract(data)


def test_file_size_limit(tool, monkeypatch, pdf_data):
    monkeypatch.setattr(PDFExtractorTool, "MAX_FILE_SIZE", 10)

    with pytest.raises(ToolValidationError):
        tool._decode(pdf_data)


def test_page_limit(tool, monkeypatch, pdf_data):
    monkeypatch.setattr(PDFExtractorTool, "MAX_PAGES", 1)

    data = PDFExtractorInput(file_content=pdf_data)

    with pytest.raises(ToolValidationError):
        tool._extract(data)


def test_character_limit(tool, monkeypatch, pdf_data):
    monkeypatch.setattr(PDFExtractorTool, "MAX_CHARACTERS", 5)

    data = PDFExtractorInput(file_content=pdf_data)

    with pytest.raises(ToolValidationError):
        tool._extract(data)


def test_output_validation(output):
    validated = PDFExtractorOutput.model_validate(output)

    assert validated.total_pages == 2


def test_async_execution(tool, pdf_data):
    data = PDFExtractorInput(file_content=pdf_data)

    result = asyncio.run(tool.execute(data))

    assert result["total_pages"] == 2


def test_engine_execution(pdf_data):
    engine = ToolExecutionEngine(
        registry=tool_registry,
        allowed_tools=frozenset({"pdf_extractor"}),
    )

    request = ToolCall(
        tool_name="pdf_extractor",
        arguments={"file_content": pdf_data},
    )

    result = asyncio.run(engine.execute(request))

    assert result.status.value == "completed"
    assert result.output is not None
    assert result.output["total_pages"] == 2
    assert result.error_message is None
    assert result.latency_ms >= 0


def test_engine_rejects_unauthorized_tool(pdf_data):
    engine = ToolExecutionEngine(
        registry=tool_registry,
        allowed_tools=frozenset({"financial_calculator"}),
    )

    request = ToolCall(
        tool_name="pdf_extractor",
        arguments={"file_content": pdf_data},
    )

    result = asyncio.run(engine.execute(request))

    assert result.status.value == "rejected"
    assert result.output is None


def test_engine_invalid_document():
    engine = ToolExecutionEngine(
        registry=tool_registry,
        allowed_tools=frozenset({"pdf_extractor"}),
    )

    request = ToolCall(
        tool_name="pdf_extractor",
        arguments={
            "file_content": encode(b"Invalid document"),
        },
    )

    result = asyncio.run(engine.execute(request))

    assert result.status.value in {"failed", "rejected"}
    assert result.output is None
