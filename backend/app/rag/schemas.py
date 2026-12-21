"""NEXUS - Retrieval augmented generation schemas."""

from uuid import UUID, uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    field_validator,
    model_validator,
)


class DocumentInput(BaseModel):
    """Validated source document."""

    model_config = ConfigDict(extra="forbid")

    document_id: UUID = Field(default_factory=uuid4)

    source: str = Field(
        min_length=1,
        max_length=500,
    )

    text: str = Field(
        min_length=1,
        max_length=2000000,
    )

    metadata: dict[str, JsonValue] = Field(default_factory=dict)

    @field_validator("source", "text")
    @classmethod
    def reject_blank_content(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Document content cannot be blank.")

        return value


class ChunkingConfig(BaseModel):
    """Character-based chunking configuration."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    chunk_size: int = Field(
        default=1000,
        ge=100,
        le=10000,
    )

    chunk_overlap: int = Field(
        default=150,
        ge=0,
    )

    max_chunks: int = Field(
        default=5000,
        ge=1,
        le=20000,
    )

    @model_validator(mode="after")
    def validate_overlap(self):
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("Chunk overlap must be smaller than chunk size.")

        return self


class DocumentChunk(BaseModel):
    """Individual searchable document chunk."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: UUID
    document_id: UUID
    source: str
    chunk_index: int = Field(ge=0)
    text: str = Field(min_length=1)
    start_position: int = Field(ge=0)
    end_position: int = Field(gt=0)
    character_count: int = Field(gt=0)
    word_count: int = Field(ge=0)
    content_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    metadata: dict[str, JsonValue] = Field(default_factory=dict)


class ChunkingResult(BaseModel):
    """Complete document chunking result."""

    document_id: UUID
    source: str
    total_characters: int
    total_chunks: int
    chunk_size: int
    chunk_overlap: int
    chunks: list[DocumentChunk]
