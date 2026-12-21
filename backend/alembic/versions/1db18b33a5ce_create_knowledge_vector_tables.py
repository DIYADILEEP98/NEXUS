"""Create knowledge vector storage tables."""

from alembic import op

revision: str = "1db18b33a5ce"
down_revision: str = "7e1e4a0bb30e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create persistent document and embedding storage."""
    op.execute("SET LOCAL search_path TO pg_catalog, nexus, public")
    op.execute(
        "CREATE TABLE nexus.knowledge_documents (\n\tsource VARCHAR(500) NOT NULL, \n\tcontent_hash VARCHAR(64) NOT NULL, \n\tdocument_type VARCHAR(50) NOT NULL, \n\tdepartment VARCHAR(100), \n\ttotal_chunks INTEGER NOT NULL, \n\ttotal_characters INTEGER NOT NULL, \n\tstatus VARCHAR(30) DEFAULT 'pending' NOT NULL, \n\tdocument_metadata JSONB NOT NULL, \n\tid UUID NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tupdated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tCONSTRAINT pk_knowledge_documents PRIMARY KEY (id), \n\tCONSTRAINT ck_knowledge_documents_valid_document_chunks CHECK (total_chunks >= 0), \n\tCONSTRAINT ck_knowledge_documents_valid_document_characters CHECK (total_characters >= 0), \n\tCONSTRAINT ck_knowledge_documents_valid_document_status CHECK (status IN ('pending', 'processing', 'indexed', 'failed'))\n)"
    )
    op.execute(
        "CREATE INDEX ix_knowledge_documents_content_hash ON nexus.knowledge_documents (content_hash)"
    )
    op.execute(
        "CREATE INDEX ix_knowledge_documents_department ON nexus.knowledge_documents (department)"
    )
    op.execute(
        "CREATE INDEX ix_knowledge_documents_status ON nexus.knowledge_documents (status)"
    )
    op.execute(
        "CREATE TABLE nexus.knowledge_chunks (\n\tdocument_id UUID NOT NULL, \n\tchunk_index INTEGER NOT NULL, \n\tcontent TEXT NOT NULL, \n\tcontent_hash VARCHAR(64) NOT NULL, \n\tstart_position INTEGER NOT NULL, \n\tend_position INTEGER NOT NULL, \n\tcharacter_count INTEGER NOT NULL, \n\tword_count INTEGER NOT NULL, \n\tembedding_provider VARCHAR(100) NOT NULL, \n\tembedding_model VARCHAR(200) NOT NULL, \n\tembedding VECTOR(768) NOT NULL, \n\tchunk_metadata JSONB NOT NULL, \n\tid UUID NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tupdated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tCONSTRAINT pk_knowledge_chunks PRIMARY KEY (id), \n\tCONSTRAINT uq_knowledge_document_chunk UNIQUE (document_id, chunk_index), \n\tCONSTRAINT ck_knowledge_chunks_valid_chunk_index CHECK (chunk_index >= 0), \n\tCONSTRAINT ck_knowledge_chunks_valid_chunk_positions CHECK (start_position >= 0 AND end_position > start_position), \n\tCONSTRAINT ck_knowledge_chunks_valid_chunk_length CHECK (character_count = end_position - start_position), \n\tCONSTRAINT ck_knowledge_chunks_valid_chunk_content_length CHECK (character_count = char_length(content)), \n\tCONSTRAINT ck_knowledge_chunks_valid_chunk_word_count CHECK (word_count >= 0), \n\tCONSTRAINT fk_knowledge_chunks_document_id_knowledge_documents FOREIGN KEY(document_id) REFERENCES nexus.knowledge_documents (id) ON DELETE CASCADE\n)"
    )
    op.execute(
        "CREATE INDEX ix_knowledge_chunks_content_hash ON nexus.knowledge_chunks (content_hash)"
    )
    op.execute(
        "CREATE INDEX ix_knowledge_chunks_document_id ON nexus.knowledge_chunks (document_id)"
    )
    op.execute(
        "CREATE INDEX ix_knowledge_chunks_embedding_hnsw ON nexus.knowledge_chunks USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)"
    )
    op.execute(
        "CREATE INDEX ix_knowledge_chunks_embedding_model ON nexus.knowledge_chunks (embedding_model)"
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON TABLE nexus.knowledge_documents TO nexus_user"
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON TABLE nexus.knowledge_chunks TO nexus_user"
    )
    op.execute(
        "REVOKE DELETE, TRUNCATE ON TABLE nexus.knowledge_documents FROM nexus_user"
    )
    op.execute(
        "REVOKE DELETE, TRUNCATE ON TABLE nexus.knowledge_chunks FROM nexus_user"
    )


def downgrade() -> None:
    """Remove knowledge storage tables."""

    op.drop_table("knowledge_chunks", schema="nexus")
    op.drop_table("knowledge_documents", schema="nexus")
