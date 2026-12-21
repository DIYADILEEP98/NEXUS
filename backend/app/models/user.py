"""NEXUS - Enterprise user account model."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Index,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.database.mixins import TimestampMixin, UUIDMixin


class UserRole(StrEnum):
    """Enterprise access roles."""

    ADMIN = "admin"
    MANAGER = "manager"
    ANALYST = "analyst"
    OPERATOR = "operator"
    VIEWER = "viewer"


class User(UUIDMixin, TimestampMixin, Base):
    """Enterprise user account."""

    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint(
            "length(trim(full_name)) > 0",
            name="user_non_empty_name",
        ),
        CheckConstraint(
            "length(trim(email)) > 0",
            name="user_non_empty_email",
        ),
        CheckConstraint(
            "failed_login_attempts >= 0",
            name="user_valid_login_attempts",
        ),
        CheckConstraint(
            "token_version >= 0",
            name="user_valid_token_version",
        ),
        {"schema": "nexus"},
    )

    email: Mapped[str] = mapped_column(
        String(254),
        nullable=False,
    )

    full_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    password_hash: Mapped[str] = mapped_column(
        String(512),
        nullable=False,
        deferred=True,
    )

    role: Mapped[UserRole] = mapped_column(
        Enum(
            UserRole,
            name="user_role",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        default=UserRole.VIEWER,
        server_default="viewer",
        nullable=False,
        index=True,
    )

    department: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        index=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=text("true"),
        nullable=False,
    )

    is_verified: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("false"),
        nullable=False,
    )

    failed_login_attempts: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )

    locked_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    password_changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    token_version: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )

    def __repr__(self) -> str:
        return f"User(id={self.id!r}, role={self.role!r})"


Index(
    "uq_users_email_normalized",
    func.lower(func.btrim(User.email)),
    unique=True,
)
