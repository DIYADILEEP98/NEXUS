"""NEXUS - Vector embedding and retrieval tests."""

import asyncio
import math

import pytest
from pydantic import ValidationError

from app.rag.chunking.text_chunker import TextChunker
from app.rag.embeddings.base import (
    BaseEmbeddingProvider,
    EmbeddingResult,
    EmbeddingValidationError,
    VectorMath,
)
from app.rag.retrieval.similarity import (
    EmbeddedChunk,
    SearchResult,
    SimilaritySearch,
)
from app.rag.schemas import DocumentInput


def embedding(vector, model="test-model", provider="test-provider"):
    return EmbeddingResult(
        model=model,
        provider=provider,
        dimensions=len(vector),
        vector=vector,
        latency_ms=1.5,
    )


def make_document(source, text, vector):
    document = DocumentInput(
        source=source,
        text=text,
        metadata={"department": "Finance"},
    )

    chunk = TextChunker().split(document).chunks[0]

    return EmbeddedChunk(
        chunk=chunk,
        embedding=embedding(vector),
    )


@pytest.fixture
def documents():
    return [
        make_document(
            "finance.pdf",
            "Financial invoice approval policy.",
            [1, 0, 0],
        ),
        make_document(
            "audit.pdf",
            "Supplier invoice audit procedures.",
            [0.9, 0.2, 0.1],
        ),
        make_document(
            "sales.pdf",
            "Customer acquisition strategies.",
            [0, 1, 0],
        ),
        make_document(
            "human_resources.pdf",
            "Employee attendance policies.",
            [0, 0, 1],
        ),
    ]


@pytest.fixture
def query():
    return embedding([1, 0, 0])


@pytest.mark.parametrize(
    ("vector", "expected"),
    [
        ([3, 4], 5),
        ([0, 0], 0),
        ([1, 0], 1),
        ([-3, -4], 5),
        ([1, 2, 2], 3),
        ([6, 8], 10),
    ],
)
def test_vector_magnitude(vector, expected):
    assert VectorMath.magnitude(vector) == pytest.approx(expected)


@pytest.mark.parametrize(
    "vector",
    [
        [3, 4],
        [1, 2, 3],
        [-5, 2, 7],
        [100, 200],
        [0.001, 0.002],
    ],
)
def test_normalization(vector):
    normalized = VectorMath.normalize(vector)

    assert VectorMath.magnitude(normalized) == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        ([1, 0], [1, 0], 1),
        ([1, 0], [0, 1], 0),
        ([1, 0], [-1, 0], -1),
        ([3, 4], [6, 8], 1),
        ([1, 1], [1, 0], 0.70710678),
        ([1, 2, 3], [1, 2, 3], 1),
        ([1, 1], [-1, -1], -1),
    ],
)
def test_cosine_similarity(first, second, expected):
    result = VectorMath.cosine_similarity(first, second)

    assert result == pytest.approx(expected, abs=0.000001)


def test_similarity_symmetry():
    first = [1, 2, 3]
    second = [4, 5, 6]

    assert VectorMath.cosine_similarity(first, second) == pytest.approx(
        VectorMath.cosine_similarity(second, first)
    )


def test_empty_vector():
    with pytest.raises(EmbeddingValidationError):
        VectorMath.validate([])


def test_zero_vector():
    with pytest.raises(EmbeddingValidationError):
        VectorMath.normalize([0, 0, 0])


@pytest.mark.parametrize("value", [math.inf, -math.inf, math.nan])
def test_nonfinite_vectors(value):
    with pytest.raises(EmbeddingValidationError):
        VectorMath.validate([1, value, 3])


def test_dimension_mismatch():
    with pytest.raises(EmbeddingValidationError):
        VectorMath.cosine_similarity([1, 2], [1, 2, 3])


def test_embedding_dimensions():
    result = embedding([1, 2, 3])

    assert result.dimensions == 3


def test_embedding_latency():
    assert embedding([1, 2]).latency_ms >= 0


def test_invalid_embedding_dimensions():
    with pytest.raises(ValidationError):
        EmbeddingResult(
            model="test",
            provider="local",
            dimensions=5,
            vector=[1, 2],
            latency_ms=1,
        )


def test_empty_embedding():
    with pytest.raises(ValidationError):
        embedding([])


def test_zero_embedding():
    with pytest.raises(ValidationError):
        embedding([0, 0, 0])


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_invalid_embedding_values(value):
    with pytest.raises(ValidationError):
        embedding([1, value])


def test_negative_latency():
    with pytest.raises(ValidationError):
        EmbeddingResult(
            model="test",
            provider="local",
            dimensions=2,
            vector=[1, 2],
            latency_ms=-1,
        )


