"""Application settings via pydantic-settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # LLM
    sarvam_api_key: str = ""
    sarvam_model: str = "sarvam-30b"

    # Database
    database_url: str = "postgresql+asyncpg://project_k:dev_password@localhost:5432/project_k"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_schema: str = "ai"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # LangSmith
    langsmith_api_key: str = ""
    langsmith_project: str = "project-k-ai"
    langsmith_tracing: bool = False

    # Config
    config_dir: Path = Path("config")
    config_cache_ttl_seconds: int = 30

    # Auth
    jwt_secret: str = "change-me-in-production"
    api_keys: list[str] = []

    # WhatsApp
    whatsapp_verify_token: str = ""
    whatsapp_app_secret: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_access_token: str = ""


@lru_cache()
def get_settings() -> Settings:
    return Settings()
