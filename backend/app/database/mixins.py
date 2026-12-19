"""
NEXUS - Database Model Mixins

Reusable UUID primary keys and timestamp fields
for SQLAlchemy database models.
"""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

# ==========================================
# UUID Primary Key Mixin
# ==========================================


class UUIDMixin:
    """Provide a unique identifier for each record."""

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4,
    )


# ==========================================
# Timestamp Mixin
# ==========================================


class TimestampMixin:
    """Provide creation and modification timestamps."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
