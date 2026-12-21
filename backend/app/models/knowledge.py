"""NEXUS - Persistent RAG knowledge database models."""

from uuid import UUID

import sqlalchemy as ownership_sa
from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.orm import mapped_column as ownership_column

from app.database.base import Base
from app.database.mixins import TimestampMixin, UUIDMixin

EMBEDDING_DIMENSIONS = 768


class KnowledgeDocument(UUIDMixin, TimestampMixin, Base):
    """Store source document information."""

    __tablename__ = "knowledge_documents"

    __table_args__ = (
        CheckConstraint(
            "total_chunks >= 0",
            name="valid_document_chunks",
        ),
        CheckConstraint(
            "total_characters >= 0",
            name="valid_document_characters",
        ),
        CheckConstraint(
            "status IN ('pending', 'processing', 'indexed', 'failed')",
            name="valid_document_status",
        ),
        {"schema": "nexus"},
    )

    source: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    content_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )

    document_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    department: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        index=True,
    )

    total_chunks: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    total_characters: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="pending",
        server_default="pending",
        index=True,
    )

    document_metadata: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
    )

    chunks: Mapped[list[KnowledgeChunk]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    owner_id = ownership_column(
        ownership_sa.Uuid(),
        ownership_sa.ForeignKey(
            "nexus.users.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    assigned_user_id = ownership_column(
        ownership_sa.Uuid(),
        ownership_sa.ForeignKey(
            "nexus.users.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )


class KnowledgeChunk(UUIDMixin, TimestampMixin, Base):
    """Store searchable document chunks and embeddings."""

    __tablename__ = "knowledge_chunks"

    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "chunk_index",
            name="uq_knowledge_document_chunk",
        ),
        CheckConstraint(
            "chunk_index >= 0",
            name="valid_chunk_index",
        ),
        CheckConstraint(
            "start_position >= 0 AND end_position > start_position",
            name="valid_chunk_positions",
        ),
        CheckConstraint(
            "character_count = end_position - start_position",
            name="valid_chunk_length",
        ),
        CheckConstraint(
            "character_count = char_length(content)",
            name="valid_chunk_content_length",
        ),
        CheckConstraint(
            "word_count >= 0",
            name="valid_chunk_word_count",
        ),
        Index(
            "ix_knowledge_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={
                "m": 16,
                "ef_construction": 64,
            },
            postgresql_ops={
                "embedding": "vector_cosine_ops",
            },
        ),
        {"schema": "nexus"},
    )

    document_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "nexus.knowledge_documents.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    chunk_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    content_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )

    start_position: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    end_position: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    character_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    word_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    embedding_provider: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    embedding_model: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        index=True,
    )

    embedding = mapped_column(
        Vector(EMBEDDING_DIMENSIONS),
        nullable=False,
    )

    chunk_metadata: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
    )

    document: Mapped[KnowledgeDocument] = relationship(
        back_populates="chunks",
    )
