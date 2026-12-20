from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.config import Settings
from app.llm.ollama import OllamaClient

# A port nothing listens on: connections are refused immediately.
UNREACHABLE_DB_URL = "postgresql+psycopg://nobody:nothing@127.0.0.1:1/none"


class _TestEnv(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    test_database_url: str | None = None


def build_settings(database_url: str, **overrides: Any) -> Settings:
    """Settings for tests: never reads .env, so tests do not depend on a developer's local file.

    Providers default to Ollama (served by a fake client in tests), so an API key exported in
    the developer's shell never sends test traffic to a cloud service.
    """
    defaults: dict[str, Any] = {"llm_provider": "ollama", "embedding_provider": "ollama"}
    return Settings(
        _env_file=None, database_url=database_url, app_env="test", **{**defaults, **overrides}
    )


def fake_ollama(handler: Callable[[httpx2.Request], httpx2.Response]) -> OllamaClient:
    """An OllamaClient whose HTTP calls are answered by `handler` (no network)."""
    return OllamaClient("http://ollama.test", transport=httpx2.MockTransport(handler))


def ready_ollama() -> OllamaClient:
    return fake_ollama(lambda _request: httpx2.Response(200, json={"version": "test"}))


def down_ollama() -> OllamaClient:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("connection refused", request=request)

    return fake_ollama(handler)


_METRICS: list[str] = []


@pytest.fixture
def record_metric() -> Callable[[str], None]:
    """Report a measured value; printed in a "metrics" section at the end of the run."""
    return _METRICS.append


def pytest_terminal_summary(terminalreporter: Any) -> None:
    if _METRICS:
        terminalreporter.section("metrics")
        for line in _METRICS:
            terminalreporter.write_line(line)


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
