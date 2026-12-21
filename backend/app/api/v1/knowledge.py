"""NEXUS - Semantic knowledge search API."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi import Depends as RBACDepends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.permissions import require_permissions
from app.core.permissions import Permission
from app.database.dependencies import get_db
from app.rag.embeddings.base import EmbeddingError
from app.rag.embeddings.ollama import OllamaEmbeddingProvider
from app.repositories.knowledge import KnowledgeRepository

router = APIRouter(
    prefix="/api/v1/knowledge",
    tags=["Knowledge Intelligence"],
)

DatabaseSession = Annotated[Session, Depends(get_db)]


class KnowledgeSearchRequest(BaseModel):
    """Natural language search parameters."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
    )

    query: str = Field(min_length=3, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)
    minimum_similarity: float = Field(default=0.3, ge=-1, le=1)
    department: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )


class KnowledgeCitation(BaseModel):
    """Source document citation."""

    rank: int
    document_id: UUID
    chunk_id: UUID
    source: str
    department: str | None
    page_number: int | None
    similarity: float
    content: str


class KnowledgeSearchResponse(BaseModel):
    """Ranked semantic search response."""

    query: str
    total_results: int
    embedding_model: str
    dimensions: int
    embedding_latency_ms: float
    results: list[KnowledgeCitation]


@router.post(
    "/search",
    response_model=KnowledgeSearchResponse,
    summary="Search enterprise knowledge using natural language",
    dependencies=[RBACDepends(require_permissions(Permission.KNOWLEDGE_QUERY))],
)
async def semantic_search(
    data: KnowledgeSearchRequest,
    response: Response,
    db: DatabaseSession,
):
    """Retrieve semantically relevant document passages."""

    response.headers["Cache-Control"] = "no-store"

    try:
        async with OllamaEmbeddingProvider() as provider:
            query_embedding = await provider.embed_query(data.query)

        repository = KnowledgeRepository(db)

        matches = await run_in_threadpool(
            repository.search,
            query=query_embedding,
            top_k=data.top_k,
            minimum_similarity=data.minimum_similarity,
            department=data.department,
        )

    except EmbeddingError as exc:
        raise HTTPException(
            status_code=503,
            detail="Embedding service unavailable.",
        ) from exc

    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail="Knowledge database unavailable.",
        ) from exc

    citations = []

    for match in matches:
        chunk = match.chunk
        metadata = chunk.metadata

        page = metadata.get("page_number")
        department = metadata.get("department")

        citations.append(
            KnowledgeCitation(
                rank=match.rank,
                document_id=chunk.document_id,
                chunk_id=chunk.chunk_id,
                source=chunk.source,
                department=department if isinstance(department, str) else None,
                page_number=page if type(page) is int and page > 0 else None,
                similarity=round(match.similarity, 6),
                content=chunk.text,
            )
        )

    return KnowledgeSearchResponse(
        query=data.query,
        total_results=len(citations),
        embedding_model=query_embedding.model,
        dimensions=query_embedding.dimensions,
        embedding_latency_ms=query_embedding.latency_ms,
        results=citations,
    )


@router.get(
    "/stats",
    summary="Retrieve knowledge database statistics",
    dependencies=[RBACDepends(require_permissions(Permission.KNOWLEDGE_READ))],
)
def knowledge_stats(
    response: Response,
    db: DatabaseSession,
):
    """Return stored document and vector counts."""

    response.headers["Cache-Control"] = "no-store"

    try:
        repository = KnowledgeRepository(db)

        return {
            "total_documents": repository.count_documents(),
            "total_chunks": repository.count_chunks(),
            "embedding_model": OllamaEmbeddingProvider.MODEL,
            "embedding_dimensions": OllamaEmbeddingProvider.DIMENSIONS,
            "database": "PostgreSQL",
            "vector_extension": "pgvector",
            "similarity_metric": "cosine",
        }

    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail="Knowledge database unavailable.",
        ) from exc
