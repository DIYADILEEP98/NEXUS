"""NEXUS - Persistent RAG document ingestion service."""

import asyncio
import hashlib
import json
import time
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import BaseModel
from sqlalchemy import func, select, text

from app.database.session import create_session
from app.models.knowledge import KnowledgeChunk
from app.rag.chunking.text_chunker import TextChunker
from app.rag.embeddings.ollama import OllamaEmbeddingProvider
from app.rag.schemas import ChunkingConfig, DocumentInput
from app.repositories.knowledge import KnowledgeRepository


class IngestionResult(BaseModel):
    """Document ingestion statistics."""

    document_id: UUID
    source: str
    status: str
    total_chunks: int
    total_characters: int
    embedding_dimensions: int
    embedding_model: str
    duplicate: bool
    latency_ms: float


class DocumentIngestionService:
    """Convert documents into persistent searchable vectors."""

    def __init__(self, config: ChunkingConfig | None = None):
        self.chunker = TextChunker(config)

    def document_identity(
        self,
        source: str,
        content: str,
        department: str,
        document_type: str,
        metadata: dict,
    ) -> UUID:
        """Generate a repeatable document identity."""

        identity = {
            "source": source.strip(),
            "content_hash": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            "department": department,
            "document_type": document_type,
            "metadata": metadata,
            "model": OllamaEmbeddingProvider.MODEL,
            "provider": OllamaEmbeddingProvider.PROVIDER,
            "chunking": self.chunker.config.model_dump(),
        }

        serialized = json.dumps(
            identity,
            sort_keys=True,
            ensure_ascii=False,
        )

        return uuid5(NAMESPACE_URL, serialized)

    @staticmethod
    def _exists(document_id: UUID) -> bool:
        with create_session() as db:
            repository = KnowledgeRepository(db)
            record = repository.get_document(document_id)

            if record is None:
                return False

            count = db.scalar(
                select(func.count())
                .select_from(KnowledgeChunk)
                .where(KnowledgeChunk.document_id == document_id)
            )

            if (
                record.status != "indexed"
                or not record.total_chunks
                or count != record.total_chunks
            ):
                raise ValueError("Existing document index is incomplete.")

            return True

    @staticmethod
    def _store(document, chunks, embeddings, document_type, department):
        """Store the entire document in one transaction."""

        with create_session() as db, db.begin():
            repository = KnowledgeRepository(db)

            db.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:identity, 0))"),
                {"identity": str(document.document_id)},
            )

            existing = repository.get_document(document.document_id)

            if existing is not None:
                if (
                    existing.status != "indexed"
                    or existing.total_chunks != chunks.total_chunks
                ):
                    raise ValueError("Existing document index is incomplete.")

                return False

            repository.store_document(
                document=document,
                chunking=chunks,
                embeddings=embeddings,
                document_type=document_type,
                department=department,
            )

            return True

    async def ingest(
        self,
        source: str,
        content: str,
        department: str = "General",
        document_type: str = "text",
        metadata: dict | None = None,
    ) -> IngestionResult:
        """Chunk, embed and store a document."""

        started = time.perf_counter()

        department = department.strip()
        document_type = document_type.strip()

        if not department or len(department) > 100:
            raise ValueError("Invalid department.")

        if not document_type or len(document_type) > 50:
            raise ValueError("Invalid document type.")

        attributes = dict(metadata or {})
        attributes["department"] = department

        document = DocumentInput(
            source=source.strip(),
            text=content,
            metadata=attributes,
        )

        document.document_id = self.document_identity(
            document.source,
            document.text,
            department,
            document_type,
            document.metadata,
        )

        chunks = self.chunker.split(document)

        duplicate = await asyncio.to_thread(
            self._exists,
            document.document_id,
        )

        if not duplicate:
            async with OllamaEmbeddingProvider() as provider:
                embeddings = await provider.embed_batch(
                    [chunk.text for chunk in chunks.chunks]
                )

            inserted = await asyncio.to_thread(
                self._store,
                document,
                chunks,
                embeddings,
                document_type,
                department,
            )

            duplicate = not inserted

        return IngestionResult(
            document_id=document.document_id,
            source=document.source,
            status="already_indexed" if duplicate else "indexed",
            total_chunks=chunks.total_chunks,
            total_characters=chunks.total_characters,
            embedding_dimensions=OllamaEmbeddingProvider.DIMENSIONS,
            embedding_model=OllamaEmbeddingProvider.MODEL,
            duplicate=duplicate,
            latency_ms=round(
                (time.perf_counter() - started) * 1000,
                2,
            ),
        )
