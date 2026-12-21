"""NEXUS - Semantic knowledge API tests."""

from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.main import app
from app.rag.embeddings.base import EmbeddingError, EmbeddingResult
from app.rag.retrieval.similarity import SearchResult
from app.rag.schemas import DocumentChunk

URL = "/api/v1/knowledge"


@pytest.fixture
def client(
    _business_identity,
):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def embedding():
    return EmbeddingResult(
        model="nomic-embed-text",
        provider="ollama",
        dimensions=768,
        vector=[1.0] + [0.0] * 767,
        latency_ms=15.5,
    )


@pytest.fixture
def mock_provider(embedding):
    with patch(
        "app.api.v1.knowledge.OllamaEmbeddingProvider.embed_query",
        new_callable=AsyncMock,
        return_value=embedding,
    ) as mocked:
        yield mocked


@pytest.fixture
def mock_search():
    content = "Supplier invoices require financial approval."

    chunk = DocumentChunk(
        chunk_id=uuid4(),
        document_id=uuid4(),
        source="finance_policy.txt",
        chunk_index=0,
        text=content,
        start_position=0,
        end_position=len(content),
        character_count=len(content),
        word_count=len(content.split()),
        content_hash="a" * 64,
        metadata={
            "department": "Finance",
            "page_number": 1,
        },
    )

    result = SearchResult(
        rank=1,
        similarity=0.925,
        chunk=chunk,
    )

    with patch(
        "app.api.v1.knowledge.KnowledgeRepository.search",
        return_value=[result],
    ) as mocked:
        yield mocked


@pytest.fixture
def response(client, mock_provider, mock_search):
    return client.post(
        f"{URL}/search",
        json={"query": "Who approves invoices?"},
    )


def test_search_status(response):
    assert response.status_code == 200


def test_search_query(response):
    assert response.json()["query"] == "Who approves invoices?"


def test_total_results(response):
    assert response.json()["total_results"] == 1


def test_embedding_model(response):
    assert response.json()["embedding_model"] == "nomic-embed-text"


def test_embedding_dimensions(response):
    assert response.json()["dimensions"] == 768


def test_embedding_latency(response):
    assert response.json()["embedding_latency_ms"] >= 0


def test_source_citation(response):
    result = response.json()["results"][0]

    assert result["source"] == "finance_policy.txt"
    assert result["document_id"]
    assert result["chunk_id"]


def test_similarity_score(response):
    result = response.json()["results"][0]

    assert result["similarity"] == pytest.approx(0.925)


def test_result_ranking(response):
    assert response.json()["results"][0]["rank"] == 1


def test_department_metadata(response):
    assert response.json()["results"][0]["department"] == "Finance"


def test_page_number(response):
    assert response.json()["results"][0]["page_number"] == 1


def test_content_returned(response):
    assert "Supplier invoices" in response.json()["results"][0]["content"]


def test_cache_control(response):
    assert response.headers["cache-control"] == "no-store"


def test_no_results(client, mock_provider, mock_search):
    mock_search.return_value = []

    response = client.post(
        f"{URL}/search",
        json={"query": "Unknown document"},
    )

    assert response.status_code == 200
    assert response.json()["total_results"] == 0
    assert response.json()["results"] == []


@pytest.mark.parametrize(
    "query",
    ["", " ", "ab", "\n", "A" * 2001],
)
def test_invalid_query(client, query):
    response = client.post(
        f"{URL}/search",
        json={"query": query},
    )

    assert response.status_code == 422


@pytest.mark.parametrize("top_k", [-1, 0, 21, 100])
def test_invalid_top_k(client, top_k):
    response = client.post(
        f"{URL}/search",
        json={"query": "Finance policy", "top_k": top_k},
    )

    assert response.status_code == 422


@pytest.mark.parametrize("threshold", [-2, -1.1, 1.1, 2])
def test_invalid_threshold(client, threshold):
    response = client.post(
        f"{URL}/search",
        json={
            "query": "Finance policy",
            "minimum_similarity": threshold,
        },
    )

    assert response.status_code == 422


@pytest.mark.parametrize("top_k", [1, 5, 10, 20])
def test_valid_top_k(client, mock_provider, mock_search, top_k):
    response = client.post(
        f"{URL}/search",
        json={"query": "Invoice approval", "top_k": top_k},
    )

    assert response.status_code == 200
    assert mock_search.call_args.kwargs["top_k"] == top_k


def test_department_filter(client, mock_provider, mock_search):
    response = client.post(
        f"{URL}/search",
        json={
            "query": "Invoice approval",
            "department": "Finance",
        },
    )

    assert response.status_code == 200
    assert mock_search.call_args.kwargs["department"] == "Finance"


def test_embedding_failure(client, mock_provider):
    mock_provider.side_effect = EmbeddingError("Unavailable")

    response = client.post(
        f"{URL}/search",
        json={"query": "Invoice approval"},
    )

    assert response.status_code == 503


def test_database_failure(client, mock_provider, mock_search):
    mock_search.side_effect = SQLAlchemyError("Database unavailable")

    response = client.post(
        f"{URL}/search",
        json={"query": "Invoice approval"},
    )

    assert response.status_code == 503


def test_missing_query(client):
    response = client.post(f"{URL}/search", json={})

    assert response.status_code == 422


def test_extra_fields(client):
    response = client.post(
        f"{URL}/search",
        json={
            "query": "Financial policy",
            "unexpected": True,
        },
    )

    assert response.status_code == 422


def test_invalid_method(client):
    response = client.get(f"{URL}/search")

    assert response.status_code == 405


def test_knowledge_statistics(client):
    response = client.get(f"{URL}/stats")

    assert response.status_code == 200

    data = response.json()

    assert data["total_documents"] >= 0
    assert data["total_chunks"] >= 0
    assert data["embedding_dimensions"] == 768
    assert data["similarity_metric"] == "cosine"


def test_stats_database_failure(client):
    with patch(
        "app.api.v1.knowledge.KnowledgeRepository.count_documents",
        side_effect=SQLAlchemyError("Unavailable"),
    ):
        response = client.get(f"{URL}/stats")

    assert response.status_code == 503


def test_openapi_registration(client):
    paths = client.get("/openapi.json").json()["paths"]

    assert f"{URL}/search" in paths
    assert f"{URL}/stats" in paths
