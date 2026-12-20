"""Application settings, loaded from environment variables and validated at startup."""

from typing import Literal, Self

from pydantic import Field, SecretStr, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class ConfigError(RuntimeError):
    """Raised when required settings are missing or invalid. Never contains setting values."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["local", "test", "production"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    database_url: SecretStr
    db_connect_timeout_s: int = Field(default=3, ge=1, le=30)
    db_statement_timeout_ms: int = Field(default=5000, ge=100, le=60000)

    # Server-side sessions (see docs/ARCHITECTURE.md section 8).
    session_ttl_minutes: int = Field(default=480, ge=5, le=7 * 24 * 60)
    # Secure by default; set SESSION_COOKIE_SECURE=false only for plain-HTTP local development.
    session_cookie_secure: bool = True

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
        return _psycopg_url(value)


OWNER_ROLE = "brain_owner"
APP_ROLE = "brain_app"


def _psycopg_url(value: SecretStr) -> SecretStr:
    if not value.get_secret_value().startswith("postgresql+psycopg://"):
        raise ValueError("must start with postgresql+psycopg://")
    return value


class AdminSettings(BaseSettings):
    """Settings for the database setup CLI only (bootstrap, migrations, seed).

    The running app never loads these: it only needs DATABASE_URL (the brain_app role).
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_admin_url: SecretStr  # Postgres superuser; used only to create roles and the schema
    migration_database_url: SecretStr  # brain_owner: runs migrations and the seed
    database_url: SecretStr  # brain_app: what the application connects as
    seed_user_password: SecretStr | None = None
    db_connect_timeout_s: int = Field(default=5, ge=1, le=60)

    @field_validator("database_admin_url", "migration_database_url", "database_url")
    @classmethod
    def _must_use_psycopg_driver(cls, value: SecretStr) -> SecretStr:
        return _psycopg_url(value)

    @field_validator("migration_database_url")
    @classmethod
    def _must_be_owner_role(cls, value: SecretStr) -> SecretStr:
        if make_url(value.get_secret_value()).username != OWNER_ROLE:
            raise ValueError(f"must connect as {OWNER_ROLE}")
        return value

    @field_validator("database_url")
    @classmethod
    def _must_be_app_role(cls, value: SecretStr) -> SecretStr:
        if make_url(value.get_secret_value()).username != APP_ROLE:
            raise ValueError(f"must connect as {APP_ROLE}")
        return value

    @field_validator("seed_user_password")
    @classmethod
    def _strong_enough(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and len(value.get_secret_value()) < 12:
            raise ValueError("must be at least 12 characters")
        return value

    @model_validator(mode="after")
    def _same_database(self) -> Self:
        owner = make_url(self.migration_database_url.get_secret_value())
        app = make_url(self.database_url.get_secret_value())
        if (owner.host, owner.port, owner.database) != (app.host, app.port, app.database):
            raise ValueError("MIGRATION_DATABASE_URL and DATABASE_URL must use the same database")
        return self


def _load[T: BaseSettings](cls: type[T], env_file: str | None) -> T:
    try:
        return cls(_env_file=env_file)
    except ValidationError as exc:
        problems = sorted(
            {
                f"{'.'.join(str(p) for p in err['loc']).upper() or 'SETTINGS'} ({err['type']})"
                for err in exc.errors()
            }
        )
        raise ConfigError(
            "Missing or invalid environment variables: " + ", ".join(problems)
        ) from None


def load_settings(env_file: str | None = ".env") -> Settings:
    """Build settings, turning validation errors into a ConfigError that names fields only.

    Environment variables take precedence over the optional .env file.
    """
    return _load(Settings, env_file)


def load_admin_settings(env_file: str | None = ".env") -> AdminSettings:
    """Like load_settings, for the database setup CLI."""
    return _load(AdminSettings, env_file)
