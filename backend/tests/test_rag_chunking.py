"""NEXUS - RAG document chunking tests."""

import hashlib
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.rag.chunking.text_chunker import TextChunker
from app.rag.schemas import (
    ChunkingConfig,
    ChunkingResult,
    DocumentChunk,
    DocumentInput,
)


@pytest.fixture
def document():
    return DocumentInput(
        source="financial_policy.pdf",
        text=(
            "Financial transactions require authorization. "
            "Supplier invoices require validation. "
            "Duplicate invoices must be investigated. "
            "Management must review financial risks.\n\n"
        )
        * 50,
        metadata={
            "department": "Finance",
            "classification": "Internal",
            "page_number": 1,
        },
    )


@pytest.fixture
def chunker():
    return TextChunker(
        ChunkingConfig(
            chunk_size=500,
            chunk_overlap=100,
        )
    )


@pytest.fixture
def result(chunker, document):
    return chunker.split(document)


def test_default_chunk_size():
    assert ChunkingConfig().chunk_size == 1000


def test_default_overlap():
    assert ChunkingConfig().chunk_overlap == 150


def test_default_max_chunks():
    assert ChunkingConfig().max_chunks == 5000


def test_default_chunker():
    assert TextChunker().config == ChunkingConfig()


def test_document_uuid(document):
    assert isinstance(document.document_id, UUID)


def test_result_type(result):
    assert isinstance(result, ChunkingResult)


def test_chunk_type(result):
    assert all(isinstance(chunk, DocumentChunk) for chunk in result.chunks)


def test_multiple_chunks(result):
    assert result.total_chunks > 1


def test_chunk_count(result):
    assert result.total_chunks == len(result.chunks)


def test_document_source(document, result):
    assert result.source == document.source


def test_document_identity(document, result):
    assert result.document_id == document.document_id


def test_character_count(document, result):
    assert result.total_characters == len(document.text)


def test_chunk_size_limit(result):
    for chunk in result.chunks:
        assert chunk.character_count <= 500


def test_nonempty_chunks(result):
    assert all(chunk.text.strip() for chunk in result.chunks)


def test_chunk_indexes(result):
    indexes = [chunk.chunk_index for chunk in result.chunks]

    assert indexes == list(range(result.total_chunks))


def test_unique_chunk_ids(result):
    ids = {chunk.chunk_id for chunk in result.chunks}

    assert len(ids) == result.total_chunks


def test_chunk_document_identity(document, result):
    for chunk in result.chunks:
        assert chunk.document_id == document.document_id


def test_source_preservation(document, result):
    for chunk in result.chunks:
        assert chunk.source == document.source


def test_metadata_preservation(document, result):
    for chunk in result.chunks:
        assert chunk.metadata == document.metadata


def test_metadata_independence(document, result):
    result.chunks[0].metadata["department"] = "Sales"

    assert document.metadata["department"] == "Finance"
    assert result.chunks[1].metadata["department"] == "Finance"


def test_nested_metadata_independence(chunker):
    document = DocumentInput(
        source="test.pdf",
        text="Financial report. " * 200,
        metadata={"tags": ["finance", "audit"]},
    )

    result = chunker.split(document)

    result.chunks[0].metadata["tags"].append("modified")

    assert "modified" not in document.metadata["tags"]
    assert "modified" not in result.chunks[1].metadata["tags"]


def test_character_integrity(document, result):
    for chunk in result.chunks:
        original = document.text[chunk.start_position : chunk.end_position]

        assert chunk.text == original


def test_character_length(result):
    for chunk in result.chunks:
        assert chunk.character_count == len(chunk.text)


def test_word_count(result):
    for chunk in result.chunks:
        assert chunk.word_count == len(chunk.text.split())


def test_position_integrity(result):
    for chunk in result.chunks:
        assert chunk.end_position - chunk.start_position == chunk.character_count


def test_first_chunk_position(result):
    assert result.chunks[0].start_position == 0


def test_last_chunk_position(document, result):
    assert result.chunks[-1].end_position == len(document.text)


def test_overlap_integrity(result):
    for previous, current in zip(
        result.chunks,
        result.chunks[1:],
        strict=False,
    ):
        assert previous.text[-100:] == current.text[:100]


def test_position_overlap(result):
    for previous, current in zip(
        result.chunks,
        result.chunks[1:],
        strict=False,
    ):
        assert previous.end_position - current.start_position == 100


def test_document_reconstruction(document, result):
    reconstructed = result.chunks[0].text

    for chunk in result.chunks[1:]:
        reconstructed += chunk.text[result.chunk_overlap :]

    assert reconstructed == document.text


