"""NEXUS - Persistent vector knowledge repository."""

import hashlib
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.knowledge import (
    EMBEDDING_DIMENSIONS,
    KnowledgeChunk,
    KnowledgeDocument,
)
from app.rag.embeddings.base import (
    EmbeddingResult,
    EmbeddingValidationError,
    VectorMath,
)
from app.rag.retrieval.similarity import SearchResult
from app.rag.schemas import (
    ChunkingResult,
    DocumentChunk,
    DocumentInput,
)


class KnowledgeRepository:
    """Manage knowledge documents and vector retrieval."""

    def __init__(self, db: Session):
        self.db = db

    def get_document(
        self,
        document_id: UUID,
    ) -> KnowledgeDocument | None:
        return self.db.get(KnowledgeDocument, document_id)

    def count_documents(self) -> int:
        statement = select(func.count()).select_from(KnowledgeDocument)

        return self.db.execute(statement).scalar_one()

    def count_chunks(self) -> int:
        statement = select(func.count()).select_from(KnowledgeChunk)

        return self.db.execute(statement).scalar_one()

    def list_documents(
        self,
        offset: int = 0,
        limit: int = 50,
    ) -> list[KnowledgeDocument]:
        if offset < 0 or not 1 <= limit <= 100:
            raise ValueError("Invalid pagination.")

        statement = (
            select(KnowledgeDocument)
            .order_by(
                KnowledgeDocument.created_at.desc(),
                KnowledgeDocument.id.desc(),
            )
            .offset(offset)
            .limit(limit)
        )

        return list(self.db.scalars(statement))

    def get_chunks(
        self,
        document_id: UUID,
    ) -> list[KnowledgeChunk]:
        statement = (
            select(KnowledgeChunk)
            .where(KnowledgeChunk.document_id == document_id)
            .order_by(KnowledgeChunk.chunk_index)
        )

        return list(self.db.scalars(statement))

    @staticmethod
    def validate_embedding(embedding: EmbeddingResult) -> None:
        if (
            embedding.dimensions != EMBEDDING_DIMENSIONS
            or len(embedding.vector) != EMBEDDING_DIMENSIONS
        ):
            raise EmbeddingValidationError(
                f"Expected {EMBEDDING_DIMENSIONS} dimensions."
            )

        VectorMath.normalize(embedding.vector)

    def store_document(
        self,
        document: DocumentInput,
        chunking: ChunkingResult,
        embeddings: list[EmbeddingResult],
        document_type: str = "text",
        department: str | None = None,
    ) -> KnowledgeDocument:
        """Store a document and all corresponding embeddings."""

        if document.document_id != chunking.document_id:
            raise ValueError("Document identity mismatch.")

        if not chunking.chunks:
            raise ValueError("Document contains no chunks.")

        if len(chunking.chunks) != len(embeddings):
            raise ValueError("Chunk and embedding counts differ.")

        if chunking.total_chunks != len(chunking.chunks):
            raise ValueError("Incorrect chunk count.")

        if chunking.total_characters != len(document.text):
            raise ValueError("Incorrect character count.")

        if self.get_document(document.document_id) is not None:
            raise ValueError("Document already exists.")

        first = embeddings[0]

        for index, (chunk, embedding) in enumerate(
            zip(chunking.chunks, embeddings, strict=True)
        ):
            self.validate_embedding(embedding)

            if embedding.model != first.model or embedding.provider != first.provider:
                raise EmbeddingValidationError(
                    "Mixed embedding models are unsupported."
                )

            if chunk.document_id != document.document_id:
                raise ValueError("Chunk identity mismatch.")

            if chunk.chunk_index != index:
                raise ValueError("Invalid chunk ordering.")

            if chunk.text != document.text[chunk.start_position : chunk.end_position]:
                raise ValueError("Chunk content mismatch.")

            digest = hashlib.sha256(chunk.text.encode("utf-8")).hexdigest()

            if digest != chunk.content_hash:
                raise ValueError("Chunk integrity check failed.")

        content_hash = hashlib.sha256(document.text.encode("utf-8")).hexdigest()

        record = KnowledgeDocument(
            id=document.document_id,
            source=document.source,
            content_hash=content_hash,
            document_type=document_type,
            department=department,
            total_chunks=len(chunking.chunks),
            total_characters=len(document.text),
            status="indexed",
            document_metadata=document.metadata,
        )

        for chunk, embedding in zip(
            chunking.chunks,
            embeddings,
            strict=True,
        ):
            record.chunks.append(
                KnowledgeChunk(
                    id=chunk.chunk_id,
                    chunk_index=chunk.chunk_index,
                    content=chunk.text,
                    content_hash=chunk.content_hash,
                    start_position=chunk.start_position,
                    end_position=chunk.end_position,
                    character_count=chunk.character_count,
                    word_count=chunk.word_count,
                    embedding_provider=embedding.provider,
                    embedding_model=embedding.model,
                    embedding=VectorMath.normalize(embedding.vector),
                    chunk_metadata=chunk.metadata,
                )
            )

        self.db.add(record)
        self.db.flush()

        return record

    def search(
        self,
        query: EmbeddingResult,
        top_k: int = 5,
        minimum_similarity: float = 0.0,
        department: str | None = None,
    ) -> list[SearchResult]:
        """Retrieve similar chunks using pgvector cosine distance."""

        self.validate_embedding(query)

        if not 1 <= top_k <= 100:
            raise ValueError("Invalid top_k.")

        if not -1 <= minimum_similarity <= 1:
            raise ValueError("Invalid similarity threshold.")

        distance = KnowledgeChunk.embedding.cosine_distance(
            VectorMath.normalize(query.vector)
        )

        statement = (
            select(
                KnowledgeChunk,
                KnowledgeDocument.source,
                distance.label("distance"),
            )
            .join(
                KnowledgeDocument,
                KnowledgeDocument.id == KnowledgeChunk.document_id,
            )
            .where(
                KnowledgeDocument.status == "indexed",
                KnowledgeChunk.embedding_model == query.model,
                KnowledgeChunk.embedding_provider == query.provider,
            )
        )

        if department is not None:
            statement = statement.where(KnowledgeDocument.department == department)

        statement = statement.order_by(distance).limit(top_k)

        rows = self.db.execute(statement).all()

        results = []

        for record, source, vector_distance in rows:
            if vector_distance is None:
                continue

            similarity = max(
                -1.0,
                min(1.0, 1.0 - float(vector_distance)),
            )

            if similarity < minimum_similarity:
                continue

            chunk = DocumentChunk(
                chunk_id=record.id,
                document_id=record.document_id,
                source=source,
                chunk_index=record.chunk_index,
                text=record.content,
                start_position=record.start_position,
                end_position=record.end_position,
                character_count=record.character_count,
                word_count=record.word_count,
                content_hash=record.content_hash,
                metadata=record.chunk_metadata,
            )

            results.append(
                SearchResult(
                    rank=len(results) + 1,
                    similarity=similarity,
                    chunk=chunk,
                )
            )

        return results
