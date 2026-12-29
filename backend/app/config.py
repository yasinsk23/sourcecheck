"""Application configuration.

All settings use the ``SOURCECHECK_`` prefix so they can be set through the
environment or a local ``.env`` file. Business code must never import this
module directly; adapters and API wiring receive the values they need.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SOURCECHECK_",
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "SourceCheck"
    environment: str = "development"
    api_prefix: str = "/v1"

    database_url: str = "sqlite+pysqlite:///./sourcecheck-dev.db"
    db_echo: bool = False

    jwt_secret: str = "dev-only-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 14

    github_token: str | None = None
    github_api_base: str = "https://api.github.com"

    http_timeout_seconds: float = 10.0
    max_download_bytes: int = 1_000_000
    max_html_bytes: int = 1_000_000

    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])

    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @property
    def is_production(self) -> bool:
        return self.environment.lower() in {"production", "prod"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
