"""NEXUS - Local embedding provider tests."""

import asyncio
from unittest.mock import AsyncMock

import httpx
import pytest

from app.rag.embeddings.base import (
    EmbeddingError,
    EmbeddingValidationError,
)
from app.rag.embeddings.ollama import OllamaEmbeddingProvider


def response(payload, status=200):
    return httpx.Response(
        status,
        json=payload,
        request=httpx.Request(
            "POST",
            "http://127.0.0.1:11434/api/embed",
        ),
    )


def vector():
    return [1.0] + [0.0] * 767


@pytest.mark.parametrize("value", ["", " ", "\n", "\t"])
def test_blank_text(value):
    with pytest.raises(EmbeddingValidationError):
        OllamaEmbeddingProvider.validate_text(value)


def test_long_text():
    with pytest.raises(EmbeddingValidationError):
        OllamaEmbeddingProvider.validate_text("A" * 10001)


def test_text_normalization():
    result = OllamaEmbeddingProvider.validate_text("  Finance  ")

    assert result == "Finance"


def test_embedding_dimensions():
    assert OllamaEmbeddingProvider.DIMENSIONS == 768


def test_model_name():
    assert OllamaEmbeddingProvider.MODEL == "nomic-embed-text"


def test_document_embedding():
    async def run():
        async with OllamaEmbeddingProvider() as provider:
            provider.client.post = AsyncMock(
                return_value=response({"embeddings": [vector()]})
            )

            result = await provider.embed("Financial policy")

            assert len(result.vector) == 768

            body = provider.client.post.await_args.kwargs["json"]

            assert body["input"] == ["search_document: Financial policy"]

            assert body["truncate"] is False

    asyncio.run(run())


def test_query_embedding():
    async def run():
        async with OllamaEmbeddingProvider() as provider:
            provider.client.post = AsyncMock(
                return_value=response({"embeddings": [vector()]})
            )

            result = await provider.embed_query("Invoice approval")

            assert result.dimensions == 768

            body = provider.client.post.await_args.kwargs["json"]

            assert body["input"] == ["search_query: Invoice approval"]

    asyncio.run(run())


def test_batch_embedding():
    async def run():
        async with OllamaEmbeddingProvider() as provider:
            provider.client.post = AsyncMock(
                return_value=response({"embeddings": [vector(), vector()]})
            )

            results = await provider.embed_batch(["Finance", "Audit"])

            assert len(results) == 2

    asyncio.run(run())


def test_batch_splitting():
    async def run():
        async with OllamaEmbeddingProvider() as provider:
            provider.client.post = AsyncMock(
                side_effect=[
                    response({"embeddings": [vector()] * 16}),
                    response({"embeddings": [vector()] * 4}),
                ]
            )

            results = await provider.embed_batch(
                [f"Document {index}" for index in range(20)]
            )

            assert len(results) == 20
            assert provider.client.post.await_count == 2

    asyncio.run(run())


def test_empty_batch():
    async def run():
        async with OllamaEmbeddingProvider() as provider:
            with pytest.raises(EmbeddingValidationError):
                await provider.embed_batch([])

    asyncio.run(run())


@pytest.mark.parametrize(
    "payload",
    [
        {},
        [],
        {"embeddings": []},
        {"embeddings": [[1, 2, 3]]},
        {"embeddings": [[0.0] * 768]},
        {"embeddings": ["invalid"]},
        {"embeddings": None},
        {"embeddings": [vector(), vector()]},
    ],
)
def test_invalid_embedding_response(payload):
    async def run():
        async with OllamaEmbeddingProvider() as provider:
            provider.client.post = AsyncMock(return_value=response(payload))

            with pytest.raises(EmbeddingValidationError):
                await provider.embed("Test document")

    asyncio.run(run())


@pytest.mark.parametrize("status", [400, 404, 500, 503])
def test_http_errors(status):
    async def run():
        async with OllamaEmbeddingProvider() as provider:
            provider.client.post = AsyncMock(return_value=response({}, status))

            with pytest.raises(EmbeddingError):
                await provider.embed("Test document")

    asyncio.run(run())


def test_timeout():
    async def run():
        async with OllamaEmbeddingProvider() as provider:
            provider.client.post = AsyncMock(side_effect=httpx.ReadTimeout("Timeout"))

            with pytest.raises(EmbeddingError, match="timed out"):
                await provider.embed("Test document")

    asyncio.run(run())


def test_client_cleanup():
    async def run():
        async with OllamaEmbeddingProvider() as provider:
            assert provider.client.is_closed is False

        assert provider.client.is_closed is True

    asyncio.run(run())
