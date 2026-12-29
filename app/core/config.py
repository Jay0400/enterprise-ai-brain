"""Application settings, loaded from environment variables and validated at startup."""

from typing import Literal, Self

from pydantic import Field, SecretStr, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

LLMProviderName = Literal["groq", "gemini", "ollama"]
EmbeddingProviderName = Literal["gemini", "ollama"]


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

    # Login throttling (stretch S3): this many failed sign-ins for one email within the window
    # lock that email for the same number of minutes (429 with Retry-After).
    login_max_failures: int = Field(default=5, ge=1, le=100)
    login_lockout_minutes: int = Field(default=15, ge=1, le=24 * 60)

    # Which services generate answers and embeddings (see docs/ARCHITECTURE.md section 2).
    # Unset means: groq if GROQ_API_KEY is set, else gemini if GEMINI_API_KEY is set, else
    # ollama. Embeddings: gemini if GEMINI_API_KEY is set, else ollama (Groq has no embeddings
    # API). Vectors from different embedding providers are not comparable: changing
    # EMBEDDING_PROVIDER means re-embedding every chunk.
    llm_provider: LLMProviderName | None = None
    embedding_provider: EmbeddingProviderName | None = None

    groq_api_key: SecretStr | None = None
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_chat_model: str = Field(default="openai/gpt-oss-20b", min_length=1)

    gemini_api_key: SecretStr | None = None
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    gemini_chat_model: str = Field(default="gemini-3.5-flash-lite", min_length=1)
    gemini_embed_model: str = Field(default="gemini-embedding-001", min_length=1)

    cloud_connect_timeout_s: float = Field(default=5.0, gt=0, le=30)
    cloud_embed_timeout_s: float = Field(default=20.0, gt=0, le=300)
    cloud_chat_timeout_s: float = Field(default=60.0, gt=0, le=900)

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

    @field_validator("groq_base_url", "gemini_base_url")
    @classmethod
    def _must_be_https_url(cls, value: str) -> str:
        # API keys travel in headers: never send them over plain HTTP.
        if not value.startswith("https://"):
            raise ValueError("must start with https://")
        return value.rstrip("/")

    @field_validator("groq_api_key", "gemini_api_key", mode="before")
    @classmethod
    def _blank_is_unset(cls, value: object) -> object:
        # `GROQ_API_KEY=` in .env means "not set", not "an empty key".
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("database_url")
    @classmethod
    def _must_use_psycopg_driver(cls, value: SecretStr) -> SecretStr:
        return _psycopg_url(value)

    @model_validator(mode="after")
    def _resolve_providers(self) -> Self:
        if self.llm_provider is None:
            self.llm_provider = (
                "groq" if self.groq_api_key else "gemini" if self.gemini_api_key else "ollama"
            )
        if self.embedding_provider is None:
            self.embedding_provider = "gemini" if self.gemini_api_key else "ollama"
        if self.llm_provider == "groq" and self.groq_api_key is None:
            raise ValueError("LLM_PROVIDER=groq needs GROQ_API_KEY")
        if "gemini" in (self.llm_provider, self.embedding_provider) and self.gemini_api_key is None:
            raise ValueError("LLM_PROVIDER or EMBEDDING_PROVIDER=gemini needs GEMINI_API_KEY")
        return self

    @property
    def uses_ollama(self) -> bool:
        return "ollama" in (self.llm_provider, self.embedding_provider)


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
        # Field errors name the field only (their messages can echo the value). Model-level
        # errors come from our own validators, whose messages never contain values.
        problems = sorted(
            {
                f"{'.'.join(str(p) for p in err['loc']).upper()} ({err['type']})"
                if err["loc"]
                else err["msg"].removeprefix("Value error, ")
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
