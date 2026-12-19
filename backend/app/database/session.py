"""
NEXUS - Database Session Management

Provides the SQLAlchemy database engine,
connection pooling and reusable database sessions.
"""

from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_database_settings

# ==========================================
# Database Engine
# ==========================================


@lru_cache
def get_engine() -> Engine:
    """Create and cache the SQLAlchemy engine."""

    db_settings = get_database_settings()

    return create_engine(
        db_settings.database_url,
        # Connection pool configuration
        pool_size=db_settings.DB_POOL_SIZE,
        max_overflow=db_settings.DB_MAX_OVERFLOW,
        pool_timeout=db_settings.DB_POOL_TIMEOUT,
        pool_recycle=db_settings.DB_POOL_RECYCLE,
        # Validate connections before reuse
        pool_pre_ping=True,
        # Disable SQL query logging
        echo=False,
        # Hide SQL parameter values in error messages
        hide_parameters=True,
        # Database driver configuration
        connect_args={
            "timeout": 5,
        },
    )


# ==========================================
# Database Session Factory
# ==========================================


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    """Create a reusable database session factory."""

    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        expire_on_commit=False,
    )


# ==========================================
# Database Session Creation
# ==========================================


def create_session() -> Session:
    """Create an independent database session."""

    session_factory = get_session_factory()

    return session_factory()