def test_hash_integrity(result):
    for chunk in result.chunks:
        expected = hashlib.sha256(chunk.text.encode("utf-8")).hexdigest()

        assert chunk.content_hash == expected


def test_hash_length(result):
    assert all(len(chunk.content_hash) == 64 for chunk in result.chunks)


def test_deterministic_chunking(chunker, document):
    first = chunker.split(document)
    second = chunker.split(document)

    assert first == second


def test_different_document_ids(chunker):
    first = DocumentInput(
        source="a.pdf",
        text="Business intelligence",
    )

    second = DocumentInput(
        source="a.pdf",
        text="Business intelligence",
    )

    a = chunker.split(first)
    b = chunker.split(second)

    assert a.chunks[0].chunk_id != b.chunks[0].chunk_id
    assert a.chunks[0].content_hash == b.chunks[0].content_hash


def test_short_document(chunker):
    document = DocumentInput(
        source="short.txt",
        text="Short document.",
    )

    result = chunker.split(document)

    assert result.total_chunks == 1
    assert result.chunks[0].text == document.text


def test_exact_chunk_size(chunker):
    document = DocumentInput(
        source="exact.txt",
        text="A" * 500,
    )

    result = chunker.split(document)

    assert result.total_chunks == 1


def test_long_unbroken_text(chunker):
    document = DocumentInput(
        source="long.txt",
        text="A" * 5000,
    )

    result = chunker.split(document)

    assert result.total_chunks > 1
    assert result.chunks[-1].end_position == 5000


def test_zero_overlap():
    chunker = TextChunker(
        ChunkingConfig(
            chunk_size=200,
            chunk_overlap=0,
        )
    )

    document = DocumentInput(
        source="test.txt",
        text="A" * 1000,
    )

    result = chunker.split(document)

    assert result.total_chunks == 5

    reconstructed = "".join(chunk.text for chunk in result.chunks)

    assert reconstructed == document.text


@pytest.mark.parametrize(
    ("size", "overlap"),
    [
        (100, 0),
        (200, 20),
        (500, 50),
        (1000, 150),
        (2000, 250),
        (5000, 500),
        (10000, 1000),
    ],
)
def test_valid_configuration(size, overlap):
    config = ChunkingConfig(
        chunk_size=size,
        chunk_overlap=overlap,
    )

    assert config.chunk_size == size
    assert config.chunk_overlap == overlap


@pytest.mark.parametrize(
    ("size", "overlap"),
    [
        (0, 0),
        (50, 10),
        (99, 0),
        (10001, 100),
        (500, -1),
        (500, 500),
        (500, 600),
    ],
)
def test_invalid_configuration(size, overlap):
    with pytest.raises(ValidationError):
        ChunkingConfig(
            chunk_size=size,
            chunk_overlap=overlap,
        )


@pytest.mark.parametrize("value", ["", " ", "\n", "\t", "   "])
def test_blank_document(value):
    with pytest.raises(ValidationError):
        DocumentInput(source="test.pdf", text=value)


@pytest.mark.parametrize("value", ["", " ", "\n", "\t"])
def test_blank_source(value):
    with pytest.raises(ValidationError):
        DocumentInput(source=value, text="Valid document")


def test_document_size_limit():
    with pytest.raises(ValidationError):
        DocumentInput(
            source="large.txt",
            text="A" * 2000001,
        )


def test_source_length_limit():
    with pytest.raises(ValidationError):
        DocumentInput(
            source="A" * 501,
            text="Valid document",
        )


def test_maximum_chunk_limit():
    chunker = TextChunker(
        ChunkingConfig(
            chunk_size=100,
            chunk_overlap=10,
            max_chunks=2,
        )
    )

    document = DocumentInput(
        source="large.txt",
        text="A" * 1000,
    )

    with pytest.raises(ValueError, match="maximum chunk count"):
        chunker.split(document)


def test_unicode_document(chunker):
    text = (
        "Financial analysis UAE "
        "\u0627\u0644\u0625\u0645\u0627\u0631\u0627\u062a "
        "\u20ac \u00a3 \u20b9 "
    ) * 100

    document = DocumentInput(
        source="multilingual.pdf",
        text=text,
    )

    result = chunker.split(document)

    for chunk in result.chunks:
        assert chunk.text == text[chunk.start_position : chunk.end_position]


def test_configuration_immutable():
    config = ChunkingConfig()

    with pytest.raises(ValidationError):
        config.chunk_size = 200


def test_extra_fields_rejected():
    with pytest.raises(ValidationError):
        DocumentInput.model_validate(
            {
                "source": "test.pdf",
                "text": "Example",
                "unexpected": True,
            }
        )


def test_serialization(result):
    serialized = result.model_dump_json()
    restored = ChunkingResult.model_validate_json(serialized)

    assert restored == result
