"""NEXUS - Vector repository integration tests."""

from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.rag.chunking.text_chunker import TextChunker
from app.rag.embeddings.base import (
    EmbeddingResult,
    EmbeddingValidationError,
)
from app.rag.schemas import ChunkingConfig, DocumentInput
from app.repositories.knowledge import KnowledgeRepository


@pytest.fixture
def repository(db_session: Session):
    return KnowledgeRepository(db_session)


@pytest.fixture
def model():
    return f"test-{uuid4().hex[:12]}"


def embedding(model, values=None, dimensions=768):
    values = values or [1.0, 0.0, 0.0]

    return EmbeddingResult(
        model=model,
        provider="synthetic-test",
        dimensions=dimensions,
        vector=values + [0.0] * (dimensions - len(values)),
        latency_ms=1.0,
    )


def make_document(
    source="finance.pdf",
    text="Financial invoice approval policy.",
    department="Finance",
):
    return DocumentInput(
        source=source,
        text=text,
        metadata={"department": department},
    )


def store(
    repository,
    model,
    source="finance.pdf",
    text="Financial invoice approval policy.",
    department="Finance",
    vector=None,
):
    document = make_document(source, text, department)

    chunks = TextChunker().split(document)

    return repository.store_document(
        document=document,
        chunking=chunks,
        embeddings=[embedding(model, vector) for _ in chunks.chunks],
        document_type="pdf",
        department=department,
    )


@pytest.fixture
def populated(repository, model):
    samples = [
        (
            "finance.pdf",
            "Financial invoice approval.",
            "Finance",
            [1, 0, 0],
        ),
        (
            "audit.pdf",
            "Supplier invoice auditing.",
            "Finance",
            [0.9, 0.2, 0.1],
        ),
        (
            "sales.pdf",
            "Customer acquisition strategies.",
            "Sales",
            [0, 1, 0],
        ),
        (
            "hr.pdf",
            "Employee attendance policy.",
            "HR",
            [0, 0, 1],
        ),
    ]

    return [
        store(repository, model, source, text, department, vector)
        for source, text, department, vector in samples
    ]


def test_store_document(repository, model):
    saved = store(repository, model)

    assert saved.id is not None
    assert saved.source == "finance.pdf"


def test_document_status(repository, model):
    saved = store(repository, model)

    assert saved.status == "indexed"


def test_document_type(repository, model):
    saved = store(repository, model)

    assert saved.document_type == "pdf"


def test_document_department(repository, model):
    saved = store(repository, model)

    assert saved.department == "Finance"


def test_document_hash(repository, model):
    saved = store(repository, model)

    assert len(saved.content_hash) == 64


def test_document_count(repository, model):
    before = repository.count_documents()

    store(repository, model)

    assert repository.count_documents() == before + 1


def test_chunk_count(repository, model):
    before = repository.count_chunks()

    store(repository, model)

    assert repository.count_chunks() == before + 1


def test_retrieve_document(repository, model):
    saved = store(repository, model)
    document_id = saved.id

    repository.db.expunge_all()

    retrieved = repository.get_document(document_id)

    assert retrieved is not None
    assert retrieved.source == "finance.pdf"


def test_missing_document(repository):
    assert repository.get_document(uuid4()) is None


def test_missing_chunks(repository):
    assert repository.get_chunks(uuid4()) == []


def test_chunk_retrieval(repository, model):
    saved = store(repository, model)

    chunks = repository.get_chunks(saved.id)

    assert len(chunks) == 1
    assert chunks[0].document_id == saved.id


def test_embedding_dimensions(repository, model):
    saved = store(repository, model)
    document_id = saved.id

    repository.db.expunge_all()

    chunks = repository.get_chunks(document_id)

    assert len(chunks[0].embedding) == 768


def test_embedding_model(repository, model):
    saved = store(repository, model)

    chunks = repository.get_chunks(saved.id)

    assert chunks[0].embedding_model == model


def test_embedding_provider(repository, model):
    saved = store(repository, model)

    chunks = repository.get_chunks(saved.id)

    assert chunks[0].embedding_provider == "synthetic-test"


def test_metadata_persistence(repository, model):
    saved = store(repository, model)

    assert saved.document_metadata["department"] == "Finance"


def test_multiple_chunks(repository, model):
    saved = store(
        repository,
        model,
        text="Enterprise financial document. " * 200,
    )

    chunks = repository.get_chunks(saved.id)

    assert len(chunks) > 1
    assert saved.total_chunks == len(chunks)


def test_chunk_order(repository, model):
    saved = store(
        repository,
        model,
        text="Supplier financial auditing. " * 200,
    )

    chunks = repository.get_chunks(saved.id)

    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))


def test_document_listing(repository, populated):
    records = repository.list_documents(limit=4)

    assert len(records) == 4


@pytest.mark.parametrize(
    ("offset", "limit"),
    [
        (-1, 10),
        (0, 0),
        (0, -1),
        (0, 101),
    ],
)
def test_invalid_pagination(repository, offset, limit):
    with pytest.raises(ValueError):
        repository.list_documents(offset, limit)


def test_best_semantic_match(repository, model, populated):
    results = repository.search(embedding(model), top_k=2)

    assert len(results) == 2
    assert results[0].chunk.source == "finance.pdf"
    assert results[1].chunk.source == "audit.pdf"


