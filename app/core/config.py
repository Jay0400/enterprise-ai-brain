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
