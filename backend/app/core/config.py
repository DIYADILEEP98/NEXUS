"""
NEXUS - Application Configuration

Centralised configuration management for application
and PostgreSQL database settings.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

# Locate the project root directory.
BASE_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """General NEXUS application settings."""

    APP_NAME: str = "NEXUS"

    APP_VERSION: str = "0.1.0"

    APP_DESCRIPTION: str = "Autonomous Enterprise AI Agent Platform"

    APP_ENV: str = "development"

    DEBUG: bool = False

    HOST: str = "127.0.0.1"

    PORT: int = Field(
        default=8000,
        ge=1,
        le=65535,
    )

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


class DatabaseSettings(BaseSettings):
    """PostgreSQL database configuration."""

    POSTGRES_HOST: str = "127.0.0.1"

    POSTGRES_PORT: int = Field(
        default=5432,
        ge=1,
        le=65535,
    )

    POSTGRES_DB: str = "nexus_db"

    DB_USER: str = "nexus_user"

    DB_PASSWORD: SecretStr = Field(min_length=1)

    DB_POOL_SIZE: int = Field(
        default=5,
        ge=1,
    )

    DB_MAX_OVERFLOW: int = Field(
        default=10,
        ge=0,
    )

    DB_POOL_TIMEOUT: int = Field(
        default=30,
        ge=1,
    )

    DB_POOL_RECYCLE: int = Field(
        default=1800,
        ge=1,
    )

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @property
    def database_url(self) -> URL:
        """Construct the PostgreSQL connection URL."""

        return URL.create(
            drivername="postgresql+pg8000",
            username=self.DB_USER,
            password=self.DB_PASSWORD.get_secret_value(),
            host=self.POSTGRES_HOST,
            port=self.POSTGRES_PORT,
            database=self.POSTGRES_DB,
        )


@lru_cache
def get_settings() -> Settings:
    """Load and cache application settings."""

    return Settings()


@lru_cache
def get_database_settings() -> DatabaseSettings:
    """Load and cache database settings."""

    return DatabaseSettings()


# Shared application settings
settings = get_settings()
