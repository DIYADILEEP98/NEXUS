"""NEXUS - Document text chunking engine."""

import hashlib
from copy import deepcopy
from uuid import uuid5

from app.rag.schemas import (
    ChunkingConfig,
    ChunkingResult,
    DocumentChunk,
    DocumentInput,
)


class TextChunker:
    """Split documents into overlapping searchable chunks."""

    SEPARATORS = (
        "\n\n",
        "\n",
        ". ",
        "? ",
        "! ",
        "; ",
        ", ",
        " ",
    )

    def __init__(
        self,
        config: ChunkingConfig | None = None,
    ):
        self.config = config or ChunkingConfig()

    @staticmethod
    def content_hash(text: str) -> str:
        """Generate a deterministic SHA-256 content hash."""

        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def find_boundary(
        self,
        text: str,
        start: int,
        end: int,
    ) -> int:
        """Prefer natural sentence and paragraph boundaries."""

        if end >= len(text):
            return len(text)

        minimum = start + max(
            self.config.chunk_size // 2,
            self.config.chunk_overlap + 1,
        )

        for separator in self.SEPARATORS:
            position = text.rfind(
                separator,
                minimum,
                end,
            )

            if position != -1:
                return position + len(separator)

        return end

    def split(self, document: DocumentInput) -> ChunkingResult:
        """Create overlapping chunks with source positions."""

        text = document.text
        chunks = []

        metadata = deepcopy(document.metadata)
        lengths = metadata.pop("pdf_page_lengths", None)

        page_ranges = []

        if lengths is not None:
            position = 0

            for number, value in enumerate(lengths.split(","), 1):
                length = int(value)

                if length <= 0:
                    raise ValueError("Invalid PDF page length.")

                page_end = position + length

                page_ranges.append((number, position, page_end))

                position = page_end + 2

            if position - 2 != len(text):
                raise ValueError("PDF page mapping mismatch.")

            for _, _, boundary in page_ranges[:-1]:
                if text[boundary : boundary + 2] != "\n\n":
                    raise ValueError("Invalid PDF page boundary.")

        else:
            page_ranges.append((None, 0, len(text)))

        page_index = 0

        start = 0

        while start < len(text):
            if len(chunks) >= self.config.max_chunks:
                raise ValueError("Document exceeds maximum chunk count.")

            page_number, _, page_end = page_ranges[page_index]

            proposed_end = min(
                start + self.config.chunk_size,
                page_end,
            )

            if proposed_end == page_end:
                end = page_end
            else:
                end = self.find_boundary(
                    text,
                    start,
                    proposed_end,
                )

            chunk_metadata = deepcopy(metadata)

            if page_number is not None:
                chunk_metadata["page_number"] = page_number

            content = text[start:end]

            if content.strip():
                digest = self.content_hash(content)

                chunk_id = uuid5(
                    document.document_id,
                    f"{start}:{end}:{digest}",
                )

                chunk = DocumentChunk(
                    chunk_id=chunk_id,
                    document_id=document.document_id,
                    source=document.source,
                    chunk_index=len(chunks),
                    text=content,
                    start_position=start,
                    end_position=end,
                    character_count=len(content),
                    word_count=len(content.split()),
                    content_hash=digest,
                    metadata=chunk_metadata,
                )

                chunks.append(chunk)

            if end >= len(text):
                break

            if end == page_end:
                page_index += 1
                start = page_ranges[page_index][1]
                continue

            next_start = end - self.config.chunk_overlap

            if next_start <= start:
                raise ValueError("Chunking failed to advance.")

            start = next_start

        return ChunkingResult(
            document_id=document.document_id,
            source=document.source,
            total_characters=len(text),
            total_chunks=len(chunks),
            chunk_size=self.config.chunk_size,
            chunk_overlap=self.config.chunk_overlap,
            chunks=chunks,
        )
