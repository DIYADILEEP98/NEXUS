"""NEXUS - Persistent authentication sessions."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.database.mixins import TimestampMixin, UUIDMixin


class AuthSession(UUIDMixin, TimestampMixin, Base):
    """Track refresh token rotation and session revocation."""

    __tablename__ = "auth_sessions"

    __table_args__ = (
        CheckConstraint(
            "token_version >= 0",
            name="session_valid_token_version",
        ),
        CheckConstraint(
            "length(token_hash) = 64",
            name="session_valid_token_hash",
        ),
        CheckConstraint(
            "expires_at > created_at",
            name="session_valid_expiration",
        ),
        CheckConstraint(
            "rotation_count >= 0",
            name="session_valid_rotation_count",
        ),
        Index(
            "ix_auth_sessions_user_family",
            "user_id",
            "family_id",
        ),
        Index(
            "ix_auth_sessions_active_lookup",
            "user_id",
            "revoked_at",
            "expires_at",
        ),
        {"schema": "nexus"},
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "nexus.users.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    family_id: Mapped[UUID] = mapped_column(
        Uuid,
        default=uuid4,
        nullable=False,
        index=True,
    )

    token_id: Mapped[UUID] = mapped_column(
        Uuid,
        nullable=False,
        unique=True,
    )

    token_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True,
    )

    token_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    rotation_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )

    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    revocation_reason: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    replaced_by_token_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        nullable=True,
    )

    def __repr__(self) -> str:
        return f"AuthSession(id={self.id!r}, user_id={self.user_id!r})"
