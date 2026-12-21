"""
NEXUS - Alembic Migration Environment

Manages PostgreSQL schema migrations using
SQLAlchemy metadata and administrator credentials.
"""

from logging.config import fileConfig
from pathlib import Path

from dotenv import dotenv_values
from pgvector.sqlalchemy import Vector
from sqlalchemy import URL, create_engine, pool
from sqlalchemy.dialects.postgresql.base import ischema_names

import app.models  # noqa: F401
from alembic import context
from app.database.base import Base

# Register schema-qualified PostgreSQL vector type.
ischema_names["nexus.vector"] = Vector

# ==========================================
# Alembic Configuration
# ==========================================

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


# ==========================================
# Environment Configuration
# ==========================================

BASE_DIR = Path(__file__).resolve().parents[2]

ENV_FILE = BASE_DIR / ".env"

env_config = dotenv_values(ENV_FILE)


# ==========================================
# Validate Database Configuration
# ==========================================

required_variables = [
    "POSTGRES_HOST",
    "POSTGRES_PORT",
    "POSTGRES_DB",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
]

missing_variables = [key for key in required_variables if not env_config.get(key)]

if missing_variables:
    raise RuntimeError(
        "Missing database configuration: " + ", ".join(missing_variables)
    )


# ==========================================
# Database Connection
# ==========================================

database_url = URL.create(
    drivername="postgresql+pg8000",
    username=env_config["POSTGRES_USER"],
    password=env_config["POSTGRES_PASSWORD"],
    host=env_config["POSTGRES_HOST"],
    port=int(env_config["POSTGRES_PORT"] or "5432"),
    database=env_config["POSTGRES_DB"],
)


# ==========================================
# SQLAlchemy Model Metadata
# ==========================================

target_metadata = Base.metadata


# ==========================================
# Schema Filtering
# ==========================================


def include_name(name, type_, parent_names):
    """Restrict migration discovery to NEXUS objects."""

    if type_ == "schema":
        return name == "nexus"

    if type_ == "table":
        return parent_names["schema_qualified_table_name"] in target_metadata.tables

    return True


# ==========================================
# Offline Migration Mode
# ==========================================


def run_migrations_offline() -> None:
    """Generate SQL without connecting to PostgreSQL."""

    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_schemas=True,
        include_name=include_name,
        version_table_schema="nexus",
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


# ==========================================
# Online Migration Mode
# ==========================================


def run_migrations_online() -> None:
    """Execute migrations against PostgreSQL."""

    engine = create_engine(
        database_url,
        poolclass=pool.NullPool,
        hide_parameters=True,
        connect_args={"timeout": 5},
    )

    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                include_schemas=True,
                include_name=include_name,
                version_table_schema="nexus",
                compare_type=True,
            )

            with context.begin_transaction():
                context.run_migrations()

    finally:
        engine.dispose()


# ==========================================
# Migration Execution
# ==========================================

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
