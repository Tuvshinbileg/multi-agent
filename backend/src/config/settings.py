"""Environment configuration (.env). See .env.example for every key."""

from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # Application
    APP_NAME: str = "LOS API"
    APP_ENV: Literal["local", "test", "staging", "production"] = "local"
    DEBUG: bool = False
    API_PREFIX: str = "/api"
    CORS_ORIGINS: list[str] = ["http://localhost:3100"]

    # Database: pick the engine with DB_BACKEND; DATABASE_URL overrides both when set.
    DB_BACKEND: Literal["sqlite", "postgres"] = "sqlite"
    SQLITE_PATH: Path = Path("data/los.db")  # relative to backend/
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 55432
    POSTGRES_USER: str = "los"
    POSTGRES_PASSWORD: SecretStr = SecretStr("los")
    POSTGRES_DB: str = "los"
    DATABASE_URL: str | None = None
    DB_ECHO: bool = False
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20

    # Register numbers at rest: Fernet key (encryption) and HMAC key (lookup hash).
    REGISTER_ENC_KEY: SecretStr
    REGISTER_HASH_KEY: SecretStr

    # LLM. aiand: ai& OpenAI-compatible API (https://docs.aiand.com); anthropic: Claude.
    LLM_PROVIDER: Literal["aiand", "anthropic"] = "aiand"
    LLM_API_KEY: SecretStr | None = None
    LLM_BASE_URL: str = "https://api.aiand.com/v1"
    # ai& reasoning models: none | low | high | xhigh | max. Chat runs many short tool turns, so keep it low.
    LLM_REASONING_EFFORT: str | None = "low"
    ANALYST_REASONING_EFFORT: str | None = "high"
    CHAT_MODEL: str = "deepseek-ai/deepseek-v4.1-flash-1017"
    ANALYST_MODEL: str = "deepseek-ai/deepseek-v4.1-flash-1017"
    LIGHT_MODEL: str = "deepseek-ai/deepseek-v4.1-flash-1017"
    AGENT_MAX_TOOL_ROUNDS: int = 6

    # Tracing sends prompts and customer data to an external service: off unless explicitly enabled.
    LANGSMITH_TRACING: bool = False
    # Langfuse (self-hosted, e.g. docker on localhost:3000): agent traces with register numbers masked.
    LANGFUSE_ENABLED: bool = False
    LANGFUSE_HOST: str = "http://localhost:3000"
    LANGFUSE_PUBLIC_KEY: str | None = None
    LANGFUSE_SECRET_KEY: SecretStr | None = None
    # Demo only: the date "current week" means (the seed's data sits in 2026-10-19..25). Unset = today.
    DEMO_TODAY: date | None = None

    # External sources: "mock" until ЗМС / ХУР access exists.
    ZMS_ADAPTER: Literal["mock", "http"] = "mock"
    ZMS_BASE_URL: str | None = None
    KHUR_ADAPTER: Literal["mock", "http"] = "mock"
    KHUR_BASE_URL: str | None = None
    EXTERNAL_TIMEOUT_S: float = Field(default=15.0, gt=0)

    @model_validator(mode="after")
    def _http_adapters_need_urls(self) -> "AppSettings":
        if self.ZMS_ADAPTER == "http" and not self.ZMS_BASE_URL:
            raise ValueError("ZMS_ADAPTER=http needs ZMS_BASE_URL")
        if self.KHUR_ADAPTER == "http" and not self.KHUR_BASE_URL:
            raise ValueError("KHUR_ADAPTER=http needs KHUR_BASE_URL")
        return self

    @property
    def sqlite_file(self) -> Path:
        return self.SQLITE_PATH if self.SQLITE_PATH.is_absolute() else BACKEND_DIR / self.SQLITE_PATH

    @property
    def database_url(self) -> str:
        """Async SQLAlchemy URL (aiosqlite / asyncpg)."""
        if self.DATABASE_URL:
            return self.DATABASE_URL
        if self.DB_BACKEND == "sqlite":
            return f"sqlite+aiosqlite:///{self.sqlite_file}"
        pw = self.POSTGRES_PASSWORD.get_secret_value()
        return f"postgresql+asyncpg://{self.POSTGRES_USER}:{pw}@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def checkpointer_conn(self) -> str:
        """Connection for the LangGraph checkpointer, on the same database as the app.

        sqlite: a file path (langgraph-checkpoint-sqlite) · postgres: a psycopg URL (langgraph-checkpoint-postgres).
        """
        url = self.database_url
        if self.is_sqlite:
            return url.split("///", 1)[1]
        return url.replace("postgresql+asyncpg://", "postgresql://", 1)


@lru_cache
def get_settings() -> AppSettings:
    return AppSettings()  # type: ignore[call-arg]  # required keys come from .env