def test_exact_similarity(repository, model, populated):
    results = repository.search(embedding(model))

    assert results[0].similarity == pytest.approx(1.0)


def test_similarity_order(repository, model, populated):
    results = repository.search(embedding(model))

    scores = [item.similarity for item in results]

    assert scores == sorted(scores, reverse=True)


def test_rank_order(repository, model, populated):
    results = repository.search(embedding(model))

    assert [item.rank for item in results] == list(range(1, len(results) + 1))


@pytest.mark.parametrize("top_k", [1, 2, 3, 4, 5, 10])
def test_top_k(repository, model, populated, top_k):
    results = repository.search(
        embedding(model),
        top_k=top_k,
    )

    assert len(results) == min(4, top_k)


@pytest.mark.parametrize("top_k", [-1, 0, 101, 1000])
def test_invalid_top_k(repository, model, top_k):
    with pytest.raises(ValueError):
        repository.search(embedding(model), top_k=top_k)


@pytest.mark.parametrize("threshold", [-2, -1.1, 1.1, 2])
def test_invalid_threshold(repository, model, threshold):
    with pytest.raises(ValueError):
        repository.search(
            embedding(model),
            minimum_similarity=threshold,
        )


def test_similarity_threshold(repository, model, populated):
    results = repository.search(
        embedding(model),
        minimum_similarity=0.9,
    )

    assert len(results) == 2
    assert all(item.similarity >= 0.9 for item in results)


def test_department_filter(repository, model, populated):
    results = repository.search(
        embedding(model, [0, 1, 0]),
        department="Sales",
    )

    assert len(results) == 1
    assert results[0].chunk.source == "sales.pdf"


def test_unknown_department(repository, model, populated):
    results = repository.search(
        embedding(model),
        department="UnknownDepartment",
    )

    assert results == []


def test_model_isolation(repository, model, populated):
    results = repository.search(embedding(f"{model}-different"))

    assert results == []


def test_provider_isolation(repository, model, populated):
    query = embedding(model)
    query.provider = "different-provider"

    assert repository.search(query) == []


def test_duplicate_document(repository, model):
    document = make_document()
    chunks = TextChunker().split(document)

    repository.store_document(
        document,
        chunks,
        [embedding(model)],
    )

    with pytest.raises(ValueError, match="already exists"):
        repository.store_document(
            document,
            chunks,
            [embedding(model)],
        )


def test_missing_embeddings(repository):
    document = make_document()
    chunks = TextChunker().split(document)

    with pytest.raises(ValueError, match="counts differ"):
        repository.store_document(document, chunks, [])


def test_wrong_document_identity(repository, model):
    first = make_document()
    second = make_document()

    chunks = TextChunker().split(first)

    with pytest.raises(ValueError, match="identity"):
        repository.store_document(
            second,
            chunks,
            [embedding(model)],
        )


def test_wrong_chunk_count(repository, model):
    document = make_document()
    chunks = TextChunker().split(document)

    chunks.total_chunks = 99

    with pytest.raises(ValueError, match="chunk count"):
        repository.store_document(
            document,
            chunks,
            [embedding(model)],
        )


def test_wrong_character_count(repository, model):
    document = make_document()
    chunks = TextChunker().split(document)

    chunks.total_characters = 999

    with pytest.raises(ValueError, match="character count"):
        repository.store_document(
            document,
            chunks,
            [embedding(model)],
        )


def test_modified_chunk_text(repository, model):
    document = make_document()
    chunks = TextChunker().split(document)

    chunks.chunks[0].text = "Modified content"

    with pytest.raises(ValueError, match="content mismatch"):
        repository.store_document(
            document,
            chunks,
            [embedding(model)],
        )


def test_invalid_chunk_hash(repository, model):
    document = make_document()
    chunks = TextChunker().split(document)

    chunks.chunks[0].content_hash = "0" * 64

    with pytest.raises(ValueError, match="integrity"):
        repository.store_document(
            document,
            chunks,
            [embedding(model)],
        )


def test_invalid_chunk_order(repository, model):
    document = make_document()
    chunks = TextChunker().split(document)

    chunks.chunks[0].chunk_index = 7

    with pytest.raises(ValueError, match="ordering"):
        repository.store_document(
            document,
            chunks,
            [embedding(model)],
        )


@pytest.mark.parametrize("dimensions", [3, 128, 384, 512, 1024, 1536])
def test_wrong_dimensions(repository, model, dimensions):
    with pytest.raises(EmbeddingValidationError):
        repository.validate_embedding(embedding(model, dimensions=dimensions))


def test_mixed_embedding_models(repository, model):
    document = make_document(text="Financial document processing. " * 100)

    chunks = TextChunker(
        ChunkingConfig(
            chunk_size=500,
            chunk_overlap=50,
        )
    ).split(document)

    embeddings = [embedding(model) for _ in chunks.chunks]

    embeddings[-1] = embedding("different-model")

    with pytest.raises(EmbeddingValidationError):
        repository.store_document(
            document,
            chunks,
            embeddings,
        )


def test_empty_search(repository, model):
    assert repository.search(embedding(model)) == []
