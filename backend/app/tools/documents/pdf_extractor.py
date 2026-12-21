"""NEXUS - PDF document extraction tool."""

import base64
import binascii
from typing import Any

import pymupdf
from pydantic import BaseModel, ConfigDict, Field

from app.tools.base import BaseTool
from app.tools.exceptions import ToolValidationError
from app.tools.schemas import (
    ToolCategory,
    ToolDefinition,
    ToolRiskLevel,
)


class PDFExtractorInput(BaseModel):
    """Validated PDF input."""

    model_config = ConfigDict(extra="forbid")

    file_content: str = Field(
        min_length=1,
        max_length=14_000_000,
    )

    include_metadata: bool = True


class PDFPage(BaseModel):
    """Individual PDF page."""

    page_number: int
    text: str
    word_count: int
    character_count: int
    has_text: bool


class PDFExtractorOutput(BaseModel):
    """Structured PDF extraction result."""

    total_pages: int
    total_words: int
    total_characters: int
    pages_with_text: int
    pages_without_text: int
    requires_ocr: bool
    metadata: dict[str, str]
    pages: list[PDFPage]


class PDFExtractorTool(BaseTool):
    """Extract text and metadata from PDF documents."""

    MAX_FILE_SIZE = 10 * 1024 * 1024
    MAX_PAGES = 100
    MAX_CHARACTERS = 500_000

    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="pdf_extractor",
            description=(
                "Extract text, page statistics and metadata "
                "from PDF business documents."
            ),
            category=ToolCategory.DOCUMENT,
            risk_level=ToolRiskLevel.LOW,
            read_only=True,
            requires_approval=False,
            timeout_seconds=30,
        )

    @property
    def input_schema(self) -> type[BaseModel]:
        return PDFExtractorInput

    @property
    def output_schema(self) -> type[BaseModel]:
        return PDFExtractorOutput

    @classmethod
    def _decode(cls, content: str) -> bytes:
        """Decode and validate PDF bytes."""

        try:
            raw = base64.b64decode(content, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise ToolValidationError("Invalid Base64 content.") from exc

        if not raw:
            raise ToolValidationError("Empty PDF document.")

        if len(raw) > cls.MAX_FILE_SIZE:
            raise ToolValidationError("PDF exceeds the 10 MB limit.")

        if not raw.startswith(b"%PDF-"):
            raise ToolValidationError("Invalid PDF signature.")

        return raw

    @classmethod
    def _extract(
        cls,
        data: PDFExtractorInput,
    ) -> dict[str, Any]:
        """Extract bounded document content."""

        raw = cls._decode(data.file_content)

        try:
            with pymupdf.open(
                stream=raw,
                filetype="pdf",
            ) as document:
                if not document.is_pdf:
                    raise ToolValidationError("Unsupported document format.")

                if document.needs_pass:
                    raise ToolValidationError(
                        "Password-protected PDFs are unsupported."
                    )

                if document.page_count < 1:
                    raise ToolValidationError("PDF contains no pages.")

                if document.page_count > cls.MAX_PAGES:
                    raise ToolValidationError("PDF exceeds the page limit.")

                metadata = {}

                if data.include_metadata:
                    source = document.metadata or {}

                    for key in (
                        "title",
                        "author",
                        "subject",
                        "keywords",
                        "creator",
                        "producer",
                        "creationDate",
                        "modDate",
                    ):
                        value = source.get(key)

                        if isinstance(value, str) and value.strip():
                            metadata[key] = value.strip()[:1000]

                pages = []
                total_words = 0
                total_characters = 0
                pages_with_text = 0

                for index, page in enumerate(document, start=1):
                    text = page.get_text(
                        "text",
                        sort=True,
                    ).strip()

                    character_count = len(text)
                    word_count = len(text.split())

                    total_characters += character_count
                    total_words += word_count

                    if total_characters > cls.MAX_CHARACTERS:
                        raise ToolValidationError(
                            "Extracted text exceeds the character limit."
                        )

                    if text:
                        pages_with_text += 1

                    pages.append(
                        {
                            "page_number": index,
                            "text": text,
                            "word_count": word_count,
                            "character_count": character_count,
                            "has_text": bool(text),
                        }
                    )

                pages_without_text = document.page_count - pages_with_text

                return {
                    "total_pages": document.page_count,
                    "total_words": total_words,
                    "total_characters": total_characters,
                    "pages_with_text": pages_with_text,
                    "pages_without_text": pages_without_text,
                    "requires_ocr": pages_without_text > 0,
                    "metadata": metadata,
                    "pages": pages,
                }

        except ToolValidationError:
            raise

        except (RuntimeError, ValueError, pymupdf.FileDataError) as exc:
            raise ToolValidationError("Unable to process PDF document.") from exc

    async def execute(
        self,
        arguments: BaseModel,
    ) -> dict[str, Any]:
        """Execute PDF extraction."""

        data = PDFExtractorInput.model_validate(arguments.model_dump())

        return self._extract(data)
