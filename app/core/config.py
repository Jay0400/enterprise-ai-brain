"""Application settings, loaded from environment variables and validated at startup."""

from typing import Literal

from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfigError(RuntimeError):
    """Raised when required settings are missing or invalid. Never contains setting values."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["local", "test", "production"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    database_url: SecretStr
    db_connect_timeout_s: int = Field(default=3, ge=1, le=30)
    db_statement_timeout_ms: int = Field(default=5000, ge=100, le=60000)

    # Local models via Ollama (runs natively on the host; see docs/ARCHITECTURE.md).
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_embed_model: str = Field(default="nomic-embed-text", min_length=1)
    ollama_chat_model: str = Field(default="qwen3.5:2b", min_length=1)
    ollama_num_ctx: int = Field(default=4096, ge=1024, le=131072)
    ollama_connect_timeout_s: float = Field(default=3.0, gt=0, le=30)
    ollama_health_timeout_s: float = Field(default=2.0, gt=0, le=30)
    ollama_embed_timeout_s: float = Field(default=15.0, gt=0, le=300)
    ollama_chat_timeout_s: float = Field(default=120.0, gt=0, le=900)

    @field_validator("ollama_base_url")
    @classmethod
    def _must_be_http_url(cls, value: str) -> str:
        if not value.startswith(("http://", "https://")):
            raise ValueError("must start with http:// or https://")
        return value.rstrip("/")

    @field_validator("database_url")
    @classmethod
    def _must_use_psycopg_driver(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith("postgresql+psycopg://"):
            raise ValueError("must start with postgresql+psycopg://")
        return value


def load_settings(env_file: str | None = ".env") -> Settings:
    """Build settings, turning validation errors into a ConfigError that names fields only.

    Environment variables take precedence over the optional .env file.
    """
    try:
        return Settings(_env_file=env_file)
    except ValidationError as exc:
        problems = sorted(
            {
                f"{'.'.join(str(p) for p in err['loc']).upper()} ({err['type']})"
                for err in exc.errors()
            }
        )
        raise ConfigError(
            "Missing or invalid environment variables: " + ", ".join(problems)
        ) from None
