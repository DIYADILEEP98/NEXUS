"""NEXUS - Retrieval augmented generation API."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi import Depends as RBACDepends

from app.api.permissions import require_permissions
from app.api.v1.knowledge import (
    KnowledgeSearchResponse,
    semantic_search,
)
from app.core.permissions import Permission
from app.rag.answer_engine import (
    RAGAnswer,
    RAGAnswerEngine,
    RAGGenerationError,
)

router = APIRouter(
    prefix="/api/v1/rag",
    tags=["AI Knowledge Assistant"],
)


@router.post(
    "/ask",
    response_model=RAGAnswer,
    summary="Ask questions using enterprise knowledge",
    dependencies=[RBACDepends(require_permissions(Permission.KNOWLEDGE_QUERY))],
)
async def ask_question(
    retrieval: Annotated[
        KnowledgeSearchResponse,
        Depends(semantic_search),
    ],
    response: Response,
) -> RAGAnswer:
    """Generate a cited answer from relevant documents."""

    response.headers["Cache-Control"] = "no-store"

    engine = RAGAnswerEngine()

    try:
        return await engine.generate(
            question=retrieval.query,
            sources=retrieval.results,
        )

    except RAGGenerationError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc
