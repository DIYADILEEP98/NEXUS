"""
NEXUS - Application Configuration

Centralised configuration management for the
NEXUS Enterprise AI Agent Platform.
"""

from pathlib import Path
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


# Locate the main NEXUS project directory.
BASE_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Store and validate application settings."""

    # Application information
    APP_NAME: str = "NEXUS"
    APP_VERSION: str = "0.1.0"

    APP_DESCRIPTION: str = (
        "Autonomous Enterprise AI Agent Platform"
    )

    # Environment configuration
    APP_ENV: str = "development"
    DEBUG: bool = False

    # Server configuration
    HOST: str = "127.0.0.1"
    PORT: int = Field(default=8000, ge=1, le=65535)

    # Environment file configuration
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )


@lru_cache
def get_settings() -> Settings:
    """Load and cache application settings."""

    return Settings()


# Shared application settings
settings = get_settings()