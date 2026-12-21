"""NEXUS - Vector embedding architecture."""

import math
from abc import ABC, abstractmethod

from pydantic import BaseModel, ConfigDict, Field, model_validator


class EmbeddingError(Exception):
    """Base embedding exception."""


class EmbeddingValidationError(EmbeddingError):
    """Invalid vector data."""


class EmbeddingResult(BaseModel):
    """Validated embedding response."""

    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )

    model: str = Field(min_length=1, max_length=200)
    provider: str = Field(min_length=1, max_length=100)
    dimensions: int = Field(ge=1, le=32768)
    vector: list[float] = Field(min_length=1, max_length=32768)
    latency_ms: float = Field(ge=0)

    @model_validator(mode="after")
    def validate_dimensions(self):
        if len(self.vector) != self.dimensions:
            raise ValueError("Embedding dimension mismatch.")

        if not any(self.vector):
            raise ValueError("Zero vectors are invalid embeddings.")

        return self


class BaseEmbeddingProvider(ABC):
    """Common interface for embedding providers."""

    @abstractmethod
    async def embed(self, text: str) -> EmbeddingResult:
        """Generate a document embedding."""
        raise NotImplementedError

    async def embed_batch(
        self,
        texts: list[str],
    ) -> list[EmbeddingResult]:
        """Generate embeddings sequentially."""

        if not texts:
            raise EmbeddingValidationError("Empty embedding batch.")

        return [await self.embed(text) for text in texts]


class VectorMath:
    """Mathematical operations for vector retrieval."""

    @staticmethod
    def validate(vector: list[float]) -> None:
        """Reject empty or non-finite vectors."""

        if not vector:
            raise EmbeddingValidationError("Empty vector.")

        if not all(math.isfinite(value) for value in vector):
            raise EmbeddingValidationError("Non-finite vector value.")

    @classmethod
    def magnitude(cls, vector: list[float]) -> float:
        """Calculate Euclidean vector length."""

        cls.validate(vector)

        return math.hypot(*vector)

    @classmethod
    def normalize(cls, vector: list[float]) -> list[float]:
        """Convert a vector into a unit vector."""

        length = cls.magnitude(vector)

        if length == 0 or not math.isfinite(length):
            raise EmbeddingValidationError("Invalid vector magnitude.")

        return [value / length for value in vector]

    @classmethod
    def cosine_similarity(
        cls,
        first: list[float],
        second: list[float],
    ) -> float:
        """Calculate cosine similarity between two vectors."""

        if len(first) != len(second):
            raise EmbeddingValidationError("Vector dimensions do not match.")

        a = cls.normalize(first)
        b = cls.normalize(second)

        similarity = math.fsum(x * y for x, y in zip(a, b, strict=True))

        return max(-1.0, min(1.0, similarity))
