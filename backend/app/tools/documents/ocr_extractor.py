"""NEXUS - Optical character recognition tool."""

import asyncio
import base64
import binascii
import io
import shutil
from pathlib import Path
from typing import Any

import pytesseract
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field

from app.tools.base import BaseTool
from app.tools.exceptions import ToolValidationError
from app.tools.schemas import (
    ToolCategory,
    ToolDefinition,
    ToolRiskLevel,
)

TESSERACT_PATH = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")

if TESSERACT_PATH.is_file():
    pytesseract.pytesseract.tesseract_cmd = str(TESSERACT_PATH)


class OCRExtractorInput(BaseModel):
    """Validated OCR input."""

    model_config = ConfigDict(extra="forbid")

    file_content: str = Field(
        min_length=1,
        max_length=14_000_000,
    )

    preprocess: bool = True


class OCRExtractorOutput(BaseModel):
    """Structured OCR extraction result."""

    text: str
    total_words: int
    total_characters: int
    average_confidence: float
    low_confidence_words: int
    requires_review: bool
    image_width: int
    image_height: int
    image_format: str
    preprocessing_applied: bool
    language: str


class OCRExtractorTool(BaseTool):
    """Extract text from business document images."""

    MAX_FILE_SIZE = 10 * 1024 * 1024
    MAX_PIXELS = 12_000_000
    MAX_CHARACTERS = 200_000
    CONFIDENCE_THRESHOLD = 80.0

    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="ocr_extractor",
            description=(
                "Extract text and confidence scores from "
                "invoice and business document images."
            ),
            category=ToolCategory.DOCUMENT,
            risk_level=ToolRiskLevel.LOW,
            read_only=True,
            requires_approval=False,
            timeout_seconds=60,
        )

    @property
    def input_schema(self) -> type[BaseModel]:
        return OCRExtractorInput

    @property
    def output_schema(self) -> type[BaseModel]:
        return OCRExtractorOutput

    @classmethod
    def _decode(cls, content: str) -> bytes:
        """Decode Base64 image content."""

        try:
            raw = base64.b64decode(content, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise ToolValidationError("Invalid Base64 image.") from exc

        if not raw:
            raise ToolValidationError("Empty image.")

        if len(raw) > cls.MAX_FILE_SIZE:
            raise ToolValidationError("Image exceeds the 10 MB limit.")

        return raw

    @staticmethod
    def _preprocess(image: Image.Image) -> Image.Image:
        """Improve image contrast and readability."""

        corrected = ImageOps.exif_transpose(image)
        grayscale = ImageOps.grayscale(corrected)

        return ImageOps.autocontrast(grayscale)

    @classmethod
    def _extract(
        cls,
        data: OCRExtractorInput,
    ) -> dict[str, Any]:
        """Extract text and calculate confidence metrics."""

        raw = cls._decode(data.file_content)

        if not TESSERACT_PATH.is_file() and not shutil.which("tesseract"):
            raise ToolValidationError("Tesseract OCR is unavailable.")

        try:
            with Image.open(io.BytesIO(raw)) as image:
                image_format = image.format or "UNKNOWN"

                if image_format not in {"PNG", "JPEG", "TIFF"}:
                    raise ToolValidationError("Unsupported image format.")

                width, height = image.size

                if width * height > cls.MAX_PIXELS:
                    raise ToolValidationError("Image exceeds pixel limit.")

                if getattr(image, "n_frames", 1) != 1:
                    raise ToolValidationError("Multi-frame images are unsupported.")

                image.load()

                processed = (
                    cls._preprocess(image) if data.preprocess else image.convert("RGB")
                )

                with processed:
                    result = pytesseract.image_to_data(
                        processed,
                        lang="eng",
                        config="--psm 6",
                        output_type=pytesseract.Output.DICT,
                        timeout=30,
                    )

        except ToolValidationError:
            raise

        except (
            UnidentifiedImageError,
            Image.DecompressionBombError,
            OSError,
            RuntimeError,
            ValueError,
        ) as exc:
            raise ToolValidationError("Unable to process OCR image.") from exc

        lines: dict[tuple[int, int, int], list[str]] = {}
        confidences = []

        for index, value in enumerate(result["text"]):
            word = value.strip()

            if not word:
                continue

            confidence = float(result["conf"][index])

            if not 0 <= confidence <= 100:
                continue

            line_key = (
                result["block_num"][index],
                result["par_num"][index],
                result["line_num"][index],
            )

            lines.setdefault(line_key, []).append(word)
            confidences.append(confidence)

        text = "\n".join(" ".join(words) for words in lines.values())

        if len(text) > cls.MAX_CHARACTERS:
            raise ToolValidationError("Extracted text exceeds character limit.")

        average_confidence = (
            round(sum(confidences) / len(confidences), 2) if confidences else 0.0
        )

        low_confidence_words = sum(
            confidence < cls.CONFIDENCE_THRESHOLD for confidence in confidences
        )

        return {
            "text": text,
            "total_words": len(confidences),
            "total_characters": len(text),
            "average_confidence": average_confidence,
            "low_confidence_words": low_confidence_words,
            "requires_review": (
                not text
                or average_confidence < cls.CONFIDENCE_THRESHOLD
                or low_confidence_words > 0
            ),
            "image_width": width,
            "image_height": height,
            "image_format": image_format,
            "preprocessing_applied": data.preprocess,
            "language": "eng",
        }

    async def execute(
        self,
        arguments: BaseModel,
    ) -> dict[str, Any]:
        """Execute OCR without blocking the event loop."""

        data = OCRExtractorInput.model_validate(arguments.model_dump())

        return await asyncio.to_thread(self._extract, data)
