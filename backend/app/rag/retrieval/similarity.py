"""NEXUS - Vector similarity retrieval engine."""

from pydantic import BaseModel, Field

from app.rag.embeddings.base import (
    EmbeddingResult,
    EmbeddingValidationError,
    VectorMath,
)
from app.rag.schemas import DocumentChunk


class EmbeddedChunk(BaseModel):
    """Document chunk with vector embedding."""

    chunk: DocumentChunk
    embedding: EmbeddingResult


class SearchResult(BaseModel):
    """Ranked document retrieval result."""

    rank: int = Field(ge=1)
    similarity: float = Field(ge=-1, le=1)
    chunk: DocumentChunk


class SimilaritySearch:
    """Retrieve relevant document chunks."""

    @staticmethod
    def search(
        query: EmbeddingResult,
        documents: list[EmbeddedChunk],
        top_k: int = 5,
        minimum_similarity: float = 0.0,
    ) -> list[SearchResult]:
        """Return ranked document matches."""

        if not 1 <= top_k <= 100:
            raise ValueError("top_k must be between 1 and 100.")

        if not -1 <= minimum_similarity <= 1:
            raise ValueError("Invalid similarity threshold.")

        matches = []

        for document in documents:
            embedding = document.embedding

            if (
                embedding.model != query.model
                or embedding.provider != query.provider
                or embedding.dimensions != query.dimensions
            ):
                raise EmbeddingValidationError("Incompatible embedding configuration.")

            score = VectorMath.cosine_similarity(
                query.vector,
                embedding.vector,
            )

            if score >= minimum_similarity:
                matches.append((score, document.chunk))

        matches.sort(
            key=lambda item: (
                -item[0],
                str(item[1].chunk_id),
            )
        )

        return [
            SearchResult(
                rank=index,
                similarity=score,
                chunk=chunk,
            )
            for index, (score, chunk) in enumerate(
                matches[:top_k],
                start=1,
            )
        ]
