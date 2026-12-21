"""NEXUS - Enterprise knowledge management API."""

from datetime import datetime
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
)
from fastapi import Depends as RBACDepends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api.permissions import require_permissions
from app.api.v1.knowledge_upload import upload_knowledge
from app.core.permissions import Permission
from app.database.dependencies import get_db
from app.repositories.knowledge import KnowledgeRepository

router = APIRouter(
    prefix="/api/v1/knowledge",
    tags=["Knowledge Management"],
)

DatabaseSession = Annotated[Session, Depends(get_db)]

MAX_FILES = 10
MAX_BATCH_SIZE = 40 * 1024 * 1024


class BatchKnowledgeItem(BaseModel):
    filename: str
    status: str
    document_id: UUID | None = None
    total_chunks: int = 0
    error: str | None = None


class BatchKnowledgeResponse(BaseModel):
    total_files: int
    indexed: int
    duplicates: int
    failed: int
    new_vectors: int
    results: list[BatchKnowledgeItem]


class KnowledgeDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    source: str
    document_type: str
    department: str | None
    total_chunks: int
    total_characters: int
    status: str
    created_at: datetime
    updated_at: datetime


class KnowledgeDocumentList(BaseModel):
    total_documents: int
    offset: int
    limit: int
    documents: list[KnowledgeDocumentResponse]


@router.post(
    "/batch-upload",
    response_model=BatchKnowledgeResponse,
    summary="Upload multiple enterprise knowledge documents",
    dependencies=[RBACDepends(require_permissions(Permission.KNOWLEDGE_UPLOAD))],
)
async def batch_upload_knowledge(
    files: Annotated[list[UploadFile], File()],
    department: Annotated[
        str,
        Form(min_length=1, max_length=100),
    ] = "General",
):
    """Index multiple documents with individual failure reporting."""

    results = []

    try:
        if not 1 <= len(files) <= MAX_FILES:
            raise HTTPException(
                status_code=400,
                detail="Upload between 1 and 10 documents.",
            )

        if not department.strip():
            raise HTTPException(
                status_code=422,
                detail="Department cannot be blank.",
            )

        if any(file.size is None for file in files):
            raise HTTPException(
                status_code=400,
                detail="File size unavailable.",
            )

        total_size = sum(file.size or 0 for file in files)

        if total_size > MAX_BATCH_SIZE:
            raise HTTPException(
                status_code=413,
                detail="Batch exceeds 40 MB.",
            )

        for file in files:
            filename = Path((file.filename or "unknown").replace("\\", "/")).name[:255]

            try:
                result = await upload_knowledge(
                    file=file,
                    department=department.strip(),
                )

                item = BatchKnowledgeItem(
                    filename=filename,
                    status=("duplicate" if result.duplicate else "indexed"),
                    document_id=result.document_id,
                    total_chunks=result.total_chunks,
                )

            except HTTPException as exc:
                item = BatchKnowledgeItem(
                    filename=filename,
                    status="failed",
                    error=str(exc.detail),
                )

            results.append(item)

        return BatchKnowledgeResponse(
            total_files=len(files),
            indexed=sum(item.status == "indexed" for item in results),
            duplicates=sum(item.status == "duplicate" for item in results),
            failed=sum(item.status == "failed" for item in results),
            new_vectors=sum(
                item.total_chunks for item in results if item.status == "indexed"
            ),
            results=results,
        )

    finally:
        for file in files:
            await file.close()


@router.get(
    "/documents",
    response_model=KnowledgeDocumentList,
    summary="List indexed knowledge documents",
    dependencies=[RBACDepends(require_permissions(Permission.KNOWLEDGE_READ))],
)
def list_knowledge_documents(
    response: Response,
    db: DatabaseSession,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    response.headers["Cache-Control"] = "no-store"

    repository = KnowledgeRepository(db)

    documents = repository.list_documents(
        offset=offset,
        limit=limit,
    )

    return KnowledgeDocumentList(
        total_documents=repository.count_documents(),
        offset=offset,
        limit=limit,
        documents=[
            KnowledgeDocumentResponse.model_validate(document) for document in documents
        ],
    )


@router.get(
    "/documents/{document_id}",
    response_model=KnowledgeDocumentResponse,
    summary="Retrieve knowledge document details",
    dependencies=[RBACDepends(require_permissions(Permission.KNOWLEDGE_READ))],
)
def get_knowledge_document(
    document_id: UUID,
    response: Response,
    db: DatabaseSession,
):
    response.headers["Cache-Control"] = "no-store"

    document = KnowledgeRepository(db).get_document(document_id)

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Knowledge document not found.",
        )

    return document
