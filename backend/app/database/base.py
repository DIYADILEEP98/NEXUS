"""
NEXUS - SQLAlchemy Declarative Base

Defines the shared foundation for all database models.
"""

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

# Database naming conventions.
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


# Shared metadata for all NEXUS database tables.
metadata = MetaData(
    schema="nexus",
    naming_convention=NAMING_CONVENTION,
)


class Base(DeclarativeBase):
    """Base class for all NEXUS ORM models."""

    metadata = metadata