def test_embedding_serialization(query):
    restored = EmbeddingResult.model_validate_json(query.model_dump_json())

    assert restored == query


def test_search_results(query, documents):
    results = SimilaritySearch.search(query, documents)

    assert len(results) == 4
    assert all(isinstance(item, SearchResult) for item in results)


def test_best_match(query, documents):
    results = SimilaritySearch.search(query, documents)

    assert results[0].chunk.source == "finance.pdf"


def test_second_best_match(query, documents):
    results = SimilaritySearch.search(query, documents)

    assert results[1].chunk.source == "audit.pdf"


def test_exact_match_score(query, documents):
    results = SimilaritySearch.search(query, documents)

    assert results[0].similarity == pytest.approx(1.0)


def test_descending_similarity(query, documents):
    results = SimilaritySearch.search(query, documents)

    scores = [item.similarity for item in results]

    assert scores == sorted(scores, reverse=True)


def test_sequential_ranking(query, documents):
    results = SimilaritySearch.search(query, documents)

    assert [item.rank for item in results] == [1, 2, 3, 4]


@pytest.mark.parametrize("top_k", [1, 2, 3, 4, 5, 10, 100])
def test_top_k(query, documents, top_k):
    results = SimilaritySearch.search(
        query,
        documents,
        top_k=top_k,
    )

    assert len(results) == min(top_k, len(documents))


@pytest.mark.parametrize("top_k", [-10, -1, 0, 101, 1000])
def test_invalid_top_k(query, documents, top_k):
    with pytest.raises(ValueError):
        SimilaritySearch.search(query, documents, top_k=top_k)


def test_similarity_threshold(query, documents):
    results = SimilaritySearch.search(
        query,
        documents,
        minimum_similarity=0.9,
    )

    assert len(results) == 2
    assert all(item.similarity >= 0.9 for item in results)


def test_exact_threshold(query, documents):
    results = SimilaritySearch.search(
        query,
        documents,
        minimum_similarity=1.0,
    )

    assert len(results) == 1


@pytest.mark.parametrize(
    "threshold",
    [-2, -1.01, 1.01, 2, math.nan],
)
def test_invalid_threshold(query, documents, threshold):
    with pytest.raises(ValueError):
        SimilaritySearch.search(
            query,
            documents,
            minimum_similarity=threshold,
        )


def test_empty_document_collection(query):
    assert SimilaritySearch.search(query, []) == []


def test_incompatible_model(documents):
    query = embedding([1, 0, 0], model="different-model")

    with pytest.raises(EmbeddingValidationError):
        SimilaritySearch.search(query, documents)


def test_incompatible_provider(documents):
    query = embedding([1, 0, 0], provider="different-provider")

    with pytest.raises(EmbeddingValidationError):
        SimilaritySearch.search(query, documents)


def test_incompatible_dimensions(documents):
    query = embedding([1, 0])

    with pytest.raises(EmbeddingValidationError):
        SimilaritySearch.search(query, documents)


def test_metadata_preservation(query, documents):
    results = SimilaritySearch.search(query, documents)

    assert results[0].chunk.metadata["department"] == "Finance"


def test_deterministic_ranking(query, documents):
    first = SimilaritySearch.search(query, documents)

    second = SimilaritySearch.search(
        query,
        list(reversed(documents)),
    )

    assert first == second


def test_negative_similarity():
    query = embedding([1, 0])

    documents = [make_document("opposite.txt", "Opposite direction", [-1, 0])]

    assert SimilaritySearch.search(query, documents) == []


def test_negative_threshold():
    query = embedding([1, 0])

    documents = [make_document("opposite.txt", "Opposite direction", [-1, 0])]

    results = SimilaritySearch.search(
        query,
        documents,
        minimum_similarity=-1,
    )

    assert results[0].similarity == -1


class MockEmbeddingProvider(BaseEmbeddingProvider):
    async def embed(self, text: str) -> EmbeddingResult:
        return embedding([float(len(text)), 1.0])


def test_mock_embedding_provider():
    provider = MockEmbeddingProvider()

    result = asyncio.run(provider.embed("Finance"))

    assert result.dimensions == 2


def test_batch_embeddings():
    provider = MockEmbeddingProvider()

    results = asyncio.run(provider.embed_batch(["Finance", "Sales", "Audit"]))

    assert len(results) == 3
    assert results[0].vector == [7.0, 1.0]


def test_empty_embedding_batch():
    provider = MockEmbeddingProvider()

    with pytest.raises(EmbeddingValidationError):
        asyncio.run(provider.embed_batch([]))
