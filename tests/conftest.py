from collections.abc import Callable
from typing import Any

import pytest
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.config import Settings

# A port nothing listens on: connections are refused immediately.
UNREACHABLE_DB_URL = "postgresql+psycopg://nobody:nothing@127.0.0.1:1/none"


class _TestEnv(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    test_database_url: str | None = None


def build_settings(database_url: str, **overrides: Any) -> Settings:
    """Settings for tests: never reads .env, so tests do not depend on a developer's local file."""
    return Settings(_env_file=None, database_url=database_url, app_env="test", **overrides)


@pytest.fixture
def make_settings() -> Callable[..., Settings]:
    return build_settings


@pytest.fixture(scope="session")
def test_database_url() -> str:
    url = _TestEnv().test_database_url
    if not url:
        pytest.fail(
            "TEST_DATABASE_URL is not set. Start Postgres with `docker compose up -d db` "
            "and set TEST_DATABASE_URL in .env (see .env.example)."
        )
    return url
