"""NEXUS - Local Ollama embedding provider."""

import time

import httpx
from pydantic import ValidationError

from app.rag.embeddings.base import (
    BaseEmbeddingProvider,
    EmbeddingError,
    EmbeddingResult,
    EmbeddingValidationError,
)


class OllamaEmbeddingProvider(BaseEmbeddingProvider):
    """Generate local neural text embeddings."""

    MODEL = "nomic-embed-text"
    PROVIDER = "ollama"
    DIMENSIONS = 768
    MAX_BATCH_SIZE = 16
    MAX_TEXT_LENGTH = 10000

    def __init__(self, timeout: float = 120.0):
        self.client = httpx.AsyncClient(
            base_url="http://127.0.0.1:11434",
            timeout=timeout,
            trust_env=False,
        )

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        await self.close()

    async def close(self):
        """Release HTTP resources."""

        await self.client.aclose()

    @classmethod
    def validate_text(cls, text: str) -> str:
        """Validate embedding input."""

        if not isinstance(text, str) or not text.strip():
            raise EmbeddingValidationError("Embedding text cannot be empty.")

        if len(text) > cls.MAX_TEXT_LENGTH:
            raise EmbeddingValidationError("Embedding text exceeds maximum length.")

        return text.strip()

    async def _generate(
        self,
        texts: list[str],
        prefix: str,
    ) -> list[EmbeddingResult]:
        """Generate and validate a batch of embeddings."""

        if not texts or len(texts) > self.MAX_BATCH_SIZE:
            raise EmbeddingValidationError("Invalid embedding batch size.")

        inputs = [f"{prefix}: {self.validate_text(text)}" for text in texts]

        start = time.perf_counter()

        try:
            response = await self.client.post(
                "/api/embed",
                json={
                    "model": self.MODEL,
                    "input": inputs,
                    "truncate": False,
                },
            )

            response.raise_for_status()
            payload = response.json()

        except httpx.TimeoutException as exc:
            raise EmbeddingError("Embedding request timed out.") from exc

        except httpx.HTTPError as exc:
            raise EmbeddingError("Ollama embedding request failed.") from exc

        except ValueError as exc:
            raise EmbeddingError("Invalid embedding response.") from exc

        latency = round(
            (time.perf_counter() - start) * 1000,
            2,
        )

        if not isinstance(payload, dict):
            raise EmbeddingValidationError("Unexpected embedding response format.")

        vectors = payload.get("embeddings")

        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise EmbeddingValidationError("Embedding response count mismatch.")

        results = []

        for vector in vectors:
            if not isinstance(vector, list):
                raise EmbeddingValidationError("Invalid embedding vector.")

            if len(vector) != self.DIMENSIONS:
                raise EmbeddingValidationError("Expected 768-dimensional embeddings.")

            try:
                result = EmbeddingResult(
                    model=self.MODEL,
                    provider=self.PROVIDER,
                    dimensions=self.DIMENSIONS,
                    vector=vector,
                    latency_ms=latency,
                )

            except ValidationError as exc:
                raise EmbeddingValidationError(
                    "Embedding vector validation failed."
                ) from exc

            results.append(result)

        return results

    async def embed(self, text: str) -> EmbeddingResult:
        """Generate a document embedding."""

        results = await self._generate(
            [text],
            "search_document",
        )

        return results[0]

    async def embed_query(self, text: str) -> EmbeddingResult:
        """Generate a search-query embedding."""

        results = await self._generate(
            [text],
            "search_query",
        )

        return results[0]

    async def embed_batch(
        self,
        texts: list[str],
    ) -> list[EmbeddingResult]:
        """Generate document embeddings in bounded batches."""

        if not texts:
            raise EmbeddingValidationError("Empty embedding batch.")

        results = []

        for start in range(0, len(texts), self.MAX_BATCH_SIZE):
            batch = texts[start : start + self.MAX_BATCH_SIZE]

            embeddings = await self._generate(
                batch,
                "search_document",
            )

            results.extend(embeddings)

        return results
